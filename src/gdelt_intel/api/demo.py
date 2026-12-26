"""The demo: its page, sign-in as an invented person, and the tools for a visitor's own Claude.

These routes exist on your own computer (`APP_ENV=local`) and in the public demo (`APP_ENV=demo`),
never in a deployment for a real customer. There, an identity provider signs people in.
"""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from gdelt_intel.api.dependencies import extract_raw_bearer, get_auth_context
from gdelt_intel.api.rate_limit import extract_client_ip
from gdelt_intel.api.web import page
from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.auth.exchange import exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import AuthError, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.logging import get_logger
from gdelt_intel.observability.metrics import record_feedback_event

_logger = get_logger("gdelt_intel.demo")
PAGE = Path(__file__).resolve().parents[3] / "web" / "index.html"

IDENTITIES: dict[str, tuple[str, Role, str]] = {
    "global_public:public": ("global_public", "public", "demo-public"),
    "acme_corp:public": ("acme_corp", "public", "demo-acme-public"),
    "acme_corp:analyst": ("acme_corp", "analyst", "demo-acme-analyst"),
    "acme_corp:restricted": ("acme_corp", "restricted", "demo-acme-restricted"),
    "beta_bank:public": ("beta_bank", "public", "demo-beta-public"),
    "beta_bank:analyst": ("beta_bank", "analyst", "demo-beta-analyst"),
    "beta_bank:restricted": ("beta_bank", "restricted", "demo-beta-restricted"),
}

#: Searches of visitors' own Claudes that run at once. The others wait, so that they can't take
#: the processor away from people who ask on the page.
_PLACES = 2
#: What passes between a visitor's MCP client and the tool server. Nothing else does.
_TO_SERVER = frozenset({"authorization", "content-type", "accept"})
_TO_VISITOR = frozenset({"content-type", "www-authenticate", "retry-after"})


class DemoTokenRequest(BaseModel):
    """Who a visitor of the demo wants to be."""

    model_config = ConfigDict(extra="forbid")

    identity: str = "acme_corp:analyst"


class HelpfulRequest(BaseModel):
    """A visitor's yes or no. The question and the answer stay with the visitor."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(pattern=r"^run_[0-9a-f]{12}$")
    helpful: bool


@asynccontextmanager
async def door_to_tools(cfg: Settings) -> AsyncIterator[httpx.AsyncClient]:
    """A client for the tool server. With `warm_up`, first wait until it is ready to search."""
    base_url = str(cfg.mcp_server_url).removesuffix("/mcp").rstrip("/")
    async with httpx.AsyncClient(base_url=base_url, timeout=30, trust_env=False) as client:
        for _ in range(240 if cfg.warm_up else 0):
            try:
                if (await client.get("/health")).is_success:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(0.5)
        else:
            if cfg.warm_up:
                raise RuntimeError("The tool server didn't become ready")
        yield client


def demo_routes(cfg: Settings, ui_path: Path | None = None) -> APIRouter:
    """Build the routes. The limits and the tool server's client live on `app.state`."""
    router = APIRouter()
    hosted = cfg.app_env == "demo"
    index = ui_path or PAGE
    places = asyncio.Semaphore(_PLACES)

    counted: dict[str, dict[str, int]] = {}

    def show(request: Request, path: Path) -> HTMLResponse:
        if not path.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Demo UI not found")
        zipped = "gzip" in request.headers.get("accept-encoding", "")
        return page(
            path,
            hosted=hosted,
            host=request.headers.get("host", ""),
            zipped=zipped,
            own_document=cfg.own_document_enabled,
        )

    # HEAD, because chats and uptime checks ask for it before they show or trust a link
    @router.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
    @router.get("/ui", response_class=HTMLResponse)
    async def demo_page(request: Request) -> HTMLResponse:
        return show(request, index)

    @router.get("/about", response_class=HTMLResponse)
    async def about_page(request: Request) -> HTMLResponse:
        return show(request, index.with_name("about.html"))

    @router.get("/demo/library")
    async def library(request: Request) -> JSONResponse:
        """How many documents each person can read, for the picture on the page.

        There is no rule in this query on purpose. The database's own row security decides what
        there is to count (rule S3), so the picture shows what really happens. The data of the demo
        doesn't change, so it is counted once.
        """
        if not counted:
            async with request.app.state.db_pools.reader.connection() as conn:
                for identity, (tenant_id, role, user_id) in IDENTITIES.items():
                    person = RequestAuthContext(tenant_id=tenant_id, role=role, user_id=user_id)
                    async with tenant_tx(conn, person):
                        rows = await conn.execute(
                            "SELECT tenant_id || ':' || access_role, count(*) FROM documents"
                            " GROUP BY 1 ORDER BY 1"
                        )
                        counted[identity] = dict(await rows.fetchall())
        return JSONResponse(counted)

    @router.post("/demo/token")
    async def sign_in(request: Request, body: DemoTokenRequest) -> JSONResponse:
        """Sign a visitor in as one of the invented people. Never as an administrator."""
        visitor = extract_client_ip(request, cfg.api_trusted_proxies)
        await request.app.state.sign_in_bucket.consume(visitor)
        spec = IDENTITIES.get(body.identity)
        if spec is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Unknown demo identity")
        tenant_id, role, user_id = spec
        if hosted:
            # strangers share a company, but never a person
            user_id = f"{user_id}-{secrets.token_hex(8)}"
        token = mint_token(
            tenant_id=tenant_id,
            role=role,
            user_id=user_id,
            audience=cfg.auth_audience_api,
            issuer=cfg.auth_issuer,
            private_key_path=cfg.auth_private_key_path,
            jwks_path=cfg.auth_jwks_path,
            ttl_sec=cfg.auth_token_ttl_sec,
        )
        return JSONResponse(
            {
                "access_token": token,
                "token_type": "Bearer",
                "tenant_id": tenant_id,
                "role": role,
                "user_id": user_id,
                # the visitor's own address, so that a deployment can check whom the limits count
                "counted_as": visitor,
            }
        )

    @router.post("/demo/helpful", status_code=status.HTTP_204_NO_CONTENT)
    async def was_it_helpful(
        request: Request,
        body: HelpfulRequest,
        ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
    ) -> None:
        """Counted, and nothing else: the log gets the yes or no, not who said it or about what."""
        visitor = extract_client_ip(request, cfg.api_trusted_proxies)
        await request.app.state.sign_in_bucket.consume(visitor)
        record_feedback_event("up" if body.helpful else "down", "other")
        _logger.info(
            "visitor_said", helpful=body.helpful, run_id=body.run_id, company=ctx.tenant_id
        )

    @router.post("/demo/tool-token")
    async def tool_token(
        request: Request, authorization: Annotated[str | None, Header()] = None
    ) -> JSONResponse:
        """Exchange the page's token for one that only the tool server accepts."""
        visitor = extract_client_ip(request, cfg.api_trusted_proxies)
        await request.app.state.sign_in_bucket.consume(visitor)
        try:
            token, _, _ = exchange_api_to_mcp_token(
                api_token=extract_raw_bearer(authorization),
                settings=cfg,
                api_verifier=request.app.state.token_verifier,
            )
        except AuthError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Unauthorized") from exc
        return JSONResponse({"access_token": token, "minutes": cfg.mcp_token_ttl_sec // 60})

    @router.post("/mcp")
    async def tools_for_visitors(request: Request) -> Response:
        """Pass a request on to the tool server, which checks the token and the access itself."""
        state = request.app.state
        await state.tool_bucket.consume(extract_client_ip(request, cfg.api_trusted_proxies))
        headers = {
            name: value
            for name, value in request.headers.items()
            if name in _TO_SERVER or name.startswith("mcp-")
        }
        async with places:
            try:
                reply = await state.tools.post(
                    "/mcp", content=await request.body(), headers=headers
                )
            except httpx.TransportError as exc:
                raise HTTPException(
                    status.HTTP_503_SERVICE_UNAVAILABLE, detail="The tools aren't ready."
                ) from exc
        return Response(
            reply.content,
            status_code=reply.status_code,
            headers={k: v for k, v in reply.headers.items() if k.lower() in _TO_VISITOR},
        )

    return router

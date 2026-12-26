"""The tool server: a stateless MCP 2026-07-28 server over HTTP (port 8001).

Every request goes the same way: read, sign in, compare headers and body, the company's limit, then
the method. Whatever the outcome, it leaves through one door that writes the audit log
(`calls.py`).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as aioredis
from fastapi import FastAPI, Header, Request, Response
from opentelemetry import trace
from pydantic import ValidationError

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, VerifiedTokenClaims
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder
from gdelt_intel.logging import configure_logging, get_logger
from gdelt_intel.mcp_server import methods
from gdelt_intel.mcp_server.audit import hash_canonical_args, hash_user_id
from gdelt_intel.mcp_server.calls import Call, Reply, deny, send
from gdelt_intel.mcp_server.policy import DenyReason, TenantRateLimiter
from gdelt_intel.mcp_server.protocol import (
    HEADER_MISMATCH,
    JSONRPC_METHOD_NOT_FOUND,
    JSONRPC_PARSE_ERROR,
    JSONRPC_RATE_LIMITED,
    JSONRPC_UNAUTHORIZED,
    OLDER_METHODS,
    OLDER_VERSION,
    SUPPORTED_METHODS,
    UNSUPPORTED_PROTOCOL_VERSION,
    JsonRpcRequest,
    extract_trace_id,
    take_own_document,
)
from gdelt_intel.mcp_server.run_tool import run_tool
from gdelt_intel.mcp_server.server import ToolExecutor, ToolServer
from gdelt_intel.mcp_server.skills import load_skill_catalog
from gdelt_intel.mcp_server.tools import (
    MCP_PROTOCOL_VERSION,
    HybridSearchInput,
    build_tool_manifest,
    execute_hybrid_search,
)
from gdelt_intel.observability.telemetry import (
    configure_telemetry,
    extract_w3c_context,
    get_tracer,
    instrument_fastapi_app,
)

_logger = get_logger("gdelt_intel.mcp_server")


def create_mcp_app(
    *,
    settings: Settings | None = None,
    embedder: EmbedderProtocol | None = None,
    pools: DatabasePools | None = None,
    redis_client: aioredis.Redis | None = None,
    token_verifier: TokenVerifier | None = None,
    tool_executor_override: ToolExecutor | None = None,
    manifest_override: dict[str, Any] | None = None,
) -> FastAPI:
    """Nothing about a client is kept between two requests, so any number of these may run."""
    cfg = settings or Settings()
    second_index = cfg.embedding_index_version == "v2"
    redis = redis_client or aioredis.from_url(cfg.redis_url.get_secret_value())
    server = ToolServer(
        settings=cfg,
        verifier=token_verifier
        or TokenVerifier(
            jwks_path=cfg.auth_jwks_path,
            expected_issuer=cfg.auth_issuer,
            expected_audience=cfg.auth_audience_mcp,
        ),
        pools=pools or DatabasePools(cfg),
        embedder=embedder
        or FastEmbedder(
            model_name=cfg.embedding_model_v2 if second_index else cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim_v2 if second_index else cfg.embedding_dim,
        ),
        embed_column="embedding_v2" if second_index else "embedding",
        rate_limiter=TenantRateLimiter(
            redis_client=redis, limit_per_min=cfg.mcp_rate_limit_per_min
        ),
        manifest=manifest_override or build_tool_manifest(cfg.allowed_mcp_tools),
        skills=load_skill_catalog(cfg.mcp_skills_dir),
        audit_salt=cfg.auth_issuer,
        run_instead=tool_executor_override,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging(cfg.log_level)
        configure_telemetry(cfg, service_name="gdelt-intel-mcp")
        instrument_fastapi_app(application)
        if pools is None:
            await server.pools.open()
        if cfg.warm_up:
            await _search_once(server)
        try:
            yield
        finally:  # only what was opened here
            if pools is None:
                await server.pools.close()
            if redis_client is None:
                await redis.aclose()

    app = FastAPI(title="GDELT Intel Stateless MCP Server", version="0.4.0", lifespan=lifespan)
    _describe(app, cfg)

    @app.post("/mcp")
    async def handle_mcp_rpc(
        request: Request,
        authorization: str | None = Header(default=None),
        mcp_protocol_version: str | None = Header(default=None, alias="MCP-Protocol-Version"),
        mcp_method: str | None = Header(default=None, alias="Mcp-Method"),
        mcp_name: str | None = Header(default=None, alias="Mcp-Name"),
    ) -> Response:
        nobody = hash_user_id("anonymous", salt=server.audit_salt)
        call = Call(user_hash=nobody, trace_id=uuid.uuid4().hex, method=mcp_method or "")
        source = _source_hash(request, salt=server.audit_salt)
        body = await request.body()
        try:
            rpc = JsonRpcRequest.model_validate(json.loads(body))
        except (json.JSONDecodeError, UnicodeDecodeError, ValidationError):
            reply = deny(
                call,
                "invalid_jsonrpc",
                code=JSONRPC_PARSE_ERROR,
                message="Invalid JSON-RPC payload",
                status=400,
            )
            return await server.auth_failures.send(server.pools.writer, call, reply, source)
        own_document = take_own_document(rpc.params)
        call.request_id, call.method = rpc.id, rpc.method
        call.trace_id = extract_trace_id(rpc.params)
        call.args_hash = hash_canonical_args(rpc.params.get("arguments", rpc.params))
        # an older program names no version in its first request, and the older one afterwards
        first = rpc.method == "initialize" and mcp_protocol_version is None
        call.older = first or mcp_protocol_version == OLDER_VERSION

        with get_tracer("gdelt_intel.mcp_server").start_as_current_span(
            rpc.method,
            context=extract_w3c_context(rpc.params.get("_meta")),
            kind=trace.SpanKind.SERVER,
        ) as span:
            span.set_attribute("mcp.method.name", rpc.method)
            span.set_attribute("mcp.protocol.version", MCP_PROTOCOL_VERSION)
            span.set_attribute("jsonrpc.request.id", str(rpc.id))

            claims = _sign_in(server, call, authorization)
            if isinstance(claims, Reply):
                return await server.auth_failures.send(server.pools.writer, call, claims, source)
            reply = (
                _headers_fit(call, rpc, mcp_protocol_version, mcp_method)
                or await _within_the_limit(server, call)
                or (
                    await run_tool(server, call, rpc.params, claims, mcp_name, own_document)
                    if rpc.method == "tools/call"
                    else await methods.answer(server, call, rpc, claims)
                )
            )
            return await send(server.pools.writer, call, reply)

    return app


def _sign_in(
    server: ToolServer, call: Call, authorization: str | None
) -> VerifiedTokenClaims | Reply:
    """Who is asking comes from the verified token alone (S1), which is short-lived and made for
    this server."""
    scheme, _, token = (authorization or "").partition(" ")
    try:
        claims = server.verifier.verify_with_claims(
            token.strip() if scheme.lower() == "bearer" else "",
            max_ttl_sec=server.settings.mcp_token_ttl_sec,
        )
    except AuthError as exc:
        _logger.info(
            "mcp_auth_rejected", trace_id=call.trace_id, method=call.method, detail=str(exc)
        )
        return deny(
            call, "unauthorized", code=JSONRPC_UNAUTHORIZED, message="Unauthorized", status=401
        )
    call.tenant_id, call.role = claims.auth_ctx.tenant_id, claims.auth_ctx.role
    call.user_hash = hash_user_id(claims.auth_ctx.user_id, salt=server.audit_salt)
    return claims


def _headers_fit(
    call: Call, rpc: JsonRpcRequest, version: str | None, method: str | None
) -> Reply | None:
    """A proxy in between may decide by the headers, so they must say the same as the body. The
    older version has none that could."""
    if not call.older and version != MCP_PROTOCOL_VERSION:
        return deny(
            call,
            "protocol_version_mismatch",
            code=UNSUPPORTED_PROTOCOL_VERSION,
            message=f"MCP-Protocol-Version header must equal {MCP_PROTOCOL_VERSION}",
            status=400,
            data={
                "supported": [MCP_PROTOCOL_VERSION, OLDER_VERSION],
                "requested": str(version or "")[:32],
            },
        )
    if not call.older and method != rpc.method:
        return deny(
            call,
            "header_body_mismatch",
            code=HEADER_MISMATCH,
            message="Mcp-Method header does not match JSON-RPC method",
            status=400,
        )
    if rpc.method not in (OLDER_METHODS if call.older else SUPPORTED_METHODS):
        return deny(
            call,
            "method_not_found",
            code=JSONRPC_METHOD_NOT_FOUND,
            message=f"Method not supported: {rpc.method}",
        )
    return None


async def _within_the_limit(server: ToolServer, call: Call) -> Reply | None:
    """For each company, shared by all servers through Redis. Without Redis it is stricter."""
    allowed, without_redis = await server.rate_limiter.check_and_consume(call.tenant_id)
    if allowed:
        return None
    return deny(
        call,
        DenyReason.RATE_LIMIT_FALLBACK_EXCEEDED
        if without_redis
        else DenyReason.RATE_LIMIT_EXCEEDED,
        code=JSONRPC_RATE_LIMITED,
        message="Rate limit exceeded for tenant",
        status=429,
    )


def _source_hash(request: Request, *, salt: str) -> str:
    host = request.client.host if request.client is not None else "unknown"
    return hashlib.sha256(f"{salt}:{host}".encode()).hexdigest()


def _describe(app: FastAPI, cfg: Settings) -> None:
    """The addresses that need no token: is it awake, and how does a client get a token?"""
    example = "http://localhost:8001/.well-known/oauth-client-metadata.example.json"

    @app.get("/health")
    async def mcp_health() -> dict[str, str]:
        return {"status": "ok", "protocol": MCP_PROTOCOL_VERSION, "stateless": "true"}

    @app.get("/.well-known/oauth-protected-resource")
    async def oauth_protected_resource() -> dict[str, Any]:
        """RFC 9728 OAuth 2.1 Protected Resource Metadata."""
        return {
            "resource": str(cfg.mcp_server_url).rstrip("/"),
            "resource_audience": cfg.auth_audience_mcp,
            "authorization_servers": [cfg.auth_issuer],
            "bearer_methods_supported": ["header"],
            "scopes_supported": list(MCP_SUPPORTED_SCOPES),
            "client_id_metadata_document_supported": True,
            "client_id_metadata_example": example,
        }

    @app.get("/.well-known/oauth-client-metadata.example.json")
    async def oauth_client_metadata_stub() -> dict[str, Any]:
        """Static local Client ID Metadata Document stub (not for production)."""
        return {
            "_stub": True,
            "_note": "Illustrative local RFC / MCP Client ID Metadata Document fixture only.",
            "client_id": example,
            "client_name": "gdelt-intel-local-mcp-client",
            "grant_types": ["urn:ietf:params:oauth:grant-type:token-exchange"],
            "token_endpoint_auth_method": "none",
            "scope": " ".join(MCP_SUPPORTED_SCOPES),
        }


async def _search_once(server: ToolServer) -> None:
    """Load the search model and bring the index into memory, without the usual time limit."""
    ctx = RequestAuthContext(tenant_id="global_public", role="public", user_id="warm-up")
    async with server.pools.reader.connection() as conn, tenant_tx(conn, ctx):
        await conn.execute("SELECT set_config('statement_timeout', '0', true)")
        await execute_hybrid_search(
            conn,
            params=HybridSearchInput(query="What happened this week?"),
            auth_ctx=ctx,
            embedder=server.embedder,
            embed_column=server.embed_column,
        )


def create_default_mcp_app() -> FastAPI:
    """ASGI factory entrypoint for `uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app`."""
    return create_mcp_app()

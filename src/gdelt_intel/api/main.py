"""FastAPI gateway with health checks, JWT identity, /query, AG-UI /stream, and local Demo UI."""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import hashlib
import json
import re
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

import psycopg
import psycopg_pool
import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from gdelt_intel.agent.checkpoint import assert_thread_tenant, make_thread_id, open_checkpointer
from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.api.admin import router as admin_router
from gdelt_intel.api.agui_stream import stream_agent_run
from gdelt_intel.api.rate_limit import ConcurrencyGate, TenantTokenBucket
from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.auth.exchange import exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.cache.semantic_cache import SemanticCache
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder
from gdelt_intel.llm import build_llm_client
from gdelt_intel.llm.resilience import ResilientLLMClient
from gdelt_intel.logging import configure_logging, get_logger
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.observability.metrics import record_rbac_denial
from gdelt_intel.observability.telemetry import (
    configure_telemetry,
    get_tracer,
    instrument_fastapi_app,
)

_DEMO_IDENTITIES: dict[str, tuple[str, Role, str]] = {
    "global_public:public": ("global_public", "public", "demo-public"),
    "acme_corp:public": ("acme_corp", "public", "demo-acme-public"),
    "acme_corp:analyst": ("acme_corp", "analyst", "demo-acme-analyst"),
    "acme_corp:restricted": ("acme_corp", "restricted", "demo-acme-restricted"),
    "beta_bank:analyst": ("beta_bank", "analyst", "demo-beta-analyst"),
    "beta_bank:restricted": ("beta_bank", "restricted", "demo-beta-restricted"),
}

_DEFAULT_UI_PATH = Path(__file__).resolve().parents[3] / "web" / "index.html"


class HealthResponse(BaseModel):
    """Dependency health response with zero secret or DSN leakage."""

    status: str
    dependencies: dict[str, str]


class WhoAmIResponse(BaseModel):
    """Verified identity claims returned by /whoami."""

    tenant_id: str
    role: Role
    user_id: str


class QueryRequest(BaseModel):
    """Request body accepted by `/query` and `/stream`."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)
    conversation_id: str = Field(default="default", min_length=1, max_length=128)
    thread_id: str | None = Field(default=None, max_length=256)
    session_tag: str | None = Field(default=None, max_length=64)


class QueryResponse(BaseModel):
    """Structured JSON output returned by `/query`."""

    run_id: str
    thread_id: str
    answer: dict[str, Any]
    abstained: bool
    abstain_reason: str
    data_as_of: str
    stale_warning: bool = False
    stale_reason: str | None = None
    budgets: dict[str, Any]
    retrieved: list[dict[str, Any]]
    artifact_handles: list[str] = Field(default_factory=list)
    flags: dict[str, Any]


class DevTokenRequest(BaseModel):
    """Local-only demo identity selector (`APP_ENV=local`)."""

    model_config = ConfigDict(extra="forbid")

    identity: str = "acme_corp:analyst"


async def _check_postgres(pools: DatabasePools) -> str:
    try:
        async with asyncio.timeout(1.0):
            async with pools.reader.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()
        return "ok"
    except Exception:
        return "unavailable"


async def _check_redis(redis_client: aioredis.Redis) -> str:
    try:
        async with asyncio.timeout(1.0):
            pong = await redis_client.ping()
        return "ok" if pong else "unavailable"
    except Exception:
        return "unavailable"


def _extract_raw_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return authorization.removeprefix("Bearer ").strip()


def get_auth_context(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> RequestAuthContext:
    """Extract and verify the Bearer JWT exclusively from the Authorization header (S1)."""
    token = _extract_raw_bearer(authorization)
    verifier: TokenVerifier = request.app.state.token_verifier
    try:
        return verifier.verify(token)
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def _write_trace_line(trace_path: Path, payload: dict[str, Any]) -> None:
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with trace_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n")


_CANARY_SCRUB_RE = re.compile(r"CNRY-[A-Za-z0-9_:-]+")


async def _append_redacted_usage_trace(
    cfg: Settings,
    *,
    run_id: str,
    session_tag: str | None,
    ctx: RequestAuthContext,
    question: str,
    result: AgentState,
) -> None:
    if cfg.query_trace_log_path is None:
        return
    answer = dict(result.get("answer") or {})
    intent = dict(result.get("intent") or {})
    budgets = dict(result.get("budgets") or {})
    flags = dict(result.get("flags") or {})
    rendered_preview = _CANARY_SCRUB_RE.sub(
        "[REDACTED]", str(answer.get("rendered_text", ""))[:320]
    )
    record = {
        "run_id": run_id,
        "ts": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "session_tag": session_tag or "untagged",
        "tenant_id": ctx.tenant_id,
        "role": ctx.role,
        "task": str(intent.get("task", "lookup")),
        "question": _CANARY_SCRUB_RE.sub("[REDACTED]", question[:240]),
        "abstained": bool(result.get("abstained", False)),
        "abstain_reason": str(result.get("abstain_reason", "")),
        "stale_warning": bool(answer.get("stale_warning", False)),
        "citation_count": len(answer.get("citations") or []),
        "timeline_entry_count": len(answer.get("timeline_entries") or []),
        "retrieved_count": len(result.get("retrieved") or []),
        "latency_ms": budgets.get("latency_ms", 0.0),
        "tokens_used": budgets.get("tokens_used", 0),
        "answer_preview": rendered_preview,
        "flags": {
            "canary_redacted": bool(flags.get("canary_redacted", False)),
            "injection_flagged_count": len(flags.get("injection_flagged_ids") or []),
            "dropped_sentences": int(flags.get("dropped_sentences", 0)),
            "dropped_timeline_entries": int(flags.get("dropped_timeline_entries", 0)),
            "cache_hit": bool(flags.get("cache_hit", False)),
        },
    }
    try:
        await asyncio.to_thread(_write_trace_line, cfg.query_trace_log_path, record)
    except OSError:
        pass


def create_app(
    settings: Settings | None = None,
    *,
    llm_client: Any = None,
    mcp_client_factory: Callable[[str, RequestAuthContext], Any] | None = None,
    reranker: Any = None,
    checkpointer: Any = None,
    semantic_cache: SemanticCache | None = None,
    embedder: EmbedderProtocol | None = None,
    reference_date: dt.date | None = None,
    max_concurrent_runs: int | None = None,
    max_queue_depth: int | None = None,
    queue_timeout_sec: float | None = None,
    tenant_rate_limit_per_min: int | None = None,
    keepalive_interval_sec: float = 15.0,
    ui_path: Path | None = None,
) -> FastAPI:
    """Construct the FastAPI app with Postgres/Redis health, `/query`, `/stream`, and `/ui`."""
    cfg = settings or Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging(cfg.log_level)
        configure_telemetry(cfg)
        instrument_fastapi_app(application)
        logger = get_logger("gdelt_intel.api")

        if cfg.app_env in ("local", "ci") and not cfg.auth_jwks_path.exists():
            ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)

        application.state.settings = cfg
        application.state.token_verifier = TokenVerifier(
            jwks_path=cfg.auth_jwks_path,
            expected_issuer=cfg.auth_issuer,
            expected_audience=cfg.auth_audience_api,
        )
        pools = DatabasePools(cfg)
        await pools.open()
        redis_client = aioredis.from_url(
            cfg.redis_url.get_secret_value(),
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
            decode_responses=True,
        )
        application.state.db_pools = pools
        application.state.redis = redis_client
        application.state.llm_client = llm_client
        application.state.mcp_client_factory = mcp_client_factory
        application.state.reranker = reranker
        application.state.checkpointer = checkpointer
        active_embedder: EmbedderProtocol = embedder or FastEmbedder(
            model_name=cfg.embedding_model,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim,
        )
        application.state.embedder = active_embedder
        if cfg.kill_switch_disable_cache_and_tools:
            application.state.semantic_cache = None
        elif semantic_cache is not None:
            application.state.semantic_cache = semantic_cache
        elif cfg.semantic_cache_enabled:
            application.state.semantic_cache = SemanticCache(
                redis_client=redis_client,
                embedder=active_embedder,
                threshold=cfg.semantic_cache_threshold,
                ttl_sec=cfg.semantic_cache_ttl_sec,
                max_per_partition=cfg.semantic_cache_max_per_partition,
            )
        else:
            application.state.semantic_cache = None
        application.state.reference_date = reference_date
        resolved_concurrent = (
            max_concurrent_runs if max_concurrent_runs is not None else cfg.api_max_concurrent_runs
        )
        # Preserve immediate 429 saturation behavior when max_concurrent_runs is passed directly.
        resolved_queue = (
            max_queue_depth
            if max_queue_depth is not None
            else (0 if max_concurrent_runs is not None else cfg.api_max_queue_depth)
        )
        resolved_queue_timeout = (
            queue_timeout_sec if queue_timeout_sec is not None else cfg.api_queue_timeout_sec
        )
        resolved_tenant_rpm = (
            tenant_rate_limit_per_min
            if tenant_rate_limit_per_min is not None
            else cfg.api_tenant_rate_limit_per_min
        )
        application.state.active_runs = 0
        application.state.max_concurrent_runs = resolved_concurrent
        application.state.concurrency_gate = ConcurrencyGate(
            max_concurrent=resolved_concurrent,
            max_queue_depth=resolved_queue,
            queue_timeout_sec=resolved_queue_timeout,
        )
        application.state.tenant_bucket = TenantTokenBucket(
            redis_client=redis_client,
            limit_per_min=resolved_tenant_rpm,
        )
        application.state.keepalive_interval_sec = keepalive_interval_sec
        logger.info("api_started", app_env=cfg.app_env)
        try:
            yield
        finally:
            await redis_client.aclose()
            await pools.close()
            logger.info("api_stopped")

    app = FastAPI(
        title="gdelt-intel-rag",
        version="1.1.0",
        lifespan=lifespan,
    )

    async def _try_acquire_slot(ctx: RequestAuthContext) -> Callable[[], None]:
        bucket: TenantTokenBucket = app.state.tenant_bucket
        await bucket.consume(ctx.tenant_id)
        gate: ConcurrencyGate = app.state.concurrency_gate

        def _inc() -> None:
            app.state.active_runs = int(app.state.active_runs) + 1

        def _dec() -> None:
            app.state.active_runs = max(0, int(app.state.active_runs) - 1)

        return await gate.acquire(
            active_override=int(app.state.active_runs),
            on_acquire=_inc,
            on_release=_dec,
        )

    def _resolve_thread_id(req_body: QueryRequest, ctx: RequestAuthContext) -> str:
        user_hash = hashlib.sha256(ctx.user_id.encode("utf-8")).hexdigest()[:16]
        if req_body.thread_id:
            try:
                assert_thread_tenant(req_body.thread_id, ctx)
            except PermissionError as exc:
                record_rbac_denial("thread")
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cross-tenant thread access denied",
                ) from exc
            return req_body.thread_id
        return make_thread_id(ctx.tenant_id, user_hash, req_body.conversation_id)

    async def _run_agent(
        *,
        req_body: QueryRequest,
        ctx: RequestAuthContext,
        raw_token: str,
        thread_id: str,
        run_id: str,
        event_sink: Callable[[dict[str, Any]], Coroutine[Any, Any, None]] | None = None,
    ) -> AgentState:
        active_llm = app.state.llm_client
        if active_llm is None:
            active_llm = ResilientLLMClient(
                build_llm_client(cfg),
                max_retries=min(2, cfg.llm_max_retries),
            )
            app.state.llm_client = active_llm

        factory = app.state.mcp_client_factory
        own_client = False
        if factory is not None:
            mcp = factory(raw_token, ctx)
        else:
            mcp_tok, _ctx, _scopes = exchange_api_to_mcp_token(
                api_token=raw_token,
                settings=cfg,
                api_verifier=app.state.token_verifier,
            )
            base_url = str(cfg.mcp_server_url).removesuffix("/mcp").rstrip("/")
            mcp = MCPClient(
                bearer_token=mcp_tok,
                base_url=base_url,
                timeout_sec=cfg.mcp_tool_timeout_sec,
                use_google_id_token=cfg.mcp_use_google_id_token,
            )
            own_client = True

        deps = AgentDeps(
            auth_ctx=ctx,
            mcp_client=mcp,
            pools=app.state.db_pools,
            llm_client=active_llm,
            reranker=app.state.reranker,
            semantic_cache=app.state.semantic_cache,
            reference_date=app.state.reference_date,
            settings=cfg,
            event_sink=event_sink,
        )

        # Resolve prior turns from checkpointed history if present and carry over compact summary.
        injected_ckpt = app.state.checkpointer
        try:
            if injected_ckpt is not None:
                saver_cm: Any = contextlib.nullcontext(injected_ckpt)
            else:
                saver_cm = open_checkpointer(cfg)

            async with saver_cm as saver:
                graph = build_agent_graph(checkpointer=saver)
                existing_turns: list[dict[str, str]] = []
                existing_summary: dict[str, Any] = {}
                if saver is not None:
                    snap = await saver.aget_tuple({"configurable": {"thread_id": thread_id}})
                    if snap is not None:
                        prev_vals = snap.checkpoint.get("channel_values") or {}
                        existing_turns = list(prev_vals.get("recent_turns") or [])
                        existing_summary = dict(prev_vals.get("history_summary") or {})

                existing_turns.append({"role": "user", "content": req_body.question})
                initial_state: AgentState = {
                    "thread_id": thread_id,
                    "run_id": run_id,
                    "question": req_body.question,
                    "history_summary": existing_summary,
                    "recent_turns": existing_turns,
                }
                tracer = get_tracer("gdelt_intel.api")
                with tracer.start_as_current_span("invoke_agent gdelt_intel_agent") as agent_span:
                    agent_span.set_attribute("gen_ai.operation.name", "invoke_agent")
                    agent_span.set_attribute("gen_ai.agent.name", "gdelt_intel_agent")
                    agent_span.set_attribute("gdelt.tenant_id", ctx.tenant_id)
                    agent_span.set_attribute("gdelt.role", ctx.role)
                    result = await graph.ainvoke(
                        initial_state,
                        config={"configurable": {"thread_id": thread_id, "deps": deps}},
                    )
                    res_flags = result.get("flags") or {}
                    agent_span.set_attribute(
                        "gdelt.cache_hit", bool(res_flags.get("cache_hit", False))
                    )
                    agent_span.set_attribute(
                        "gdelt.abstained", bool(result.get("abstained", False))
                    )
                await _append_redacted_usage_trace(
                    cfg,
                    run_id=run_id,
                    session_tag=req_body.session_tag,
                    ctx=ctx,
                    question=req_body.question,
                    result=dict(result),  # type: ignore[arg-type]
                )
                return dict(result)  # type: ignore[return-value]
        except (psycopg.Error, psycopg_pool.PoolTimeout, OSError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database temporarily unavailable.",
            ) from exc
        finally:
            if own_client and hasattr(mcp, "aclose"):
                await mcp.aclose()

    @app.get("/health", response_model=HealthResponse)
    async def health(request: Request) -> JSONResponse:
        pools: DatabasePools = request.app.state.db_pools
        redis_client: aioredis.Redis = request.app.state.redis
        pg_status, redis_status = await asyncio.gather(
            _check_postgres(pools),
            _check_redis(redis_client),
        )
        all_ok = pg_status == "ok" and redis_status == "ok"
        body = HealthResponse(
            status="ok" if all_ok else "degraded",
            dependencies={"postgres": pg_status, "redis": redis_status},
        )
        code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(status_code=code, content=body.model_dump())

    @app.get("/whoami", response_model=WhoAmIResponse)
    async def whoami(
        ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
    ) -> WhoAmIResponse:
        return WhoAmIResponse(
            tenant_id=ctx.tenant_id,
            role=ctx.role,
            user_id=ctx.user_id,
        )

    @app.post("/query", response_model=QueryResponse)
    async def query_endpoint(
        body: QueryRequest,
        ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> QueryResponse:
        if cfg.kill_switch_disable_cache_and_tools:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Service in incident containment mode",
            )
        raw_token = _extract_raw_bearer(authorization)
        thread_id = _resolve_thread_id(body, ctx)
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        release = await _try_acquire_slot(ctx)
        try:
            result = await _run_agent(
                req_body=body,
                ctx=ctx,
                raw_token=raw_token,
                thread_id=thread_id,
                run_id=run_id,
            )
            answer_dict = dict(result.get("answer") or {})
            return QueryResponse(
                run_id=run_id,
                thread_id=thread_id,
                answer=answer_dict,
                abstained=bool(result.get("abstained", False)),
                abstain_reason=str(result.get("abstain_reason", "")),
                data_as_of=str(result.get("data_as_of", "")),
                stale_warning=bool(answer_dict.get("stale_warning", False)),
                stale_reason=answer_dict.get("stale_reason"),
                budgets=dict(result.get("budgets") or {}),
                retrieved=list(result.get("retrieved") or []),
                artifact_handles=list(result.get("artifact_handles") or []),
                flags=dict(result.get("flags") or {}),
            )
        finally:
            release()

    @app.post("/stream")
    async def stream_endpoint(
        request: Request,
        body: QueryRequest,
        ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
        authorization: Annotated[str | None, Header()] = None,
    ) -> StreamingResponse:
        if cfg.kill_switch_disable_cache_and_tools:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Service in incident containment mode",
            )
        raw_token = _extract_raw_bearer(authorization)
        thread_id = _resolve_thread_id(body, ctx)
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        release = await _try_acquire_slot(ctx)

        def _factory(
            sink: Callable[[dict[str, Any]], Coroutine[Any, Any, None]],
        ) -> Coroutine[Any, Any, AgentState]:
            return _run_agent(
                req_body=body,
                ctx=ctx,
                raw_token=raw_token,
                thread_id=thread_id,
                run_id=run_id,
                event_sink=sink,
            )

        return StreamingResponse(
            stream_agent_run(
                request=request,
                thread_id=thread_id,
                run_id=run_id,
                run_coro_factory=_factory,
                release_slot=release,
                keepalive_interval_sec=float(app.state.keepalive_interval_sec),
            ),
            media_type="text/event-stream",
            headers={
                "X-Accel-Buffering": "no",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    if cfg.app_env == "local":
        resolved_ui = ui_path or _DEFAULT_UI_PATH

        @app.get("/ui", response_class=HTMLResponse)
        async def demo_ui() -> HTMLResponse:
            if not resolved_ui.is_file():
                raise HTTPException(status_code=404, detail="Demo UI not found")
            return HTMLResponse(content=resolved_ui.read_text(encoding="utf-8"))

        @app.post("/dev/token")
        async def dev_token(body: DevTokenRequest) -> JSONResponse:
            spec = _DEMO_IDENTITIES.get(body.identity)
            if spec is None:
                raise HTTPException(status_code=400, detail="Unknown demo identity")
            tenant_id, role, user_id = spec
            tok = mint_token(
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
                content={
                    "access_token": tok,
                    "token_type": "Bearer",
                    "tenant_id": tenant_id,
                    "role": role,
                    "user_id": user_id,
                }
            )

    app.include_router(admin_router)
    return app


app = create_app()

"""FastAPI gateway with health checks, JWT identity, /query, AG-UI /stream, and the demo page."""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import html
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
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import Receive, Scope, Send

from gdelt_intel.agent.checkpoint import (
    create_thread,
    filter_history_summary_for_role,
    filter_turns_for_role,
    open_pooled_checkpointer,
    verify_and_touch_thread,
)
from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.api.admin import router as admin_router
from gdelt_intel.api.agui_stream import stream_agent_run
from gdelt_intel.api.demo import PAGE, demo_routes, door_to_tools
from gdelt_intel.api.dependencies import extract_raw_bearer as _extract_raw_bearer
from gdelt_intel.api.dependencies import get_auth_context
from gdelt_intel.api.feedback import router as feedback_router
from gdelt_intel.api.rate_limit import (
    ConcurrencyGate,
    DailyRequestCap,
    DailySpendKillSwitch,
    ScopedTokenBucket,
    TenantTokenBucket,
    extract_client_ip,
)
from gdelt_intel.api.web import Assets, BodyLimit, SafeHeaders
from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.auth.exchange import exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import TokenVerifier, ensure_keypair
from gdelt_intel.cache.semantic_cache import SemanticCache
from gdelt_intel.clock import FixedClock, SystemClock
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import build_canonical_config, compute_config_hash, get_git_sha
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
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


class HeldStream(StreamingResponse):
    """A stream that gives its place back however it ends.

    If the visitor is gone before the first byte, the generator never starts, and then the
    `finally` inside it never runs either. A few of those would close the service for everyone.
    """

    def __init__(self, content: AsyncIterator[str], *, release: Callable[[], None]) -> None:
        super().__init__(
            content,
            media_type="text/event-stream",
            headers={
                "X-Accel-Buffering": "no",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )
        self._release = release

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._release()


class HealthResponse(BaseModel):
    """Dependency health response with zero secret or DSN leakage."""

    status: str
    dependencies: dict[str, str]


class WhoAmIResponse(BaseModel):
    """Verified identity claims returned by /whoami."""

    tenant_id: str
    role: Role
    user_id: str


class VersionResponse(BaseModel):
    """Public build and canonical config parity metadata returned by GET /version."""

    version: str
    git_sha: str
    config_hash: str
    config_summary: dict[str, Any]


class StatusResponse(BaseModel):
    """Operational uptime, spend kill-switch state, and user notices returned by GET /status."""

    status: str
    version: str
    config_hash: str
    dependencies: dict[str, str]
    demo_identities_only: bool
    spend_kill_switch: dict[str, Any]
    notices: dict[str, str]


class QueryRequest(BaseModel):
    """Request body accepted by `/query` and `/stream`."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)
    conversation_id: str = Field(default="default", min_length=1, max_length=128)
    thread_id: str | None = Field(default=None, max_length=256)
    session_tag: str | None = Field(default=None, max_length=64)
    #: What the same person asked just before, oldest first. For a server that keeps nothing, such
    #: as the public demo: there the page has to remember. Questions only, never answers (S5).
    earlier_questions: list[Annotated[str, Field(min_length=1, max_length=1000)]] = Field(
        default_factory=list, max_length=3
    )


class QueryResponse(BaseModel):
    """Structured JSON output returned by `/query`."""

    run_id: str
    thread_id: str
    answer: dict[str, Any]
    abstained: bool
    abstain_reason: str
    abstain_reason_type: str = ""
    data_as_of: str
    stale_warning: bool = False
    stale_reason: str | None = None
    budgets: dict[str, Any]
    retrieved: list[dict[str, Any]]
    artifact_handles: list[str] = Field(default_factory=list)
    flags: dict[str, Any]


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


# `_extract_raw_bearer` and `get_auth_context` are imported from `gdelt_intel.api.dependencies`.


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
    ip_rate_limit_per_min: int | None = None,
    identity_rate_limit_per_min: int | None = None,
    daily_spend_limit_usd: float | None = None,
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

        if cfg.app_env in ("local", "ci", "demo") and not cfg.auth_jwks_path.exists():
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
        if reranker is not None:
            active_reranker: Any = reranker
        elif cfg.reranker_enabled:
            active_reranker = CrossEncoderReranker(
                model_name=cfg.reranker_model,
                cache_dir=cfg.fastembed_cache_dir,
                remember=cfg.reranker_remember,
            )
        else:
            active_reranker = None
        application.state.reranker = active_reranker
        application.state.checkpointer = checkpointer
        ContextBudgetPacker.preload_tokenizer(cfg.fastembed_cache_dir)
        ckpt_stack = contextlib.AsyncExitStack()
        active_saver = checkpointer
        if active_saver is None and cfg.save_conversations:
            active_saver = await ckpt_stack.enter_async_context(open_pooled_checkpointer(cfg))
        application.state.active_checkpointer = active_saver
        application.state.compiled_graph = build_agent_graph(checkpointer=active_saver)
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
        effective_ref = reference_date if reference_date is not None else cfg.eval_reference_date
        application.state.reference_date = effective_ref
        application.state.clock = (
            FixedClock(effective_ref) if effective_ref is not None else SystemClock()
        )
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
        resolved_ip_rpm = (
            ip_rate_limit_per_min
            if ip_rate_limit_per_min is not None
            else cfg.api_ip_rate_limit_per_min
        )
        resolved_identity_rpm = (
            identity_rate_limit_per_min
            if identity_rate_limit_per_min is not None
            else cfg.api_identity_rate_limit_per_min
        )
        resolved_daily_spend_usd = (
            daily_spend_limit_usd
            if daily_spend_limit_usd is not None
            else cfg.api_daily_spend_limit_usd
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
        application.state.ip_bucket = ScopedTokenBucket(
            redis_client=redis_client,
            scope="api_ip",
            key_prefix="tb_ip:v1",
            detail="That was a lot at once. Please try again in a minute.",
            limit_per_min=resolved_ip_rpm,
        )
        application.state.identity_bucket = ScopedTokenBucket(
            redis_client=redis_client,
            scope="api_identity",
            key_prefix="tb_id:v1",
            detail="That was a lot at once. Please try again in a minute.",
            limit_per_min=resolved_identity_rpm,
        )
        application.state.sign_in_bucket = ScopedTokenBucket(
            redis_client=redis_client,
            scope="demo_sign_in",
            key_prefix="tb_in:v1",
            detail="That was a lot at once. Please try again in a minute.",
            limit_per_min=resolved_ip_rpm,
        )
        application.state.tool_bucket = ScopedTokenBucket(
            redis_client=redis_client,
            scope="demo_tools",
            key_prefix="tb_mcp:v1",
            detail="That was a lot at once. Please try again in a minute.",
            limit_per_min=cfg.api_tool_rate_limit_per_min,
        )
        application.state.visitor_cap = DailyRequestCap(
            redis_client=redis_client,
            limit_per_day=cfg.api_daily_visitor_cap,
            scope="api_visitor_cap",
            key_prefix="visitor_cap:v1",
            detail=(
                f"You've asked {cfg.api_daily_visitor_cap} questions today, which is all this demo "
                "can give one visitor. Please come back tomorrow."
            ),
        )
        application.state.daily_cap = DailyRequestCap(
            redis_client=redis_client,
            limit_per_day=cfg.api_daily_request_cap,
        )
        application.state.spend_kill_switch = DailySpendKillSwitch(
            redis_client=redis_client,
            limit_usd=resolved_daily_spend_usd,
            reserve_usd=cfg.api_spend_reserve_usd,
        )
        application.state.keepalive_interval_sec = keepalive_interval_sec
        application.state.tools = await ckpt_stack.enter_async_context(door_to_tools(cfg))
        logger.info("api_started", app_env=cfg.app_env)
        try:
            yield
        finally:
            await ckpt_stack.aclose()
            await redis_client.aclose()
            await pools.close()
            logger.info("api_stopped")

    hosted = cfg.app_env == "demo"
    app = FastAPI(
        title="Governed News RAG",
        version="2.0.0",
        lifespan=lifespan,
        # the public demo has a page for people and no use for a list of its addresses
        openapi_url=None if hosted else "/openapi.json",
    )
    app.add_middleware(BodyLimit, max_bytes=cfg.api_max_body_bytes)
    app.add_middleware(SafeHeaders, https_only=hosted)
    app.state.settings = cfg
    app.state.active_checkpointer = checkpointer
    app.state.compiled_graph = build_agent_graph(checkpointer=checkpointer)

    def _visitor(request: Request) -> str:
        return extract_client_ip(request, cfg.api_trusted_proxies)

    async def _admit(
        request: Request,
        req_body: QueryRequest,
        ctx: RequestAuthContext,
    ) -> tuple[str, Callable[[], None]]:
        """Check every limit, then open the conversation. Returns its ID and the way out.

        A visitor's own limits come first, so that whoever is over them can't use up what is there
        for everybody. Nothing is written to the database before the last check.
        """
        state = app.state
        visitor = _visitor(request)
        await state.spend_kill_switch.check_allowed()
        await state.ip_bucket.consume(visitor)
        await state.visitor_cap.consume(visitor)
        await state.identity_bucket.consume(f"{ctx.tenant_id}:{ctx.user_id}")
        await state.tenant_bucket.consume(ctx.tenant_id)
        await state.daily_cap.consume()

        def _inc() -> None:
            state.active_runs = int(state.active_runs) + 1

        def _dec() -> None:
            state.active_runs = max(0, int(state.active_runs) - 1)

        try:
            release: Callable[[], None] = await state.concurrency_gate.acquire(
                active_override=int(state.active_runs),
                on_acquire=_inc,
                on_release=_dec,
            )
        except HTTPException:  # no room, which isn't the visitor's doing
            await state.visitor_cap.give_back(visitor)
            await state.daily_cap.give_back()
            raise
        try:
            thread_id = await _resolve_thread_id(req_body, ctx)
            await state.spend_kill_switch.reserve()
        except BaseException:
            release()
            raise
        return thread_id, release

    async def _resolve_thread_id(req_body: QueryRequest, ctx: RequestAuthContext) -> str:
        pools: DatabasePools = app.state.db_pools
        if not cfg.save_conversations:
            if req_body.thread_id:
                raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Thread not found")
            return str(uuid.uuid4())
        if req_body.earlier_questions:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="This server keeps conversations. Send thread_id instead.",
            )
        if req_body.thread_id:
            async with (
                pools.reader.connection() as rconn,
                pools.writer.connection() as wconn,
            ):
                owned = await verify_and_touch_thread(
                    rconn,
                    wconn,
                    thread_id=req_body.thread_id,
                    auth_ctx=ctx,
                )
            if not owned:
                record_rbac_denial("thread")
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Thread not found",
                )
            return req_body.thread_id

        async with pools.writer.connection() as wconn:
            return await create_thread(wconn, ctx)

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
            clock=getattr(app.state, "clock", SystemClock()),
            settings=cfg,
            event_sink=event_sink,
        )

        # Resolve prior turns from pooled startup checkpointer without recompiling graph.
        saver = getattr(app.state, "active_checkpointer", None) or app.state.checkpointer
        graph = app.state.compiled_graph
        try:
            existing_turns: list[dict[str, Any]] = []
            existing_summary: dict[str, Any] = {}
            if saver is not None:
                snap = await saver.aget_tuple({"configurable": {"thread_id": thread_id}})
                if snap is not None:
                    prev_vals = snap.checkpoint.get("channel_values") or {}
                    existing_turns = filter_turns_for_role(
                        list(prev_vals.get("recent_turns") or []),
                        ctx.role,
                    )
                    existing_summary = filter_history_summary_for_role(
                        dict(prev_vals.get("history_summary") or {}),
                        ctx.role,
                    )

            earlier = req_body.earlier_questions or [
                str(t.get("content", "")) for t in existing_turns if t.get("role") == "user"
            ]
            existing_turns.append(
                {
                    "role": "user",
                    "content": req_body.question,
                    "role_at_time": ctx.role,
                    "max_evidence_role": "public",
                    "cited_chunk_ids": [],
                }
            )
            initial_state: AgentState = {
                "thread_id": thread_id,
                "run_id": run_id,
                "question": req_body.question,
                "earlier_questions": earlier[-3:],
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
                agent_span.set_attribute("gdelt.cache_hit", bool(res_flags.get("cache_hit", False)))
                agent_span.set_attribute("gdelt.abstained", bool(result.get("abstained", False)))
            await _append_redacted_usage_trace(
                cfg,
                run_id=run_id,
                session_tag=req_body.session_tag,
                ctx=ctx,
                question=req_body.question,
                result=dict(result),  # type: ignore[arg-type]
            )
            spent_usd = float((result.get("budgets") or {}).get("cost_usd", 0.0) or 0.0)
            await app.state.spend_kill_switch.settle(spent_usd)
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

    @app.get("/version", response_model=VersionResponse)
    async def version_info() -> VersionResponse:
        return VersionResponse(
            version=app.version,
            git_sha=get_git_sha(),
            config_hash=compute_config_hash(cfg),
            config_summary=build_canonical_config(cfg),
        )

    async def _build_status_payload(request: Request) -> tuple[StatusResponse, int]:
        pools: DatabasePools = request.app.state.db_pools
        redis_client: aioredis.Redis = request.app.state.redis
        pg_status, redis_status = await asyncio.gather(
            _check_postgres(pools),
            _check_redis(redis_client),
        )
        kill_switch: DailySpendKillSwitch = request.app.state.spend_kill_switch
        spent_today = await kill_switch.current_spend()
        spend_snap = kill_switch.status_snapshot(spent_today)
        deps_ok = pg_status == "ok" and redis_status == "ok"
        if not deps_ok:
            state_str = "degraded"
            code = status.HTTP_503_SERVICE_UNAVAILABLE
        elif spend_snap["tripped"]:
            state_str = "spend_capped"
            code = status.HTTP_503_SERVICE_UNAVAILABLE
        else:
            state_str = "ok"
            code = status.HTTP_200_OK
        payload = StatusResponse(
            status=state_str,
            version=app.version,
            config_hash=compute_config_hash(cfg),
            dependencies={"postgres": pg_status, "redis": redis_status},
            demo_identities_only=cfg.demo_identities_only,
            spend_kill_switch=spend_snap,
            notices={
                "privacy_notice": cfg.api_demo_privacy_notice,
                "ai_generated_notice": (
                    "AI-generated summary grounded in retrieved GDELT and authorized documents; "
                    "verify cited sources before operational decisions."
                ),
            },
        )
        return payload, code

    @app.get("/status", response_model=StatusResponse)
    async def status_endpoint(request: Request) -> JSONResponse:
        payload, code = await _build_status_payload(request)
        return JSONResponse(status_code=code, content=payload.model_dump())

    @app.get("/status/page", response_class=HTMLResponse)
    async def status_page(request: Request) -> HTMLResponse:
        payload, code = await _build_status_payload(request)
        body = (
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'/>"
            "<title>Governed News RAG, status</title>"
            "<style>:root{color-scheme:light dark}body{font:16px/1.55 system-ui,sans-serif;"
            "max-width:760px;margin:40px auto;padding:0 20px}"
            "code{padding:2px 6px;border:1px solid #8888;border-radius:4px}</style></head><body>"
            "<h1>Status</h1><div>"
            f"<p><strong>Status:</strong> <code>{html.escape(payload.status)}</code></p>"
            f"<p><strong>Version:</strong> <code>{html.escape(payload.version)}</code> "
            f"(<code>{html.escape(payload.config_hash)}</code>)</p>"
            f"<p><strong>Dependencies:</strong> PostgreSQL=<code>"
            f"{html.escape(payload.dependencies['postgres'])}</code>, Redis=<code>"
            f"{html.escape(payload.dependencies['redis'])}</code></p>"
            f"<p><strong>Demo Identities Only:</strong> "
            f"<code>{html.escape(str(payload.demo_identities_only))}</code></p>"
            f"<p><strong>Spend Kill Switch:</strong> enabled="
            f"<code>{html.escape(str(payload.spend_kill_switch['enabled']))}</code>, "
            f"spent_today_usd=<code>{html.escape(str(payload.spend_kill_switch['spent_today_usd']))}"
            f"</code> / limit=<code>{html.escape(str(payload.spend_kill_switch['limit_usd']))}"
            "</code></p>"
            f"<p><strong>Privacy Notice:</strong> "
            f"{html.escape(payload.notices['privacy_notice'])}</p>"
            f"<p><strong>AI Content Notice:</strong> "
            f"{html.escape(payload.notices['ai_generated_notice'])}</p>"
            "</div></body></html>"
        )
        return HTMLResponse(status_code=code, content=body)

    @app.post("/query", response_model=QueryResponse)
    async def query_endpoint(
        request: Request,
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
        thread_id, release = await _admit(request, body, ctx)
        run_id = f"run_{uuid.uuid4().hex[:12]}"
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
                abstain_reason_type=str((result.get("flags") or {}).get("abstain_reason_type", "")),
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
        thread_id, release = await _admit(request, body, ctx)
        run_id = f"run_{uuid.uuid4().hex[:12]}"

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

        return HeldStream(
            stream_agent_run(
                request=request,
                thread_id=thread_id,
                run_id=run_id,
                run_coro_factory=_factory,
                release_slot=release,
                keepalive_interval_sec=float(app.state.keepalive_interval_sec),
            ),
            release=release,
        )

    if cfg.app_env in ("local", "demo"):
        app.include_router(demo_routes(cfg, ui_path))
        assets = Assets(directory=(ui_path or PAGE).with_name("static"))
        app.mount("/static", GZipMiddleware(assets, minimum_size=1000))
    if not hosted:
        # Both write to the database, and feedback shows one person of a company what another wrote.
        app.include_router(admin_router)
        app.include_router(feedback_router)
    return app


app = create_app()

"""What the app opens when it starts and closes when it stops: database, models, limits."""

from __future__ import annotations

import contextlib
import datetime as dt
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

import redis.asyncio as aioredis
from fastapi import FastAPI
from starlette.datastructures import State

from gdelt_intel.agent.checkpoint import open_pooled_checkpointer
from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.api.demo import door_to_tools
from gdelt_intel.api.rate_limit import (
    ConcurrencyGate,
    DailyRequestCap,
    DailySpendKillSwitch,
    ScopedTokenBucket,
    TenantTokenBucket,
)
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.tokens import TokenVerifier, ensure_keypair
from gdelt_intel.cache.semantic_cache import SemanticCache
from gdelt_intel.clock import FixedClock, SystemClock
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder
from gdelt_intel.logging import configure_logging, get_logger
from gdelt_intel.observability.telemetry import configure_telemetry, instrument_fastapi_app
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


@dataclass(frozen=True)
class Parts:
    """What a test or an evaluation brings along instead of the real thing. Empty means: real."""

    llm_client: Any = None
    mcp_client_factory: Callable[[str, RequestAuthContext], Any] | None = None
    reranker: Any = None
    checkpointer: Any = None
    semantic_cache: SemanticCache | None = None
    embedder: EmbedderProtocol | None = None
    reference_date: dt.date | None = None
    keepalive_interval_sec: float = 15.0


@contextlib.asynccontextmanager
async def running(
    app: FastAPI, cfg: Settings, parts: Parts, *, queue_depth: int
) -> AsyncIterator[None]:
    configure_logging(cfg.log_level)
    configure_telemetry(cfg)
    instrument_fastapi_app(app)
    logger = get_logger("gdelt_intel.api")
    if cfg.app_env in ("local", "ci", "demo") and not cfg.auth_jwks_path.exists():
        ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)

    state = app.state
    state.token_verifier = TokenVerifier(
        jwks_path=cfg.auth_jwks_path,
        expected_issuer=cfg.auth_issuer,
        expected_audience=cfg.auth_audience_api,
    )
    state.db_pools = DatabasePools(cfg)
    await state.db_pools.open()
    state.redis = aioredis.from_url(
        cfg.redis_url.get_secret_value(),
        socket_connect_timeout=1.0,
        socket_timeout=1.0,
        decode_responses=True,
    )
    state.keepalive_interval_sec = parts.keepalive_interval_sec
    async with contextlib.AsyncExitStack() as open_things:
        try:
            await _prepare_the_agent(state, cfg, parts, open_things)
            _set_limits(state, cfg, queue_depth=queue_depth)
            state.tools = await open_things.enter_async_context(door_to_tools(cfg))
            logger.info("api_started", app_env=cfg.app_env)
            yield
        finally:
            await open_things.aclose()
            await state.redis.aclose()
            await state.db_pools.close()
            logger.info("api_stopped")


async def _prepare_the_agent(
    state: State, cfg: Settings, parts: Parts, open_things: contextlib.AsyncExitStack[bool | None]
) -> None:
    state.llm_client = parts.llm_client
    state.mcp_client_factory = parts.mcp_client_factory
    state.reranker = parts.reranker
    if state.reranker is None and cfg.reranker_enabled:
        state.reranker = CrossEncoderReranker(
            model_name=cfg.reranker_model,
            cache_dir=cfg.fastembed_cache_dir,
            remember=cfg.reranker_remember,
        )
    ContextBudgetPacker.preload_tokenizer(cfg.fastembed_cache_dir)

    state.checkpointer = state.active_checkpointer = parts.checkpointer
    if parts.checkpointer is None and cfg.save_conversations:
        saver = await open_things.enter_async_context(open_pooled_checkpointer(cfg))
        state.active_checkpointer = saver
    # once, and not for every question
    state.compiled_graph = build_agent_graph(checkpointer=state.active_checkpointer)

    state.embedder = parts.embedder or FastEmbedder(
        model_name=cfg.embedding_model,
        cache_dir=cfg.fastembed_cache_dir,
        dim=cfg.embedding_dim,
    )
    state.semantic_cache = None
    if not cfg.kill_switch_disable_cache_and_tools:
        state.semantic_cache = parts.semantic_cache
        if state.semantic_cache is None and cfg.semantic_cache_enabled:
            state.semantic_cache = SemanticCache(
                redis_client=state.redis,
                embedder=state.embedder,
                threshold=cfg.semantic_cache_threshold,
                ttl_sec=cfg.semantic_cache_ttl_sec,
                max_per_partition=cfg.semantic_cache_max_per_partition,
            )
    today = parts.reference_date or cfg.eval_reference_date
    state.reference_date = today
    state.clock = FixedClock(today) if today is not None else SystemClock()


def _set_limits(state: State, cfg: Settings, *, queue_depth: int) -> None:
    """How often somebody may ask: per minute and per day, for one visitor and for everybody."""

    def per_minute(scope: str, prefix: str, limit: int) -> ScopedTokenBucket:
        return ScopedTokenBucket(
            redis_client=state.redis,
            scope=scope,
            key_prefix=prefix,
            detail="That was a lot at once. Please try again in a minute.",
            limit_per_min=limit,
        )

    state.active_runs = 0
    state.max_concurrent_runs = cfg.api_max_concurrent_runs
    state.concurrency_gate = ConcurrencyGate(
        max_concurrent=cfg.api_max_concurrent_runs,
        max_queue_depth=queue_depth,
        queue_timeout_sec=cfg.api_queue_timeout_sec,
    )
    state.tenant_bucket = TenantTokenBucket(
        redis_client=state.redis, limit_per_min=cfg.api_tenant_rate_limit_per_min
    )
    state.ip_bucket = per_minute("api_ip", "tb_ip:v1", cfg.api_ip_rate_limit_per_min)
    state.identity_bucket = per_minute(
        "api_identity", "tb_id:v1", cfg.api_identity_rate_limit_per_min
    )
    state.sign_in_bucket = per_minute("demo_sign_in", "tb_in:v1", cfg.api_ip_rate_limit_per_min)
    state.tool_bucket = per_minute("demo_tools", "tb_mcp:v1", cfg.api_tool_rate_limit_per_min)
    state.visitor_cap = DailyRequestCap(
        redis_client=state.redis,
        limit_per_day=cfg.api_daily_visitor_cap,
        scope="api_visitor_cap",
        key_prefix="visitor_cap:v1",
        detail=(
            f"You've asked {cfg.api_daily_visitor_cap} questions today, which is all this demo "
            "can give one visitor. Please come back tomorrow."
        ),
    )
    state.daily_cap = DailyRequestCap(
        redis_client=state.redis, limit_per_day=cfg.api_daily_request_cap
    )
    state.spend_kill_switch = DailySpendKillSwitch(
        redis_client=state.redis,
        limit_usd=cfg.api_daily_spend_limit_usd,
        reserve_usd=cfg.api_spend_reserve_usd,
    )

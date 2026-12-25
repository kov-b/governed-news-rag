"""The app: puts its parts together. What happens to a question is in `runs.py`."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from starlette.middleware.gzip import GZipMiddleware

from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.api import health, runs
from gdelt_intel.api.admin import router as admin_router
from gdelt_intel.api.demo import PAGE, demo_routes
from gdelt_intel.api.errors import same_shape_for_all
from gdelt_intel.api.feedback import router as feedback_router
from gdelt_intel.api.startup import Parts, running
from gdelt_intel.api.web import Assets, BodyLimit, SafeHeaders
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.cache.semantic_cache import SemanticCache
from gdelt_intel.clock import SystemClock
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.embedder import EmbedderProtocol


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
    """What comes after the settings is for tests and evaluations: they bring parts of their own."""
    cfg = settings or Settings()
    limits = {
        "api_max_concurrent_runs": max_concurrent_runs,
        "api_queue_timeout_sec": queue_timeout_sec,
        "api_tenant_rate_limit_per_min": tenant_rate_limit_per_min,
        "api_ip_rate_limit_per_min": ip_rate_limit_per_min,
        "api_identity_rate_limit_per_min": identity_rate_limit_per_min,
        "api_daily_spend_limit_usd": daily_spend_limit_usd,
    }
    cfg = cfg.model_copy(update={name: v for name, v in limits.items() if v is not None})
    if max_queue_depth is None:
        # whoever sets the number of places directly wants a full house to say so at once
        max_queue_depth = 0 if max_concurrent_runs is not None else cfg.api_max_queue_depth
    parts = Parts(
        llm_client=llm_client,
        mcp_client_factory=mcp_client_factory,
        reranker=reranker,
        checkpointer=checkpointer,
        semantic_cache=semantic_cache,
        embedder=embedder,
        reference_date=reference_date,
        keepalive_interval_sec=keepalive_interval_sec,
    )

    hosted = cfg.app_env == "demo"
    app = FastAPI(
        title="Governed News RAG",
        version="2.0.0",
        lifespan=lambda app: running(app, cfg, parts, queue_depth=max_queue_depth),
        # the public demo has a page for people and no use for a list of its addresses
        openapi_url=None if hosted else "/openapi.json",
    )
    app.add_middleware(BodyLimit, max_bytes=cfg.api_max_body_bytes)
    app.add_middleware(SafeHeaders, https_only=hosted)
    app.state.settings = cfg
    app.state.clock = SystemClock()
    app.state.active_checkpointer = checkpointer
    app.state.compiled_graph = build_agent_graph(checkpointer=checkpointer)

    same_shape_for_all(app)
    app.include_router(health.router)
    app.include_router(runs.router)
    # the same under an address that will stay when a second version comes (docs/API.md)
    app.include_router(runs.router, prefix="/v1", include_in_schema=False)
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

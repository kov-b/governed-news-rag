"""Is it awake, which version runs, and how much of the day's money is left."""

from __future__ import annotations

import asyncio
import html
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, JSONResponse

from gdelt_intel.api.dependencies import get_auth_context
from gdelt_intel.api.models import HealthResponse, StatusResponse, VersionResponse, WhoAmIResponse
from gdelt_intel.api.rate_limit import DailySpendKillSwitch
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import build_canonical_config, compute_config_hash, get_git_sha
from gdelt_intel.db.pool import DatabasePools

router = APIRouter()


async def check_postgres(pools: DatabasePools) -> str:
    try:
        async with asyncio.timeout(1.0):
            async with pools.reader.connection() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    await cur.fetchone()
        return "ok"
    except Exception:
        return "unavailable"


async def check_redis(redis_client: aioredis.Redis) -> str:
    try:
        async with asyncio.timeout(1.0):
            pong = await redis_client.ping()
        return "ok" if pong else "unavailable"
    except Exception:
        return "unavailable"


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> JSONResponse:
    pools: DatabasePools = request.app.state.db_pools
    redis_client: aioredis.Redis = request.app.state.redis
    pg_status, redis_status = await asyncio.gather(
        check_postgres(pools),
        check_redis(redis_client),
    )
    all_ok = pg_status == "ok" and redis_status == "ok"
    body = HealthResponse(
        status="ok" if all_ok else "degraded",
        dependencies={"postgres": pg_status, "redis": redis_status},
    )
    code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=body.model_dump())


@router.get("/whoami", response_model=WhoAmIResponse)
async def whoami(
    ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
) -> WhoAmIResponse:
    return WhoAmIResponse(
        tenant_id=ctx.tenant_id,
        role=ctx.role,
        user_id=ctx.user_id,
    )


@router.get("/version", response_model=VersionResponse)
async def version_info(request: Request) -> VersionResponse:
    cfg: Settings = request.app.state.settings
    return VersionResponse(
        version=request.app.version,
        git_sha=get_git_sha(),
        config_hash=compute_config_hash(cfg),
        config_summary=build_canonical_config(cfg),
    )


async def _build_status_payload(request: Request) -> tuple[StatusResponse, int]:
    cfg: Settings = request.app.state.settings
    pools: DatabasePools = request.app.state.db_pools
    redis_client: aioredis.Redis = request.app.state.redis
    pg_status, redis_status = await asyncio.gather(
        check_postgres(pools),
        check_redis(redis_client),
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
        version=request.app.version,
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


@router.get("/status", response_model=StatusResponse)
async def status_endpoint(request: Request) -> JSONResponse:
    payload, code = await _build_status_payload(request)
    return JSONResponse(status_code=code, content=payload.model_dump())


@router.get("/status/page", response_class=HTMLResponse)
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

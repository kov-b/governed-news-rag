"""Unit tests for live demo hardening (`rate_limit.py`, `/status`, `/status/page`)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from redis.exceptions import RedisError

from gdelt_intel.api.rate_limit import (
    DailySpendKillSwitch,
    ScopedTokenBucket,
)


class _DummyRedis:
    def __init__(self, *, fail: bool = False) -> None:
        self._fail = fail
        self.kv: dict[str, str] = {}

    async def ping(self) -> bool:
        if self._fail:
            raise RedisError("redis down")
        return True

    async def get(self, key: str) -> str | None:
        if self._fail:
            raise RedisError("redis down")
        return self.kv.get(key)

    async def incrbyfloat(self, key: str, delta: float) -> float:
        if self._fail:
            raise RedisError("redis down")
        val = float(self.kv.get(key, "0")) + float(delta)
        self.kv[key] = str(val)
        return val

    async def expire(self, key: str, ttl: int) -> bool:
        return True

    async def eval(self, *args: object) -> list[int]:
        if self._fail:
            raise RedisError("redis down")
        return [1, 0]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_scoped_token_bucket_redis_and_fallback() -> None:
    ok_redis = _DummyRedis(fail=False)
    ip_bucket = ScopedTokenBucket(
        redis_client=ok_redis,  # type: ignore[arg-type]
        scope="api_ip",
        key_prefix="tb_ip:v1",
        detail="IP limit exceeded.",
        limit_per_min=8,
    )
    assert await ip_bucket.consume("203.0.113.10") is False

    # Fallback mode divides limit by 4 -> limit 8 -> 2 fallback tokens
    down_redis = _DummyRedis(fail=True)
    id_bucket = ScopedTokenBucket(
        redis_client=down_redis,  # type: ignore[arg-type]
        scope="api_identity",
        key_prefix="tb_id:v1",
        detail="Identity limit exceeded.",
        limit_per_min=8,
    )
    assert await id_bucket.consume("acme_corp:u1") is True
    assert await id_bucket.consume("acme_corp:u1") is True
    with pytest.raises(HTTPException) as exc:
        await id_bucket.consume("acme_corp:u1")
    assert exc.value.status_code == 429
    assert exc.value.headers is not None
    assert "Retry-After" in exc.value.headers


@pytest.mark.unit
@pytest.mark.asyncio
async def test_daily_spend_kill_switch_trips_and_snapshots() -> None:
    redis = _DummyRedis(fail=False)
    ks = DailySpendKillSwitch(
        redis_client=redis,  # type: ignore[arg-type]
        limit_usd=1.50,
    )
    assert await ks.check_allowed() == 0.0
    after_one = await ks.record_spend(0.80)
    assert after_one == pytest.approx(0.80)
    assert ks.status_snapshot(after_one)["tripped"] is False

    after_two = await ks.record_spend(0.75)
    assert after_two == pytest.approx(1.55)
    assert ks.status_snapshot(after_two)["tripped"] is True

    with pytest.raises(HTTPException) as exc:
        await ks.check_allowed()
    assert exc.value.status_code == 503

    # Fallback on Redis failure stays deterministic in-memory
    ks_mem = DailySpendKillSwitch(
        redis_client=_DummyRedis(fail=True),  # type: ignore[arg-type]
        limit_usd=0.50,
    )
    await ks_mem.record_spend(0.60)
    with pytest.raises(HTTPException) as exc_mem:
        await ks_mem.check_allowed()
    assert exc_mem.value.status_code == 503


@pytest.mark.unit
@pytest.mark.asyncio
async def test_status_endpoints_report_notices_and_kill_switch_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from gdelt_intel.api import health
    from gdelt_intel.api import main as api_main
    from gdelt_intel.config import Settings

    monkeypatch.setattr(health, "check_postgres", AsyncMock(return_value="ok"))
    app = api_main.create_app(Settings(demo_identities_only=True, api_daily_spend_limit_usd=2.0))
    assert isinstance(app, FastAPI)

    redis = _DummyRedis(fail=False)
    app.state.db_pools = SimpleNamespace(reader=None)
    app.state.redis = redis
    app.state.spend_kill_switch = DailySpendKillSwitch(
        redis_client=redis,  # type: ignore[arg-type]
        limit_usd=2.0,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/status")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["demo_identities_only"] is True
        assert body["spend_kill_switch"]["enabled"] is True
        assert "privacy_notice" in body["notices"]
        assert "ai_generated_notice" in body["notices"]

        page = await client.get("/status/page")
        assert page.status_code == 200
        assert "Governed News RAG" in page.text
        assert "AI Content Notice" in page.text

        await app.state.spend_kill_switch.record_spend(2.5)
        capped = await client.get("/status")
        assert capped.status_code == 503
        assert capped.json()["status"] == "spend_capped"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_the_fallback_forgets_visitors_who_have_all_their_tokens_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """While Redis was down, every new address stayed in memory for good (31 December 2026)."""
    now = 1000.0
    monkeypatch.setattr("gdelt_intel.api.rate_limit.time.monotonic", lambda: now)
    bucket = ScopedTokenBucket(
        redis_client=_DummyRedis(fail=True),  # type: ignore[arg-type]
        scope="api_ip",
        key_prefix="tb_ip:v1",
        detail="IP limit exceeded.",
        limit_per_min=8,
    )
    for n in range(500):
        await bucket.consume(f"visitor {n}")
    now += 30
    await bucket.consume("somebody")
    await bucket.consume("somebody")
    assert len(bucket._mem_buckets) == 501
    now += 31  # the first 500 are full again, which is what a new one is
    with pytest.raises(HTTPException):  # and whoever used theirs up is not forgotten with them
        for _ in range(3):
            await bucket.consume("somebody")
    assert set(bucket._mem_buckets) == {"somebody"}

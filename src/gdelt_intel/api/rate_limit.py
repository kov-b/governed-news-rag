"""API concurrency backpressure semaphore/queue and per-tenant token bucket."""

from __future__ import annotations

import asyncio
import datetime as dt
import ipaddress
import math
import time
from collections.abc import Callable
from dataclasses import dataclass

import redis.asyncio as aioredis
from fastapi import HTTPException, Request, status
from redis.exceptions import RedisError

from gdelt_intel.logging import get_logger
from gdelt_intel.observability.metrics import record_rate_limit_rejection

_logger = get_logger("gdelt_intel.api.rate_limit")

_RATE_BUCKET_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local capacity = tonumber(ARGV[2])
local refill_per_sec = tonumber(ARGV[3])
local ttl_sec = tonumber(ARGV[4])

local data = redis.call("HMGET", key, "tokens", "ts")
local tokens = tonumber(data[1])
local last_ts = tonumber(data[2])
if tokens == nil or last_ts == nil then
    tokens = capacity
    last_ts = now
else
    local elapsed = math.max(0, now - last_ts)
    tokens = math.min(capacity, tokens + elapsed * refill_per_sec)
    last_ts = now
end

if tokens < 1.0 then
    local retry_after = math.ceil((1.0 - tokens) / math.max(refill_per_sec, 0.001))
    redis.call("HSET", key, "tokens", tostring(tokens), "ts", tostring(last_ts))
    redis.call("EXPIRE", key, ttl_sec)
    return {0, retry_after}
end

tokens = tokens - 1.0
redis.call("HSET", key, "tokens", tostring(tokens), "ts", tostring(last_ts))
redis.call("EXPIRE", key, ttl_sec)
return {1, 0}
"""


class ConcurrencyGate:
    """Bounded `asyncio.Semaphore` + bounded wait queue emitting HTTP 429 + `Retry-After`."""

    def __init__(
        self,
        *,
        max_concurrent: int = 16,
        max_queue_depth: int = 16,
        queue_timeout_sec: float = 5.0,
    ) -> None:
        self._max_concurrent = max(1, max_concurrent)
        self._max_queue_depth = max(0, max_queue_depth)
        self._queue_timeout_sec = max(0.01, queue_timeout_sec)
        self._semaphore = asyncio.Semaphore(self._max_concurrent)
        self._in_flight = 0
        self._queued = 0

    @property
    def max_concurrent(self) -> int:
        return self._max_concurrent

    @property
    def in_flight(self) -> int:
        return self._in_flight

    async def acquire(
        self,
        *,
        active_override: int = 0,
        on_acquire: Callable[[], None] | None = None,
        on_release: Callable[[], None] | None = None,
    ) -> Callable[[], None]:
        """Acquire a concurrency slot or wait in bounded queue; raise 429 if saturated/timed out."""
        effective_busy = max(self._in_flight, active_override)
        if effective_busy >= self._max_concurrent:
            if self._queued >= self._max_queue_depth:
                record_rate_limit_rejection("api_concurrency")
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Agent concurrency queue full; retry shortly.",
                    headers={"Retry-After": "5"},
                )

        # Preserve compatibility with external `app.state.active_runs` saturation checks.
        if active_override >= self._max_concurrent and self._in_flight < active_override:
            record_rate_limit_rejection("api_concurrency")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Agent concurrency limit reached; retry shortly.",
                headers={"Retry-After": "5"},
            )

        self._queued += 1
        try:
            async with asyncio.timeout(self._queue_timeout_sec):
                await self._semaphore.acquire()
        except TimeoutError as exc:
            record_rate_limit_rejection("api_concurrency")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Agent concurrency wait timed out; retry shortly.",
                headers={"Retry-After": "5"},
            ) from exc
        finally:
            self._queued = max(0, self._queued - 1)

        self._in_flight += 1
        if on_acquire is not None:
            on_acquire()

        released = False

        def _release() -> None:
            nonlocal released
            if not released:
                released = True
                self._in_flight = max(0, self._in_flight - 1)
                self._semaphore.release()
                if on_release is not None:
                    on_release()

        return _release


@dataclass
class _MemBucket:
    tokens: float
    last_ts: float


class ScopedTokenBucket:
    """Generic Redis Lua token bucket with stricter in-memory fallback (`limit // 4`)."""

    def __init__(
        self,
        *,
        redis_client: aioredis.Redis,
        scope: str,
        key_prefix: str,
        detail: str,
        limit_per_min: int = 60,
        redis_timeout_sec: float = 0.5,
    ) -> None:
        self._redis = redis_client
        self._scope = scope
        self._key_prefix = key_prefix
        self._detail = detail
        self._limit_per_min = max(1, limit_per_min)
        self._fallback_limit_per_min = max(1, limit_per_min // 4)
        self._redis_timeout_sec = redis_timeout_sec
        self._mem_buckets: dict[str, _MemBucket] = {}

    def _consume_fallback(self, subject_id: str) -> tuple[bool, int]:
        now = time.monotonic()
        cap = float(self._fallback_limit_per_min)
        rate = cap / 60.0
        bucket = self._mem_buckets.get(subject_id)
        if bucket is None:
            bucket = _MemBucket(tokens=cap, last_ts=now)
            self._mem_buckets[subject_id] = bucket
        else:
            elapsed = max(0.0, now - bucket.last_ts)
            bucket.tokens = min(cap, bucket.tokens + elapsed * rate)
            bucket.last_ts = now

        if bucket.tokens < 1.0:
            retry_after = max(1, math.ceil((1.0 - bucket.tokens) / max(rate, 0.001)))
            return False, retry_after
        bucket.tokens -= 1.0
        return True, 0

    async def consume(self, subject_id: str) -> bool:
        """Consume 1 token for `subject_id` (True on Redis fallback) or raise HTTP 429."""
        key = f"{self._key_prefix}:{subject_id}"
        now = time.time()
        cap = float(self._limit_per_min)
        rate = cap / 60.0
        try:
            async with asyncio.timeout(self._redis_timeout_sec):
                res: list[int] = await self._redis.eval(
                    _RATE_BUCKET_LUA,
                    1,
                    key,
                    str(now),
                    str(cap),
                    str(rate),
                    "120",
                )
            allowed = int(res[0]) == 1
            retry_after = max(1, int(res[1])) if not allowed else 0
            used_fallback = False
        except (RedisError, TimeoutError, OSError, ValueError, TypeError) as exc:
            _logger.warning(
                "scoped_bucket_redis_fallback",
                scope=self._scope,
                subject_id=subject_id,
                error=str(exc),
            )
            allowed, retry_after = self._consume_fallback(subject_id)
            used_fallback = True

        if not allowed:
            record_rate_limit_rejection(self._scope)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=self._detail,
                headers={"Retry-After": str(retry_after)},
            )
        return used_fallback


class TenantTokenBucket(ScopedTokenBucket):
    """Per-tenant Redis token bucket with stricter in-memory fallback (`limit // 4`)."""

    def __init__(
        self,
        *,
        redis_client: aioredis.Redis,
        limit_per_min: int = 120,
        redis_timeout_sec: float = 0.5,
    ) -> None:
        super().__init__(
            redis_client=redis_client,
            scope="api_tenant",
            key_prefix="tb:v1",
            detail="Tenant request rate limit exceeded.",
            limit_per_min=limit_per_min,
            redis_timeout_sec=redis_timeout_sec,
        )


def extract_client_ip(request: Request) -> str:
    """Resolve the client IP from `X-Forwarded-For` or peer address safely."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        candidate = forwarded.split(",", 1)[0].strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


class DailySpendKillSwitch:
    """UTC-day LLM/GPU spend kill switch backed by Redis with in-memory fallback."""

    def __init__(
        self,
        *,
        redis_client: aioredis.Redis,
        limit_usd: float = 0.0,
        redis_timeout_sec: float = 0.5,
    ) -> None:
        self._redis = redis_client
        self._limit_usd = max(0.0, float(limit_usd))
        self._redis_timeout_sec = redis_timeout_sec
        self._mem_spend: dict[str, float] = {}

    @property
    def enabled(self) -> bool:
        return self._limit_usd > 0.0

    @property
    def limit_usd(self) -> float:
        return self._limit_usd

    @staticmethod
    def _day_key() -> str:
        return dt.datetime.now(dt.UTC).date().isoformat()

    async def current_spend(self) -> float:
        """Return recorded UTC-day spend in USD without mutating counters."""
        if not self.enabled:
            return 0.0
        day_key = self._day_key()
        redis_key = f"daily_spend:v1:{day_key}"
        try:
            async with asyncio.timeout(self._redis_timeout_sec):
                raw = await self._redis.get(redis_key)
            return round(float(raw), 6) if raw is not None else 0.0
        except (RedisError, TimeoutError, OSError, ValueError, TypeError) as exc:
            _logger.warning("daily_spend_read_fallback", error=str(exc))
            return round(self._mem_spend.get(day_key, 0.0), 6)

    async def check_allowed(self) -> float:
        """Raise HTTP 503 if today's spend has reached `limit_usd`; else return current spend."""
        if not self.enabled:
            return 0.0
        spent = await self.current_spend()
        if spent >= self._limit_usd:
            record_rate_limit_rejection("api_daily_spend")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Daily spend kill switch active; service paused until next UTC day.",
                headers={"Retry-After": "3600"},
            )
        return spent

    async def record_spend(self, amount_usd: float) -> float:
        """Atomically accumulate positive USD spend into today's counter."""
        if not self.enabled or amount_usd <= 0.0:
            return await self.current_spend()
        day_key = self._day_key()
        redis_key = f"daily_spend:v1:{day_key}"
        delta = float(amount_usd)
        try:
            async with asyncio.timeout(self._redis_timeout_sec):
                new_val = float(await self._redis.incrbyfloat(redis_key, delta))
                await self._redis.expire(redis_key, 90_000)
            return round(new_val, 6)
        except (RedisError, TimeoutError, OSError, ValueError, TypeError) as exc:
            _logger.warning("daily_spend_incr_fallback", error=str(exc))
            updated = self._mem_spend.get(day_key, 0.0) + delta
            self._mem_spend[day_key] = updated
            return round(updated, 6)

    def status_snapshot(self, spent_today_usd: float) -> dict[str, object]:
        """Serialize kill-switch configuration and state without exposing secrets."""
        spent = round(max(0.0, float(spent_today_usd)), 6)
        return {
            "enabled": self.enabled,
            "limit_usd": round(self._limit_usd, 4),
            "spent_today_usd": spent,
            "tripped": bool(self.enabled and spent >= self._limit_usd),
        }


class DailyRequestCap:
    """Global UTC-day request cap backed by Redis `INCR` with in-memory fallback."""

    def __init__(
        self,
        *,
        redis_client: aioredis.Redis,
        limit_per_day: int = 0,
        redis_timeout_sec: float = 0.5,
    ) -> None:
        self._redis = redis_client
        self._limit_per_day = max(0, limit_per_day)
        self._redis_timeout_sec = redis_timeout_sec
        self._mem_counts: dict[str, int] = {}

    async def consume(self) -> int:
        """Consume 1 request against today's cap; returns count (`0` when disabled)."""
        if self._limit_per_day <= 0:
            return 0
        day_key = dt.datetime.now(dt.UTC).date().isoformat()
        redis_key = f"daily_cap:v1:{day_key}"
        try:
            async with asyncio.timeout(self._redis_timeout_sec):
                count = int(await self._redis.incr(redis_key))
                if count == 1:
                    await self._redis.expire(redis_key, 90_000)
        except (RedisError, TimeoutError, OSError, ValueError, TypeError) as exc:
            _logger.warning("daily_cap_redis_fallback", error=str(exc))
            count = self._mem_counts.get(day_key, 0) + 1
            self._mem_counts[day_key] = count

        if count > self._limit_per_day:
            record_rate_limit_rejection("api_daily_cap")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Public demo daily request cap reached; retry tomorrow.",
                headers={"Retry-After": "3600"},
            )
        return count

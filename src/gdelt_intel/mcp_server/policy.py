"""Fail-closed MCP authorization policy, bounds enforcement, and Redis rate limiting."""

from __future__ import annotations

import datetime as dt
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from gdelt_intel.auth.tokens import VerifiedTokenClaims
from gdelt_intel.config import Settings

TOOL_REQUIRED_SCOPES: dict[str, str] = {
    "hybrid_search": "tools:hybrid_search",
    "query_event_metrics": "tools:query_event_metrics",
}
RESOURCE_READ_ALLOWED_SCOPES: frozenset[str] = frozenset(
    {"resources:read", "tools:hybrid_search", "tools:query_event_metrics"}
)


@dataclass(frozen=True, slots=True)
class PolicyViolation(Exception):
    """Structured denial raised when an MCP call fails policy, bounds, or rate checks."""

    reason: str
    message: str
    code: int = -32003
    http_status: int = 403


class TenantRateLimiter:
    """Distributed Redis per-tenant rate limiter with stricter in-memory fail-closed fallback."""

    def __init__(
        self,
        *,
        redis_client: aioredis.Redis | None,
        limit_per_min: int,
        window_sec: int = 60,
    ) -> None:
        self._redis = redis_client
        self._limit = max(1, limit_per_min)
        self._window_sec = max(1, window_sec)
        # Degrade to a stricter local per-instance quota when Redis fails (never unlimited).
        self._fallback_limit = max(1, self._limit // 4)
        self._local_buckets: dict[str, deque[float]] = {}

    @property
    def fallback_limit(self) -> int:
        return self._fallback_limit

    def _check_local_fallback(self, tenant_id: str) -> tuple[bool, bool]:
        now = time.monotonic()
        cutoff = now - float(self._window_sec)
        dq = self._local_buckets.setdefault(tenant_id, deque())
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= self._fallback_limit:
            return False, True
        dq.append(now)
        return True, True

    async def check_and_consume(self, tenant_id: str) -> tuple[bool, bool]:
        """Consume 1 request slot for `tenant_id`. Returns `(allowed, used_fallback)`."""
        if self._redis is None:
            return self._check_local_fallback(tenant_id)

        bucket_id = int(time.time() // self._window_sec)
        key = f"mcp:rl:{tenant_id}:{bucket_id}"
        try:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, self._window_sec + 5)
                res = await pipe.execute()
            count = int(res[0])
            return count <= self._limit, False
        except (RedisError, OSError):
            return self._check_local_fallback(tenant_id)


def enforce_tool_policy(
    *,
    tool_name: str,
    claims: VerifiedTokenClaims,
    settings: Settings,
) -> None:
    """Enforce allowlist and required OAuth 2.1 scope for `tools/call`."""
    if tool_name not in TOOL_REQUIRED_SCOPES:
        raise PolicyViolation(
            reason="unknown_tool",
            message=f"Unknown MCP tool: {tool_name}",
            code=-32601,
            http_status=200,
        )
    if tool_name not in settings.allowed_mcp_tools:
        raise PolicyViolation(
            reason="tool_not_allowlisted",
            message="Requested tool is disabled by server policy",
            code=-32003,
            http_status=403,
        )
    required_scope = TOOL_REQUIRED_SCOPES[tool_name]
    if required_scope not in claims.scopes:
        raise PolicyViolation(
            reason="insufficient_scope",
            message=f"Missing required scope: {required_scope}",
            code=-32003,
            http_status=403,
        )


def enforce_resource_policy(*, claims: VerifiedTokenClaims) -> None:
    """Enforce caller carries `resources:read` or a valid tool scope."""
    if not (claims.scopes & RESOURCE_READ_ALLOWED_SCOPES):
        raise PolicyViolation(
            reason="insufficient_scope",
            message="Missing required scope for resources/read",
            code=-32003,
            http_status=403,
        )


def enforce_argument_bounds(
    *,
    tool_name: str,
    parsed_args: Any,
    settings: Settings,
) -> None:
    """Enforce runtime config bounds (`mcp_max_top_k`, `mcp_max_window_days`) beyond schema."""
    date_from: dt.date | None = getattr(parsed_args, "date_from", None)
    date_to: dt.date | None = getattr(parsed_args, "date_to", None)
    if date_from is not None and date_to is not None:
        if date_to < date_from:
            raise PolicyViolation(
                reason="invalid_date_window",
                message="date_to must be on or after date_from",
                code=-32602,
                http_status=200,
            )
        span_days = (date_to - date_from).days
        if span_days > settings.mcp_max_window_days:
            raise PolicyViolation(
                reason="window_exceeds_max",
                message=(
                    f"Date window ({span_days} days) exceeds limit of "
                    f"{settings.mcp_max_window_days} days"
                ),
                code=-32602,
                http_status=200,
            )

    if tool_name == "hybrid_search":
        top_k = int(getattr(parsed_args, "top_k", 10))
        if top_k > settings.mcp_max_top_k:
            raise PolicyViolation(
                reason="top_k_exceeds_max",
                message=f"top_k ({top_k}) exceeds limit of {settings.mcp_max_top_k}",
                code=-32602,
                http_status=200,
            )

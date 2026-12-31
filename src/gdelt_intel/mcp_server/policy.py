"""Fail-closed MCP authorization policy, bounds enforcement, and Redis rate limiting."""

from __future__ import annotations

import asyncio
import datetime as dt
import time
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

import redis.asyncio as aioredis
from redis.exceptions import RedisError

from gdelt_intel.auth.tokens import VerifiedTokenClaims
from gdelt_intel.config import Settings


class DenyReason(StrEnum):
    """Canonical MCP denial reasons mapped cleanly to telemetry counters."""

    FORBIDDEN = "forbidden"
    SCOPE_DENIED = "scope_denied"
    TOOL_NOT_ALLOWED = "tool_not_allowed"
    TOOL_NOT_ALLOWLISTED = "tool_not_allowlisted"
    INSUFFICIENT_SCOPE = "insufficient_scope"
    UNAUTHORIZED = "unauthorized"
    UNKNOWN_TOOL = "unknown_tool"
    PROTOCOL_VERSION_MISMATCH = "protocol_version_mismatch"
    HEADER_BODY_MISMATCH = "header_body_mismatch"
    METHOD_NOT_FOUND = "method_not_found"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    RATE_LIMIT_FALLBACK_EXCEEDED = "rate_limit_fallback_exceeded"
    ARTIFACT_UNAVAILABLE = "artifact_unavailable"
    INVALID_JSONRPC = "invalid_jsonrpc"
    INVALID_PARAMS = "invalid_params"
    INVALID_DATE_WINDOW = "invalid_date_window"
    WINDOW_EXCEEDS_MAX = "window_exceeds_max"
    TOP_K_EXCEEDS_MAX = "top_k_exceeds_max"


DENY_REASON_TO_METRIC_CATEGORY: dict[DenyReason, Literal["rbac", "rate_limit", "none"]] = {
    DenyReason.FORBIDDEN: "rbac",
    DenyReason.SCOPE_DENIED: "rbac",
    DenyReason.TOOL_NOT_ALLOWED: "rbac",
    DenyReason.TOOL_NOT_ALLOWLISTED: "rbac",
    DenyReason.INSUFFICIENT_SCOPE: "rbac",
    DenyReason.UNAUTHORIZED: "rbac",
    DenyReason.RATE_LIMIT_EXCEEDED: "rate_limit",
    DenyReason.RATE_LIMIT_FALLBACK_EXCEEDED: "rate_limit",
    DenyReason.UNKNOWN_TOOL: "none",
    DenyReason.PROTOCOL_VERSION_MISMATCH: "none",
    DenyReason.HEADER_BODY_MISMATCH: "none",
    DenyReason.METHOD_NOT_FOUND: "none",
    DenyReason.ARTIFACT_UNAVAILABLE: "none",
    DenyReason.INVALID_JSONRPC: "none",
    DenyReason.INVALID_PARAMS: "none",
    DenyReason.INVALID_DATE_WINDOW: "none",
    DenyReason.WINDOW_EXCEEDS_MAX: "none",
    DenyReason.TOP_K_EXCEEDS_MAX: "none",
}


def metric_category_for_deny_reason(reason: str) -> Literal["rbac", "rate_limit", "none"]:
    """Map an MCP denial reason string to its metric counter category."""
    try:
        enum_reason = DenyReason(reason)
        return DENY_REASON_TO_METRIC_CATEGORY[enum_reason]
    except ValueError:
        if reason.startswith("rate_limit"):
            return "rate_limit"
        return "none"


TOOL_REQUIRED_SCOPES: dict[str, str] = {
    "hybrid_search": "tools:hybrid_search",
    "query_event_metrics": "tools:query_event_metrics",
    "list_limits": "tools:list_limits",
}
RESOURCE_READ_ALLOWED_SCOPES: frozenset[str] = frozenset(
    {"resources:read", *TOOL_REQUIRED_SCOPES.values()}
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
        redis_timeout_sec: float = 0.5,
    ) -> None:
        self._redis = redis_client
        self._redis_timeout_sec = redis_timeout_sec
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
        if self._redis is None or not hasattr(self._redis, "pipeline"):
            return self._check_local_fallback(tenant_id)

        bucket_id = int(time.time() // self._window_sec)
        key = f"mcp:rl:{tenant_id}:{bucket_id}"
        try:
            # A search may take five seconds. A Redis that hangs must not use them up.
            async with (
                asyncio.timeout(self._redis_timeout_sec),
                self._redis.pipeline(transaction=True) as pipe,
            ):
                pipe.incr(key)
                pipe.expire(key, self._window_sec + 5)
                res = await pipe.execute()
            count = int(res[0])
            return count <= self._limit, False
        except (RedisError, OSError, TimeoutError):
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
            reason=DenyReason.UNKNOWN_TOOL,
            message=f"Unknown MCP tool: {tool_name}",
            code=-32601,
            http_status=200,
        )
    if tool_name not in settings.allowed_mcp_tools:
        raise PolicyViolation(
            reason=DenyReason.TOOL_NOT_ALLOWLISTED,
            message="Requested tool is disabled by server policy",
            code=-32003,
            http_status=403,
        )
    required_scope = TOOL_REQUIRED_SCOPES[tool_name]
    if required_scope not in claims.scopes:
        raise PolicyViolation(
            reason=DenyReason.INSUFFICIENT_SCOPE,
            message=f"Missing required scope: {required_scope}",
            code=-32003,
            http_status=403,
        )


def enforce_resource_policy(*, claims: VerifiedTokenClaims) -> None:
    """Enforce caller carries `resources:read` or a valid tool scope."""
    if not (claims.scopes & RESOURCE_READ_ALLOWED_SCOPES):
        raise PolicyViolation(
            reason=DenyReason.INSUFFICIENT_SCOPE,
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
                reason=DenyReason.INVALID_DATE_WINDOW,
                message="date_to must be on or after date_from",
                code=-32602,
                http_status=200,
            )
        span_days = (date_to - date_from).days
        if span_days > settings.mcp_max_window_days:
            raise PolicyViolation(
                reason=DenyReason.WINDOW_EXCEEDS_MAX,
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
                reason=DenyReason.TOP_K_EXCEEDS_MAX,
                message=f"top_k ({top_k}) exceeds limit of {settings.mcp_max_top_k}",
                code=-32602,
                http_status=200,
            )

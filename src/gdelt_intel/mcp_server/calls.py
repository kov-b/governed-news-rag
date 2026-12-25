"""One request to the tool server: who asks for what, the reply, and its line in the audit log."""

from __future__ import annotations

import contextlib
import json
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from fastapi import Response
from fastapi.responses import JSONResponse

from gdelt_intel.mcp_server.audit import (
    hash_canonical_args,
    write_audit_entry,
    write_auth_failure,
)
from gdelt_intel.mcp_server.policy import PolicyViolation, metric_category_for_deny_reason
from gdelt_intel.mcp_server.protocol import for_older, jsonrpc_error, jsonrpc_result
from gdelt_intel.observability.metrics import (
    record_mcp_server_duration,
    record_offload,
    record_rate_limit_rejection,
    record_rbac_denial,
)


@dataclass
class Call:
    """What is known about a request so far. In the end it is written to the audit log."""

    user_hash: str
    trace_id: str
    method: str = ""
    request_id: str | int | None = None
    tenant_id: str = "anonymous"
    role: str = "none"
    tool: str | None = None
    #: speaks the version before this one (`protocol.OLDER_VERSION`)
    older: bool = False
    args_hash: str = field(default_factory=lambda: hash_canonical_args({}))
    began: float = field(default_factory=time.perf_counter)

    @property
    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.began) * 1000.0


@dataclass(frozen=True)
class Reply:
    """What goes back, and what the audit log says about it."""

    payload: dict[str, Any]
    decision: str = "allow"
    reason: str = "ok"
    action: str = "mcp_rpc"
    status: int = 200
    headers: dict[str, str] | None = None
    offloaded: bool = False


def allow(
    call: Call,
    result: dict[str, Any],
    action: str,
    *,
    ttl_ms: int | None = None,
    same_for_everyone: bool = False,
    headers: dict[str, str] | None = None,
    offloaded: bool = False,
) -> Reply:
    payload = jsonrpc_result(
        call.request_id, result, ttl_ms=ttl_ms, same_for_everyone=same_for_everyone
    )
    return Reply(payload, action=action, headers=headers, offloaded=offloaded)


def deny(
    call: Call,
    reason: str,
    *,
    code: int,
    message: str,
    status: int = 200,
    action: str = "mcp_rpc",
    data: dict[str, Any] | None = None,
) -> Reply:
    payload = jsonrpc_error(call.request_id, code=code, message=message, data=data)
    return Reply(payload, "deny", reason, action, status)


def deny_by_policy(call: Call, broken: PolicyViolation, action: str) -> Reply:
    return deny(
        call,
        broken.reason,
        code=broken.code,
        message=broken.message,
        status=broken.http_status,
        action=action,
    )


async def send(writer_pool: Any, call: Call, reply: Reply) -> Response:
    """The one way out for everybody who has signed in: counted, written to the audit log, sent."""
    payload = for_older(reply.payload) if call.older else reply.payload
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    record_mcp_server_duration(
        method=call.method,
        tool_name=call.tool or "",
        decision=reply.decision,
        duration_sec=call.elapsed_ms / 1000.0,
    )
    if reply.offloaded and call.tool:
        record_offload(call.tool)
    if reply.decision == "deny":
        category = metric_category_for_deny_reason(reply.reason)
        if category == "rbac":
            record_rbac_denial("mcp")
        elif category == "rate_limit":
            record_rate_limit_rejection("mcp_tenant")
    if writer_pool is not None:
        async with writer_pool.connection() as conn:
            await write_audit_entry(
                conn,
                trace_id=call.trace_id,
                tenant_id=call.tenant_id,
                role=call.role,
                user_hash=call.user_hash,
                action=reply.action,
                method=call.method,
                tool=call.tool,
                args_sha256=call.args_hash,
                decision=reply.decision,
                reason=reply.reason,
                latency_ms=call.elapsed_ms,
                result_bytes=len(text.encode("utf-8")),
                offloaded=reply.offloaded,
            )
    if call.method.startswith("notifications/"):  # nobody waits for a reply to these
        return Response(status_code=202)
    return JSONResponse(status_code=reply.status, content=payload, headers=reply.headers)


class AuthFailures:
    """Notes down who failed to sign in, a few times a minute for each source at most: a stranger
    must not be able to fill the database, nor the memory with sources that never come back."""

    #: As many sources are remembered at once. More than that in a minute is an attack, and then
    #: what is noted down is a sample.
    MOST_SOURCES = 10_000

    def __init__(self, *, max_writes_per_min: int = 10, window_sec: float = 60.0) -> None:
        self._max_writes = max(1, int(max_writes_per_min))
        self._window_sec = float(window_sec)
        self._events: dict[str, deque[float]] = {}

    def allow(self, source_hash: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window_sec
        q = self._events.get(source_hash)
        if q is None:
            if len(self._events) >= self.MOST_SOURCES:
                self._events = {k: v for k, v in self._events.items() if v and v[-1] > cutoff}
                if len(self._events) >= self.MOST_SOURCES:
                    return False
            q = deque()
            self._events[source_hash] = q
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= self._max_writes:
            return False
        q.append(now)
        return True

    async def send(self, writer_pool: Any, call: Call, reply: Reply, source_hash: str) -> Response:
        """The way out for those who haven't signed in."""
        record_mcp_server_duration(
            method=call.method,
            tool_name="",
            decision="deny",
            duration_sec=call.elapsed_ms / 1000.0,
        )
        if reply.reason == "unauthorized":
            record_rbac_denial("mcp")
        if self.allow(source_hash) and writer_pool is not None:
            with contextlib.suppress(Exception):  # noting it down must not become the reply
                async with writer_pool.connection() as conn:
                    await write_auth_failure(
                        conn, source_hash=source_hash, reason=reply.reason, count=1
                    )
        return JSONResponse(status_code=reply.status, content=reply.payload)

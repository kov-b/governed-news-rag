"""Running a tool: allowed for this person, sound arguments, a time limit, and a size limit."""

from __future__ import annotations

import asyncio
from typing import Any

from opentelemetry import trace
from pydantic import ValidationError

from gdelt_intel.auth.tokens import VerifiedTokenClaims
from gdelt_intel.logging import get_logger
from gdelt_intel.mcp_server.artifact_store import maybe_offload_payload
from gdelt_intel.mcp_server.calls import Call, Reply, allow, deny, deny_by_policy
from gdelt_intel.mcp_server.policy import (
    PolicyViolation,
    enforce_argument_bounds,
    enforce_tool_policy,
)
from gdelt_intel.mcp_server.protocol import (
    HEADER_MISMATCH,
    JSONRPC_INTERNAL_ERROR,
    JSONRPC_TIMEOUT,
    fit_to_size,
    jsonrpc_result,
    tool_result,
    wrong_arguments,
)
from gdelt_intel.mcp_server.server import ToolServer
from gdelt_intel.mcp_server.tools import (
    HybridSearchInput,
    QueryEventMetricsInput,
    execute_hybrid_search,
    execute_query_event_metrics,
)

_ACTION = "tools_call"
_KILL_SWITCH = -32053
_logger = get_logger("gdelt_intel.mcp_server")
Arguments = HybridSearchInput | QueryEventMetricsInput


async def run_tool(
    server: ToolServer,
    call: Call,
    params: dict[str, Any],
    claims: VerifiedTokenClaims,
    name_in_header: str | None,
) -> Reply:
    name = params.get("name")
    if not isinstance(name, str) or (not call.older and name_in_header != name):
        return deny(
            call,
            "header_body_mismatch",
            code=HEADER_MISMATCH,
            message="Mcp-Name header does not match params.name",
            status=400,
            action=_ACTION,
        )
    call.tool = name
    span = trace.get_current_span()
    span.update_name(f"tools/call {name}")
    span.set_attribute("gen_ai.tool.name", name)

    checked = _check(server, call, name, params.get("arguments", {}), claims)
    if isinstance(checked, Reply):
        return checked
    try:
        async with asyncio.timeout(server.settings.mcp_tool_timeout_sec):
            found = await _execute(server, name, checked, claims)
    except TimeoutError:
        return deny(
            call,
            "timeout",
            code=JSONRPC_TIMEOUT,
            message="MCP tool execution timed out",
            status=504,
            action=_ACTION,
        )
    except Exception as exc:
        _logger.exception(
            "mcp_tool_execution_failed", trace_id=call.trace_id, tool=name, error=str(exc)
        )
        return deny(
            call,
            "execution_error",
            code=JSONRPC_INTERNAL_ERROR,
            message=f"Internal server error (trace_id={call.trace_id})",
            status=500,
            action=_ACTION,
        )
    return await _fitting(server, call, found, claims)


def _check(
    server: ToolServer, call: Call, name: str, arguments: Any, claims: VerifiedTokenClaims
) -> Arguments | Reply:
    """The arguments as a typed object, or the reply that says why not."""

    def invalid(reason: str, message: str) -> Reply:
        payload = jsonrpc_result(call.request_id, wrong_arguments(message))
        return Reply(payload, "deny", reason, _ACTION)

    try:
        enforce_tool_policy(tool_name=name, claims=claims, settings=server.settings)
        if not isinstance(arguments, dict):
            return invalid("invalid_params", "arguments must be an object")
        form = HybridSearchInput if name == "hybrid_search" else QueryEventMetricsInput
        parsed: Arguments = form.model_validate(arguments)
        enforce_argument_bounds(tool_name=name, parsed_args=parsed, settings=server.settings)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        return invalid("schema_validation_failed", f"{where}: {first['msg']}")
    except PolicyViolation as broken:
        return deny_by_policy(call, broken, _ACTION)

    if server.settings.kill_switch_disable_cache_and_tools:
        return deny(
            call,
            "kill_switch_active",
            code=_KILL_SWITCH,
            message="Service in incident containment mode (kill switch active)",
            status=503,
            action=_ACTION,
        )
    return parsed


async def _execute(
    server: ToolServer, name: str, arguments: Arguments, claims: VerifiedTokenClaims
) -> dict[str, Any]:
    async with server.pools.reader.connection() as conn:
        if server.run_instead is not None:
            return await server.run_instead(conn, name, arguments, claims)
        if isinstance(arguments, HybridSearchInput):
            return await execute_hybrid_search(
                conn,
                params=arguments,
                auth_ctx=claims.auth_ctx,
                embedder=server.embedder,
                embed_column=server.embed_column,
                exact_lookup=server.settings.exact_lookup_enabled,
            )
        return await execute_query_event_metrics(conn, params=arguments, auth_ctx=claims.auth_ctx)


async def _fitting(
    server: ToolServer, call: Call, found: dict[str, Any], claims: VerifiedTokenClaims
) -> Reply:
    """A result that is too large is stored, and a short version with a link goes out."""
    limit = server.settings.harness_max_tool_bytes
    async with server.pools.writer.connection() as conn:
        stored, _, offloaded = await maybe_offload_payload(
            conn,
            payload=found,
            auth_ctx=claims.auth_ctx,
            user_hash=call.user_hash,
            max_bytes=limit,
        )
    result = (
        tool_result(fit_to_size(found, limit), offload=stored) if offloaded else tool_result(found)
    )
    return allow(call, result, _ACTION, offloaded=offloaded)

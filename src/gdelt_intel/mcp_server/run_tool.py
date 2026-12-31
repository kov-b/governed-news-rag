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
    OWN_DOCUMENT_KEY,
    fit_to_size,
    jsonrpc_result,
    tool_result,
    wrong_arguments,
)
from gdelt_intel.mcp_server.server import ToolServer
from gdelt_intel.mcp_server.tools import (
    QUERY_PREFIX,
    HybridSearchInput,
    ListLimitsInput,
    QueryEventMetricsInput,
    execute_hybrid_search,
    execute_list_limits,
    execute_query_event_metrics,
)
from gdelt_intel.own_document import OwnDocument, OwnPiece
from gdelt_intel.retrieval.own import search_own_document

_ACTION = "tools_call"
_KILL_SWITCH = -32053
_logger = get_logger("gdelt_intel.mcp_server")
Arguments = HybridSearchInput | QueryEventMetricsInput | ListLimitsInput
_FORMS: dict[
    str, type[HybridSearchInput] | type[QueryEventMetricsInput] | type[ListLimitsInput]
] = {
    "hybrid_search": HybridSearchInput,
    "query_event_metrics": QueryEventMetricsInput,
    "list_limits": ListLimitsInput,
}


async def run_tool(
    server: ToolServer,
    call: Call,
    params: dict[str, Any],
    claims: VerifiedTokenClaims,
    name_in_header: str | None,
    own_document: Any = None,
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
    # only this tool looks into documents; to any other it means nothing
    brought = _own_document(server, call, own_document) if name == "hybrid_search" else None
    if isinstance(brought, Reply):
        return brought
    pieces: list[OwnPiece] = []
    try:
        async with asyncio.timeout(server.settings.mcp_tool_timeout_sec):
            found = await _execute(server, name, checked, claims)
            if brought is not None and isinstance(checked, HybridSearchInput):
                pieces = await _look_into(server, brought, checked.query, claims)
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
    return await _fitting(server, call, found, claims, pieces)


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
        parsed: Arguments = _FORMS[name].model_validate(arguments)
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


def _own_document(server: ToolServer, call: Call, sent: Any) -> OwnDocument | Reply | None:
    """A visitor's document as a typed object, or the reply that says why not.

    Whoever calls may send one, also a stranger. It gives them nothing: what comes back are
    references to that same document, and only if the person in the token may read it. The reply
    names the fields that don't fit and never what stands in them.
    """

    def refused(reason: str, message: str) -> Reply:
        payload = jsonrpc_result(call.request_id, wrong_arguments(message))
        return Reply(payload, "deny", reason, _ACTION)

    if sent is None:
        return None
    if not server.settings.own_document_enabled:
        # Not passed over in silence: the reader would be told that nothing was found.
        return refused("own_document_off", "this server takes no documents of your own")
    try:
        return OwnDocument.model_validate(sent)
    except ValidationError as exc:
        ours = [str(error["loc"][0]) for error in exc.errors(include_input=False) if error["loc"]]
        fields = [name for name in OwnDocument.model_fields if name in ours]
        return refused(
            "own_document_invalid",
            f"your own document: {', '.join(fields) or 'unknown field'}",
        )


async def _look_into(
    server: ToolServer, document: OwnDocument, query: str, claims: VerifiedTokenClaims
) -> list[OwnPiece]:
    async with server.pools.reader.connection() as conn:
        return await search_own_document(
            conn,
            document=document,
            query=query,
            auth_ctx=claims.auth_ctx,
            embedder=server.embedder,
            query_prefix=QUERY_PREFIX,
        )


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
        if isinstance(arguments, ListLimitsInput):
            return await execute_list_limits(conn, params=arguments, auth_ctx=claims.auth_ctx)
        return await execute_query_event_metrics(conn, params=arguments, auth_ctx=claims.auth_ctx)


async def _fitting(
    server: ToolServer,
    call: Call,
    found: dict[str, Any],
    claims: VerifiedTokenClaims,
    pieces: list[OwnPiece],
) -> Reply:
    """A result that is too large is stored, and a short version with a link goes out.

    What was found in a visitor's own document stands beside the result, so it is never stored.
    """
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
    if pieces:
        beside = [piece.model_dump(mode="json") for piece in pieces]
        result["_meta"] = {**result.get("_meta", {}), OWN_DOCUMENT_KEY: beside}
    return allow(call, result, _ACTION, offloaded=offloaded)

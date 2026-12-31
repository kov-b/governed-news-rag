"""What a client may ask for besides running a tool: what is here, skills, stored results."""

from __future__ import annotations

import json
from typing import Any

from gdelt_intel.auth.tokens import VerifiedTokenClaims
from gdelt_intel.mcp_server.artifact_store import read_artifact
from gdelt_intel.mcp_server.calls import Call, Reply, allow, deny, deny_by_policy
from gdelt_intel.mcp_server.policy import PolicyViolation, enforce_resource_policy
from gdelt_intel.mcp_server.protocol import (
    ARTIFACT_UNAVAILABLE_MESSAGE,
    JSONRPC_NOT_FOUND,
    OFFLOAD_KEY,
    OLDER_VERSION,
    SERVER_INFO,
    JsonRpcRequest,
    parse_artifact_uri,
)
from gdelt_intel.mcp_server.server import ToolServer
from gdelt_intel.mcp_server.skills import EXTENSION_ID as SKILLS_EXTENSION_ID
from gdelt_intel.mcp_server.tools import MCP_PROTOCOL_VERSION

#: Shown to a connecting model, so it knows what is here before it reads any tool description.
_INSTRUCTIONS = (
    "Read-only access to world news events and to the company documents this user may read. "
    "Search with hybrid_search, count events with query_event_metrics, get the main limit of "
    "every record with list_limits, cite source_id, and say so when the evidence is missing. The "
    "skill gdelt-event-research explains how to use them well."
)
_FIVE_MINUTES = 300_000


async def answer(
    server: ToolServer, call: Call, rpc: JsonRpcRequest, claims: VerifiedTokenClaims
) -> Reply:
    match rpc.method:
        case "initialize":
            return _shake_hands(server, call)
        case "ping" | "notifications/initialized":
            return allow(call, {}, "mcp_rpc")
        case "server/discover":
            return _discover(server, call)
        case "tools/list":
            shared = {"Cache-Control": "public, max-age=300"}
            return allow(
                call,
                server.manifest,
                "tools_list",
                ttl_ms=_FIVE_MINUTES,
                same_for_everyone=True,
                headers=shared,
            )
        case "resources/list" | "resources/templates/list":
            return _list_resources(server, call, templates=rpc.method != "resources/list")
        case "skills/list":
            return allow(call, {"skills": list(server.skills.skills)}, "skills_list")
        case "skills/get":
            skill = server.skills.get(str(rpc.params.get("uri", "")))
            if skill is None:
                return _no_skill(call, "Skill not found", "skills_get")
            return allow(call, {"skill": skill}, "skills_get")
        case _:  # resources/read
            uri = rpc.params.get("uri")
            if str(uri).startswith("skill://"):
                return _read_skill(server, call, str(uri))
            return await _read_stored_result(server, call, uri, claims)


def _capabilities() -> dict[str, Any]:
    return {
        "tools": {"listChanged": False},
        "resources": {"subscribe": False, "listChanged": False},
    }


def _shake_hands(server: ToolServer, call: Call) -> Reply:
    """How the older version begins. No session comes out of it, so any server may take the next
    request."""
    hello = {
        "protocolVersion": OLDER_VERSION,
        "capabilities": _capabilities(),
        "serverInfo": SERVER_INFO,
        "instructions": _INSTRUCTIONS,
    }
    return allow(call, hello, "initialize")


def _discover(server: ToolServer, call: Call) -> Reply:
    capabilities = _capabilities()
    if server.skills.skills:
        capabilities["extensions"] = {SKILLS_EXTENSION_ID: {}}
    found = {
        "supportedVersions": [MCP_PROTOCOL_VERSION],  # those without a handshake
        "capabilities": capabilities,
        "instructions": _INSTRUCTIONS,
    }
    return allow(call, found, "server_discover", ttl_ms=_FIVE_MINUTES, same_for_everyone=True)


def _list_resources(server: ToolServer, call: Call, *, templates: bool) -> Reply:
    """Skill files are the same for everyone. Stored results are never listed: whoever may read one
    got its link with the call that made it."""
    stored_result = {
        "uriTemplate": "artifact://{id}",
        "name": "full-result",
        "description": "A tool result that was too large to send whole.",
        "mimeType": "application/json",
    }
    listed: dict[str, Any] = (
        {"resourceTemplates": [stored_result]}
        if templates
        else {"resources": server.skills.resources()}
    )
    return allow(call, listed, "resources_list", ttl_ms=_FIVE_MINUTES, same_for_everyone=True)


def _no_skill(call: Call, message: str, action: str) -> Reply:
    return deny(call, "skill_not_found", code=JSONRPC_NOT_FOUND, message=message, action=action)


def _read_skill(server: ToolServer, call: Call, uri: str) -> Reply:
    """Guidance that is the same for every company, like the list of tools. So it needs a verified
    token, but no right to read resources."""
    found = server.skills.read(uri)
    if found is None:
        return _no_skill(call, "Skill resource not found", "skill_read")
    return allow(call, found, "skill_read", ttl_ms=_FIVE_MINUTES, same_for_everyone=True)


async def _read_stored_result(
    server: ToolServer, call: Call, uri: Any, claims: VerifiedTokenClaims
) -> Reply:
    """A link that doesn't exist and one that belongs to somebody else get the same reply (S8)."""
    action = "resources_read"
    try:
        enforce_resource_policy(claims=claims)
    except PolicyViolation as broken:
        return deny_by_policy(call, broken, action)

    artifact = None
    if (artifact_id := parse_artifact_uri(uri)) is not None:
        async with server.pools.reader.connection() as conn:
            artifact = await read_artifact(conn, artifact_id=artifact_id, auth_ctx=claims.auth_ctx)
    if artifact is None:
        return deny(
            call,
            "artifact_unavailable",
            code=JSONRPC_NOT_FOUND,
            message=ARTIFACT_UNAVAILABLE_MESSAGE,
            action=action,
        )
    content = {
        "uri": artifact["uri"],
        "mimeType": "application/json",
        "text": json.dumps(artifact["payload"], ensure_ascii=False),
    }
    about = {k: v for k, v in artifact.items() if k != "payload"}
    result = {"contents": [content], "_meta": {OFFLOAD_KEY: about}}
    return allow(call, result, action, ttl_ms=60_000)

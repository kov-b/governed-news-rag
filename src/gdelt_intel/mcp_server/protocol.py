"""What goes over the wire: MCP 2026-07-28 requests, results and errors.

Result shapes follow the published schema (modelcontextprotocol/modelcontextprotocol,
schema/2026-07-28), and `tests/integration/test_mcp_interop.py` holds them to it with the official
client. An earlier version was only ever tried with this project's own client, and no other client
could use it.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603
JSONRPC_UNAUTHORIZED = -32001
JSONRPC_FORBIDDEN = -32003
JSONRPC_NOT_FOUND = -32004
JSONRPC_RATE_LIMITED = -32005
JSONRPC_TIMEOUT = -32008
#: Codes the specification defines.
HEADER_MISMATCH = -32020
UNSUPPORTED_PROTOCOL_VERSION = -32022

SERVER_INFO = {"name": "governed-news", "title": "Governed News", "version": "2.0.0"}
SERVER_INFO_KEY = "io.modelcontextprotocol/serverInfo"
#: Where our own client finds the handle of a result that was too large to send whole.
OFFLOAD_KEY = "governed-news/offload"
#: In `_meta` of a request: a document that a visitor brought along. In `_meta` of the result:
#: references to its pieces. Beside the arguments and the result, not in them, because neither
#: the model nor the table of stored results may have anything to do with it (S18).
OWN_DOCUMENT_KEY = "governed-news/own-document"

#: The version before this one, which most installed programs still speak. It begins with a
#: handshake and has no headers that name the method. Rights, limits and log are the same.
OLDER_VERSION = "2025-11-25"
_ONLY_IN_THE_NEW = ("resultType", "ttlMs", "cacheScope")

ARTIFACT_UNAVAILABLE_MESSAGE = "Requested artifact was not found or access is denied"

_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}$")
_ARTIFACT_URI_RE = re.compile(
    r"^artifact://([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$"
)

SUPPORTED_METHODS: frozenset[str] = frozenset(
    {
        "server/discover",
        "tools/list",
        "tools/call",
        "resources/list",
        "resources/templates/list",
        "resources/read",
        "skills/list",
        "skills/get",
    }
)
OLDER_METHODS = SUPPORTED_METHODS - {"server/discover"} | {
    "initialize",
    "notifications/initialized",
    "ping",
}
"""`skills/list` and `skills/get` come from the Skills extension (SEP-2640, Beta), advertised in
`server/discover` under `capabilities.extensions` only when the server has skills to offer."""


class JsonRpcRequest(BaseModel):
    """Strict JSON-RPC 2.0 request envelope for MCP 2026-07-28."""

    model_config = ConfigDict(extra="forbid")

    jsonrpc: str = Field(pattern=r"^2\.0$")
    id: str | int | None = None
    method: str = Field(min_length=1, max_length=128)
    params: dict[str, Any] = Field(default_factory=dict)


def extract_trace_id(params: dict[str, Any]) -> str:
    """Extract W3C trace_id from `params._meta.traceparent` or generate a fresh UUID hex."""
    meta = params.get("_meta")
    if isinstance(meta, dict):
        tp = meta.get("traceparent")
        if isinstance(tp, str):
            match = _TRACEPARENT_RE.match(tp.strip().lower())
            if match:
                return match.group(1)
    return uuid.uuid4().hex


def take_own_document(params: dict[str, Any]) -> Any:
    """Take the visitor's document out of the request, so that nothing later can write it down:
    not the log, not a trace, and not the fingerprint of the arguments in the audit log."""
    meta = params.get("_meta")
    return meta.pop(OWN_DOCUMENT_KEY, None) if isinstance(meta, dict) else None


def parse_artifact_uri(uri: Any) -> uuid.UUID | None:
    """Parse strict `artifact://<uuid>` URI; returns None cleanly on malformed URIs."""
    if not isinstance(uri, str):
        return None
    match = _ARTIFACT_URI_RE.match(uri.strip())
    if not match:
        return None
    return uuid.UUID(match.group(1))


def jsonrpc_result(
    req_id: str | int | None,
    result: dict[str, Any],
    *,
    ttl_ms: int | None = None,
    same_for_everyone: bool = False,
) -> dict[str, Any]:
    """Wrap a finished result. `ttl_ms` is for results a client may keep for a while."""
    body = {
        "resultType": "complete",
        **result,
        "_meta": {SERVER_INFO_KEY: SERVER_INFO, **result.get("_meta", {})},
    }
    if ttl_ms is not None:
        body |= {"ttlMs": ttl_ms, "cacheScope": "public" if same_for_everyone else "private"}
    return {"jsonrpc": "2.0", "id": req_id, "result": body}


def tool_result(
    payload: dict[str, Any], *, offload: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Build a `tools/call` result: typed data, the same as text, and a link if it was shortened."""
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    result: dict[str, Any] = {
        "content": [{"type": "text", "text": text}],
        "structuredContent": payload,
        "isError": False,
    }
    if offload is not None:
        result["content"].append(
            {
                "type": "resource_link",
                "uri": offload["handle"],
                "name": "full-result",
                "description": "Everything this call found. Only you can read it, for one hour.",
                "mimeType": "application/json",
            }
        )
        result["_meta"] = {OFFLOAD_KEY: offload}
    return result


def wrong_arguments(message: str) -> dict[str, Any]:
    """The specification wants these as the result of the tool, so that the model reads them and
    tries again. An error of the protocol would only reach the program around it."""
    text = f"The arguments don't fit: {sanitize_error_message(message)}"
    return {"content": [{"type": "text", "text": text}], "isError": True}


def for_older(payload: dict[str, Any]) -> dict[str, Any]:
    """The same reply without what the older version doesn't know."""
    if "result" not in payload:
        return payload
    known = {k: v for k, v in payload["result"].items() if k not in _ONLY_IN_THE_NEW}
    return {**payload, "result": known}


def fit_to_size(payload: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    """Drop entries from the end until the result fits, and say so in the field made for it."""
    key, more = ("items", "more_items") if "items" in payload else ("buckets", "more_buckets")
    kept = list(payload.get(key, []))
    fitted = {**payload, key: kept, more: True}
    while kept and len(json.dumps(fitted, ensure_ascii=False).encode("utf-8")) > max_bytes:
        kept.pop()
    if "returned_count" in fitted:
        fitted["returned_count"] = len(kept)
    return fitted


def jsonrpc_error(
    req_id: str | int | None,
    *,
    code: int,
    message: str,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Format JSON-RPC 2.0 error payload without leaking internal SQL/traces/tenants."""
    err: dict[str, Any] = {"code": code, "message": sanitize_error_message(message)}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def sanitize_error_message(message: str) -> str:
    """Strip SQL snippets or file paths from user-facing error strings."""
    low = message.lower()
    sql_or_trace = ("select ", "insert ", "traceback", "psycopg", "sqlalchemy", "line ")
    if any(tok in low for tok in sql_or_trace):
        return "Internal server error"
    return message[:240]

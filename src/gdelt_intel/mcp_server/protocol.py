"""MCP 2026-07-28 stateless JSON-RPC 2.0 protocol parser and response sanitizers."""

from __future__ import annotations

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

ARTIFACT_UNAVAILABLE_MESSAGE = "Requested artifact was not found or access is denied"

_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}$")
_ARTIFACT_URI_RE = re.compile(
    r"^artifact://([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$"
)

SUPPORTED_METHODS: frozenset[str] = frozenset(
    {"server/discover", "tools/list", "tools/call", "resources/read", "skills/list", "skills/get"}
)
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


def parse_artifact_uri(uri: Any) -> uuid.UUID | None:
    """Parse strict `artifact://<uuid>` URI; returns None cleanly on malformed URIs."""
    if not isinstance(uri, str):
        return None
    match = _ARTIFACT_URI_RE.match(uri.strip())
    if not match:
        return None
    return uuid.UUID(match.group(1))


def jsonrpc_result(req_id: str | int | None, result: dict[str, Any]) -> dict[str, Any]:
    """Format JSON-RPC 2.0 success response."""
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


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

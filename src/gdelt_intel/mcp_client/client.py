"""Hand-written async httpx client for MCP 2026-07-28."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from opentelemetry import trace

from gdelt_intel.mcp_server.protocol import (
    JSONRPC_FORBIDDEN,
    JSONRPC_INVALID_PARAMS,
    JSONRPC_METHOD_NOT_FOUND,
    JSONRPC_NOT_FOUND,
    JSONRPC_RATE_LIMITED,
    JSONRPC_TIMEOUT,
    JSONRPC_UNAUTHORIZED,
    OFFLOAD_KEY,
    OWN_DOCUMENT_KEY,
)
from gdelt_intel.mcp_server.tools import MCP_PROTOCOL_VERSION
from gdelt_intel.observability.metrics import record_mcp_client_duration
from gdelt_intel.observability.telemetry import get_tracer, inject_w3c_traceparent
from gdelt_intel.own_document import OwnDocument


class MCPError(Exception):
    """Base typed exception mapped from JSON-RPC 2.0 / HTTP errors."""

    def __init__(self, message: str, *, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class MCPAuthError(MCPError):
    """Raised on 401 / -32001 authentication or bearer claim failure."""


class MCPPolicyError(MCPError):
    """Raised on 403 / -32003 scope or allowlist denial."""


class MCPValidationError(MCPError):
    """Raised on -32600 / -32602 header, schema, or bounds validation error."""


class MCPMethodNotFoundError(MCPError):
    """Raised on -32601 unknown method or unknown tool."""


class MCPNotFoundError(MCPError):
    """Raised on -32004 missing, expired, or unauthorized artifact resource."""


class MCPRateLimitError(MCPError):
    """Raised on 429 / -32005 rate-limit denial."""


class MCPTimeoutError(MCPError):
    """Raised on 504 / -32008 tool execution timeout."""


class ManifestMismatchError(MCPError):
    """Raised when server tool manifest hash differs from pinned config/tools.lock.json."""


class MCPClient:
    """Stateless hand-written `httpx` client enforcing MCP 2026-07-28 headers & lockfile pins."""

    def __init__(
        self,
        *,
        bearer_token: str,
        base_url: str = "http://localhost:8001",
        tools_lock_path: Path = Path("config/tools.lock.json"),
        clients: Sequence[httpx.AsyncClient] | None = None,
        client: httpx.AsyncClient | None = None,
        client_name: str = "gdelt-intel-mcp-client",
        client_version: str = "0.3.0",
        timeout_sec: float = 10.0,
        max_retries: int = 1,
        manifest_ttl_sec: float = 300.0,
        use_google_id_token: bool = False,
        id_token_fetcher: Callable[[str], Awaitable[str]] | None = None,
    ) -> None:
        self._token = bearer_token
        self._base_url = base_url.rstrip("/")
        self._lock_path = tools_lock_path
        self._client_name = client_name
        self._client_version = client_version
        self._timeout_sec = timeout_sec
        self._max_retries = max(0, max_retries)
        self._manifest_ttl_sec = max(0.0, float(manifest_ttl_sec))
        self._use_google_id_token = use_google_id_token
        self._id_token_fetcher = id_token_fetcher
        self._cached_id_token: str | None = None
        self._id_token_expires_at: float = 0.0
        self._cached_manifest: dict[str, Any] | None = None
        self._manifest_expires_at: float = 0.0
        self._round_robin_idx = 0

        if clients is None and client is not None:
            clients = [client]
        if clients is not None:
            if not clients:
                raise ValueError("clients sequence must not be empty")
            self._clients = list(clients)
            self._owns_clients = False
        else:
            self._clients = [httpx.AsyncClient(base_url=self._base_url, timeout=timeout_sec)]
            self._owns_clients = True

    async def __aenter__(self) -> MCPClient:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_clients:
            for c in self._clients:
                await c.aclose()

    def _next_client(self) -> httpx.AsyncClient:
        client = self._clients[self._round_robin_idx % len(self._clients)]
        self._round_robin_idx += 1
        return client

    def _build_meta(self, traceparent: str | None = None) -> dict[str, Any]:
        meta: dict[str, Any] = {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "clientInfo": {"name": self._client_name, "version": self._client_version},
        }
        if traceparent is not None:
            meta["traceparent"] = traceparent
        else:
            inject_w3c_traceparent(meta)
            if "traceparent" not in meta:
                meta["traceparent"] = f"00-{uuid.uuid4().hex}-{uuid.uuid4().hex[:16]}-01"
        return meta

    def _map_error(self, *, code: int | None, message: str, status_code: int) -> MCPError:
        if status_code == 401 or code == JSONRPC_UNAUTHORIZED:
            return MCPAuthError(message, code=code)
        if status_code == 403 or code == JSONRPC_FORBIDDEN:
            return MCPPolicyError(message, code=code)
        if status_code == 429 or code == JSONRPC_RATE_LIMITED:
            return MCPRateLimitError(message, code=code)
        if status_code == 504 or code == JSONRPC_TIMEOUT:
            return MCPTimeoutError(message, code=code)
        if code == JSONRPC_NOT_FOUND:
            return MCPNotFoundError(message, code=code)
        if code == JSONRPC_METHOD_NOT_FOUND:
            return MCPMethodNotFoundError(message, code=code)
        if code in (-32600, JSONRPC_INVALID_PARAMS, -32700) or status_code == 400:
            return MCPValidationError(message, code=code)
        return MCPError(message, code=code)

    async def _fetch_metadata_id_token(self, audience: str) -> str:
        url = (
            "http://metadata.google.internal/computeMetadata/v1/"
            f"instance/service-accounts/default/identity?audience={quote(audience, safe='')}"
            "&format=full"
        )
        try:
            async with httpx.AsyncClient(timeout=2.0) as meta_client:
                resp = await meta_client.get(url, headers={"Metadata-Flavor": "Google"})
        except httpx.HTTPError as exc:
            raise MCPAuthError(
                f"Failed to fetch Google ID token for MCP service: {exc}",
                code=JSONRPC_UNAUTHORIZED,
            ) from exc
        if resp.status_code != 200 or not resp.text.strip():
            raise MCPAuthError(
                f"Failed to fetch Google ID token for MCP service (status={resp.status_code})",
                code=JSONRPC_UNAUTHORIZED,
            )
        return resp.text.strip()

    async def _get_google_id_token(self) -> str:
        now = time.monotonic()
        if self._cached_id_token and now < self._id_token_expires_at:
            return self._cached_id_token
        fetcher = self._id_token_fetcher or self._fetch_metadata_id_token
        try:
            token = (await fetcher(self._base_url)).strip()
        except MCPAuthError:
            raise
        except Exception as exc:
            raise MCPAuthError(
                f"Failed to fetch Google ID token for MCP service: {exc}",
                code=JSONRPC_UNAUTHORIZED,
            ) from exc
        if not token:
            raise MCPAuthError(
                "Received empty Google ID token for MCP service",
                code=JSONRPC_UNAUTHORIZED,
            )
        self._cached_id_token = token
        self._id_token_expires_at = now + 300.0
        return token

    async def _rpc(
        self,
        *,
        method: str,
        params: dict[str, Any] | None = None,
        tool_name: str | None = None,
        traceparent: str | None = None,
        extra_headers: dict[str, str] | None = None,
        beside: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        req_id = str(uuid.uuid4())
        span_name = f"{method} {tool_name}" if tool_name else method
        tracer = get_tracer("gdelt_intel.mcp_client")
        t0 = time.perf_counter()
        outcome = "ok"

        with tracer.start_as_current_span(span_name, kind=trace.SpanKind.CLIENT) as span:
            span.set_attribute("mcp.method.name", method)
            span.set_attribute("mcp.protocol.version", MCP_PROTOCOL_VERSION)
            span.set_attribute("jsonrpc.request.id", req_id)
            if tool_name is not None:
                span.set_attribute("gen_ai.tool.name", tool_name)

            merged_params = dict(params or {})
            merged_params["_meta"] = self._build_meta(traceparent) | (beside or {})

            headers: dict[str, str] = {
                "Authorization": f"Bearer {self._token}",
                "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
                "Mcp-Method": method,
                "Content-Type": "application/json",
            }
            if tool_name is not None:
                headers["Mcp-Name"] = tool_name
            if self._use_google_id_token:
                id_token = await self._get_google_id_token()
                headers["X-Serverless-Authorization"] = f"Bearer {id_token}"
            if extra_headers:
                headers.update(extra_headers)

            body = {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
                "params": merged_params,
            }

            try:
                last_exc: Exception | None = None
                for attempt in range(self._max_retries + 1):
                    client = self._next_client()
                    try:
                        resp = await client.post(
                            "/mcp",
                            content=json.dumps(
                                body, separators=(",", ":"), ensure_ascii=False
                            ).encode("utf-8"),
                            headers=headers,
                        )
                    except httpx.TransportError as exc:
                        last_exc = exc
                        if attempt < self._max_retries:
                            continue
                        outcome = "transport_error"
                        raise MCPError(f"MCP transport error: {exc}") from exc

                    # Retry idempotent 502/503 only (never retry 504 timeout or 4xx denials).
                    if resp.status_code in (502, 503) and attempt < self._max_retries:
                        continue

                    data = resp.json()
                    if "error" in data:
                        err = data["error"]
                        outcome = "rpc_error"
                        raise self._map_error(
                            code=int(err.get("code", -32603)),
                            message=str(err.get("message", "Unknown MCP error")),
                            status_code=resp.status_code,
                        )
                    result = dict(data["result"])
                    if result.get("isError"):  # the arguments didn't fit; the tool never ran
                        outcome = "rpc_error"
                        said = str((result.get("content") or [{}])[0].get("text", ""))
                        raise MCPValidationError(said, code=JSONRPC_INVALID_PARAMS)
                    return result

                outcome = "error"
                raise MCPError(f"MCP call failed after retries: {last_exc}")
            finally:
                record_mcp_client_duration(
                    method=method,
                    tool_name=tool_name or "",
                    outcome=outcome,
                    duration_sec=time.perf_counter() - t0,
                )

    async def discover(self) -> dict[str, Any]:
        """Call stateless `server/discover`."""
        return await self._rpc(method="server/discover")

    def _verify_manifest_against_lock(self, server_manifest: dict[str, Any]) -> None:
        if not self._lock_path.is_file():
            raise ManifestMismatchError(f"Missing pinned tools lockfile: {self._lock_path}")
        pinned = json.loads(self._lock_path.read_text(encoding="utf-8"))
        pinned_hash = str(pinned.get("manifest_sha256", ""))
        server_hash = str(server_manifest.get("manifest_sha256", ""))

        # Independently recompute manifest_sha256 from returned tools list so server cannot
        # spoof an arbitrary hash field while serving poisoned tool definitions.
        recomputed_canonical = json.dumps(
            {
                "protocol_version": server_manifest.get("protocol_version"),
                "tools": server_manifest.get("tools", []),
            },
            separators=(",", ":"),
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
        recomputed_hash = hashlib.sha256(recomputed_canonical).hexdigest()

        if not pinned_hash or server_hash != pinned_hash or recomputed_hash != pinned_hash:
            raise ManifestMismatchError(
                "MCP tool manifest hash mismatch (pinned="
                f"{pinned_hash[:12]} server={server_hash[:12]} "
                f"recomputed={recomputed_hash[:12]})"
            )

    def invalidate_manifest_cache(self) -> None:
        """Invalidate any cached `tools/list` manifest so the next call re-verifies."""
        self._cached_manifest = None
        self._manifest_expires_at = 0.0

    async def list_tools(
        self,
        *,
        verify_lock: bool = True,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Fetch `tools/list`, verify canonical hash, and cache within `manifest_ttl_sec`."""
        now = time.monotonic()
        if (
            not force_refresh
            and self._cached_manifest is not None
            and now < self._manifest_expires_at
        ):
            return self._cached_manifest
        manifest = await self._rpc(method="tools/list")
        if verify_lock:
            self._verify_manifest_against_lock(manifest)
        if self._manifest_ttl_sec > 0.0:
            self._cached_manifest = manifest
            self._manifest_expires_at = time.monotonic() + self._manifest_ttl_sec
        return manifest

    async def read_resource(self, uri: str) -> dict[str, Any]:
        """Read a resource. A stored tool result comes back parsed, under `payload`."""
        result = await self._rpc(method="resources/read", params={"uri": uri})
        if uri.startswith("artifact://"):
            details = result.get("_meta", {}).get(OFFLOAD_KEY, {})
            return {**details, "payload": json.loads(result["contents"][0]["text"])}
        return result

    async def list_skills(self) -> list[dict[str, Any]]:
        """List the server's Agent Skills (`skills/list`, SEP-2640 Skills extension, Beta)."""
        result = await self._rpc(method="skills/list")
        return list(result.get("skills", []))

    async def read_skill_file(self, skill: dict[str, Any], uri: str | None = None) -> str:
        """Read one file of a listed skill and verify it against the digest the listing published.

        Why: a skill is text a model will follow, so it gets the same integrity check as the
        tool manifest; a file that changed after it was listed is refused, never returned.
        """
        target = uri or str(skill["uri"])
        listed = {str(r["uri"]): r for r in skill.get("resources", []) if isinstance(r, dict)}
        if target not in listed:
            raise ManifestMismatchError(f"Skill file not in the listing: {target}")
        result = await self.read_resource(target)
        text = str(result["contents"][0]["text"])
        raw = text.encode("utf-8")
        digest = f"sha256:{hashlib.sha256(raw).hexdigest()}"
        if digest != listed[target]["digest"] or len(raw) != listed[target]["size"]:
            raise ManifestMismatchError(f"Skill file digest mismatch: {target}")
        return text

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        verify_lock: bool = True,
        resolve_offload: bool = False,
        traceparent: str | None = None,
        own_document: OwnDocument | None = None,
    ) -> dict[str, Any]:
        """Verify tool manifest hash cleanly, call tool, and optionally resolve `artifact://`.

        A visitor's own document goes beside the arguments. References to what was found in it come
        back beside the result, here under `own_pieces`.
        """
        if verify_lock:
            await self.list_tools(verify_lock=True)

        try:
            result = await self._rpc(
                method="tools/call",
                params={"name": name, "arguments": arguments},
                tool_name=name,
                traceparent=traceparent,
                beside={OWN_DOCUMENT_KEY: own_document.model_dump()} if own_document else None,
            )
        except Exception:
            self.invalidate_manifest_cache()
            raise
        meta = result.get("_meta", {})
        own = {"own_pieces": meta[OWN_DOCUMENT_KEY]} if meta.get(OWN_DOCUMENT_KEY) else {}
        result = dict(meta.get(OFFLOAD_KEY) or result["structuredContent"]) | own
        if resolve_offload and result.get("truncated") and isinstance(result.get("handle"), str):
            resource = await self.read_resource(result["handle"])
            payload = resource.get("payload")
            if isinstance(payload, dict):
                return payload | own
        return result

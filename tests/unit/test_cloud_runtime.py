"""Unit tests for Cloud Run IAM ID token injection and cloud runtime configuration."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from gdelt_intel.config import Settings
from gdelt_intel.mcp_client.client import MCPAuthError, MCPClient


@pytest.mark.unit
def test_settings_mcp_google_id_token_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    default_cfg = Settings(_env_file=None)
    assert default_cfg.mcp_use_google_id_token is False

    monkeypatch.setenv("MCP_USE_GOOGLE_ID_TOKEN", "true")
    cloud_cfg = Settings(_env_file=None)
    assert cloud_cfg.mcp_use_google_id_token is True


@pytest.mark.unit
async def test_mcp_client_attaches_and_caches_google_id_token() -> None:
    seen_headers: list[dict[str, str]] = []
    seen_audiences: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append({k.lower(): v for k, v in request.headers.items()})
        body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": body["id"], "result": {"tools": []}},
        )

    async def _fake_fetcher(audience: str) -> str:
        seen_audiences.append(audience)
        return "google-id-tok-1"

    http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(_handler), base_url="https://mcp.run.app"
    )
    try:
        client = MCPClient(
            bearer_token="mcp-jwt-secret",
            base_url="https://mcp.run.app",
            clients=[http_client],
            use_google_id_token=True,
            id_token_fetcher=_fake_fetcher,
        )
        await client.discover()
        await client.discover()
    finally:
        await http_client.aclose()

    assert seen_audiences == ["https://mcp.run.app"]
    assert len(seen_headers) == 2
    for hdr in seen_headers:
        assert hdr["authorization"] == "Bearer mcp-jwt-secret"
        assert hdr["x-serverless-authorization"] == "Bearer google-id-tok-1"


@pytest.mark.unit
async def test_mcp_client_omits_serverless_header_when_disabled() -> None:
    seen_headers: list[dict[str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append({k.lower(): v for k, v in request.headers.items()})
        body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": body["id"], "result": {"tools": []}},
        )

    http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(_handler), base_url="http://mcp.local"
    )
    try:
        client = MCPClient(
            bearer_token="mcp-jwt-secret",
            base_url="http://mcp.local",
            clients=[http_client],
            use_google_id_token=False,
        )
        await client.discover()
    finally:
        await http_client.aclose()

    assert "x-serverless-authorization" not in seen_headers[0]


@pytest.mark.unit
async def test_mcp_client_raises_auth_error_on_metadata_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _rpc_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})

    class _FailMetaClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> _FailMetaClient:
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

        async def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
            assert headers == {"Metadata-Flavor": "Google"}
            assert "audience=https%3A%2F%2Fmcp.run.app" in url
            return httpx.Response(500, text="metadata unavailable")

    rpc_client = httpx.AsyncClient(
        transport=httpx.MockTransport(_rpc_handler), base_url="https://mcp.run.app"
    )
    monkeypatch.setattr("gdelt_intel.mcp_client.client.httpx.AsyncClient", _FailMetaClient)
    try:
        client = MCPClient(
            bearer_token="mcp-jwt-secret",
            base_url="https://mcp.run.app",
            clients=[rpc_client],
            use_google_id_token=True,
        )
        with pytest.raises(MCPAuthError, match="Failed to fetch Google ID token"):
            await client.discover()
    finally:
        await rpc_client.aclose()

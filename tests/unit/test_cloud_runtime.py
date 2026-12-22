"""Unit tests for Cloud Run IAM ID token injection and cloud runtime configuration."""

from __future__ import annotations

import json
from pathlib import Path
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


@pytest.mark.unit
async def test_daily_request_cap_and_demo_identity_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import redis.asyncio as aioredis
    from fastapi import HTTPException
    from redis.exceptions import RedisError

    from gdelt_intel.api.main import create_app
    from gdelt_intel.api.rate_limit import DailyRequestCap
    from gdelt_intel.auth.tokens import ensure_keypair, mint_token
    from gdelt_intel.db.pool import DatabasePools

    class _FakeRedisCap:
        def __init__(self, fail: bool = False) -> None:
            self.fail = fail
            self.counts: dict[str, int] = {}

        async def incr(self, key: str) -> int:
            if self.fail:
                raise RedisError("redis down")
            self.counts[key] = self.counts.get(key, 0) + 1
            return self.counts[key]

        async def expire(self, _key: str, _ttl: int) -> bool:
            return True

    disabled = DailyRequestCap(redis_client=_FakeRedisCap(), limit_per_day=0)  # type: ignore[arg-type]
    assert await disabled.consume() == 0

    cap = DailyRequestCap(redis_client=_FakeRedisCap(), limit_per_day=2)  # type: ignore[arg-type]
    assert await cap.consume() == 1
    assert await cap.consume() == 2
    with pytest.raises(HTTPException) as exc_info:
        await cap.consume()
    assert exc_info.value.status_code == 429

    fb_cap = DailyRequestCap(redis_client=_FakeRedisCap(fail=True), limit_per_day=1)  # type: ignore[arg-type]
    assert await fb_cap.consume() == 1
    with pytest.raises(HTTPException) as fb_exc:
        await fb_cap.consume()
    assert fb_exc.value.status_code == 429

    class _NoopPool:
        async def open(self) -> None:
            return None

        async def close(self) -> None:
            return None

    class _NoopRedis:
        async def ping(self) -> bool:
            return True

        async def aclose(self) -> None:
            return None

    class _DummyEmbedder:
        model_name = "dummy"
        dim = 384

        def get_tokenizer(self) -> Any:
            raise NotImplementedError

        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[1.0] + [0.0] * 383 for _ in texts]

    monkeypatch.setattr(DatabasePools, "open", _NoopPool.open, raising=True)
    monkeypatch.setattr(DatabasePools, "close", _NoopPool.close, raising=True)
    monkeypatch.setattr(aioredis, "from_url", lambda *_a, **_kw: _NoopRedis(), raising=True)

    priv = tmp_path / "k.pem"
    jwks = tmp_path / "j.json"
    ensure_keypair(priv, jwks)
    cfg = Settings(
        _env_file=None,
        app_env="ci",
        auth_private_key_path=priv,
        auth_jwks_path=jwks,
        demo_identities_only=True,
        demo_allowed_tenants="global_public,acme_corp",
        kill_switch_disable_cache_and_tools=True,
    )
    bad_tok = mint_token(
        tenant_id="other_tenant",
        role="analyst",
        user_id="u-1",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
    )
    ok_tok = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="u-2",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
    )
    app = create_app(cfg, embedder=_DummyEmbedder())
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://api.test"
        ) as client:
            r_bad = await client.post(
                "/query",
                headers={"Authorization": f"Bearer {bad_tok}"},
                json={"question": "Germany ports"},
            )
            assert r_bad.status_code == 403
            r_ok = await client.post(
                "/query",
                headers={"Authorization": f"Bearer {ok_tok}"},
                json={"question": "Germany ports"},
            )
            assert r_ok.status_code == 503  # past demo auth gate to kill-switch 503

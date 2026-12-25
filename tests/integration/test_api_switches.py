"""The whole app at its limits, and with the switch for an incident. It opens its database."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
import redis.asyncio as aioredis

from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings


@pytest.mark.integration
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


@pytest.mark.integration
async def test_incident_kill_switch_blocks_api_queries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gdelt_intel.api.main import create_app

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

    monkeypatch.setattr(aioredis, "from_url", lambda *_args, **_kwargs: _NoopRedis(), raising=True)
    priv = tmp_path / "k.pem"
    jwks = tmp_path / "j.json"
    cfg = Settings(
        _env_file=None,
        app_env="ci",
        auth_private_key_path=priv,
        auth_jwks_path=jwks,
        kill_switch_disable_cache_and_tools=True,
    )
    ensure_keypair(priv, jwks)
    tok = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="u-ks",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
    )
    app = create_app(cfg, embedder=_DummyEmbedder())
    async with app.router.lifespan_context(app):
        assert app.state.semantic_cache is None
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://api.test"
        ) as client:
            res = await client.post(
                "/query",
                headers={"Authorization": f"Bearer {tok}"},
                json={"question": "Germany ports"},
            )
            assert res.status_code == 503
            assert "containment" in res.json()["detail"].lower()

"""Integration tests for /health, /whoami, and PostgreSQL least-privilege roles."""

from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from httpx import ASGITransport, AsyncClient

from gdelt_intel.api.main import create_app
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings


@pytest.mark.integration
async def test_health_and_whoami_with_live_dependencies(tmp_path: Path) -> None:
    priv = tmp_path / "signing_key.pem"
    jwks = tmp_path / "jwks.json"
    ensure_keypair(priv, jwks)
    cfg = Settings(
        auth_private_key_path=priv,
        auth_jwks_path=jwks,
    )
    app = create_app(cfg)
    token = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="alice",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=priv,
        jwks_path=jwks,
    )

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            health_resp = await client.get("/health")
            assert health_resp.status_code == 200
            assert health_resp.json() == {
                "status": "ok",
                "dependencies": {"postgres": "ok", "redis": "ok"},
            }

            unauth_resp = await client.get("/whoami")
            assert unauth_resp.status_code == 401

            whoami_resp = await client.get("/whoami", headers={"Authorization": f"Bearer {token}"})
            assert whoami_resp.status_code == 200
            assert whoami_resp.json() == {
                "tenant_id": "acme_corp",
                "role": "analyst",
                "user_id": "alice",
            }


@pytest.mark.integration
async def test_health_returns_503_when_redis_unreachable(tmp_path: Path) -> None:
    """Verify /health reports 503 degraded without leaking DSNs when Redis cannot be reached."""
    priv = tmp_path / "signing_key.pem"
    jwks = tmp_path / "jwks.json"
    ensure_keypair(priv, jwks)
    cfg = Settings(
        auth_private_key_path=priv,
        auth_jwks_path=jwks,
        redis_url="redis://127.0.0.1:6399/0",
    )
    app = create_app(cfg)

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/health")
            assert resp.status_code == 503
            body = resp.json()
            assert body == {
                "status": "degraded",
                "dependencies": {"postgres": "ok", "redis": "unavailable"},
            }
            assert "6399" not in resp.text
            assert "postgresql://" not in resp.text


@pytest.mark.integration
@pytest.mark.security
async def test_postgres_roles_and_vector_extension() -> None:
    """Verify app_reader cannot bypass RLS or own tables, and vector exists in both DBs."""
    cfg = Settings()

    async with await psycopg.AsyncConnection.connect(
        cfg.database_url.get_secret_value()
    ) as live_conn:
        async with live_conn.cursor() as cur:
            await cur.execute(
                """
                SELECT rolname, rolsuper, rolbypassrls
                FROM pg_roles
                WHERE rolname IN (
                    'app_owner', 'app_writer', 'app_reader',
                    'app_checkpoint', 'app_auditor', 'app_maint'
                )
                ORDER BY rolname
                """
            )
            rows = {
                name: (super_flag, bypass_flag)
                for name, super_flag, bypass_flag in await cur.fetchall()
            }

            assert rows["app_reader"] == (False, False)
            assert rows["app_writer"] == (False, False)
            assert rows["app_owner"] == (False, False)
            assert rows["app_checkpoint"] == (False, False)
            assert rows["app_auditor"] == (False, False)
            assert rows["app_maint"] == (False, True)

            await cur.execute(
                """
                SELECT count(*)
                FROM pg_class c
                JOIN pg_roles r ON r.oid = c.relowner
                WHERE r.rolname = 'app_reader'
                """
            )
            owned_count = await cur.fetchone()
            assert owned_count is not None and owned_count[0] == 0

            await cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            assert await cur.fetchone() == ("vector",)

    async with await psycopg.AsyncConnection.connect(
        cfg.eval_database_url.get_secret_value()
    ) as eval_conn:
        async with eval_conn.cursor() as cur:
            await cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            assert await cur.fetchone() == ("vector",)

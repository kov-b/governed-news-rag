"""The picture of who can read what shows what the database says, not a list of ours."""

from __future__ import annotations

from pathlib import Path

import httpx
import psycopg
import pytest

from gdelt_intel.api.demo import IDENTITIES
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import allowed_roles
from gdelt_intel.auth.tokens import ensure_keypair
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools

pytestmark = pytest.mark.integration


async def test_the_database_counts_only_what_each_person_may_read(tmp_path: Path) -> None:
    cfg = Settings(
        app_env="local",
        auth_private_key_path=tmp_path / "key.pem",
        auth_jwks_path=tmp_path / "jwks.json",
    )
    ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)
    with psycopg.connect(cfg.database_url_maint.get_secret_value()) as conn:
        rows = conn.execute(
            "SELECT tenant_id, access_role, count(*) FROM documents"
            " WHERE deleted_at IS NULL GROUP BY 1, 2"
        ).fetchall()

    app = create_app(cfg)
    app.state.db_pools = DatabasePools(cfg)
    await app.state.db_pools.open()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://demo.test"
        ) as web:
            counted = (await web.get("/demo/library")).json()
    finally:
        await app.state.db_pools.close()

    assert set(counted) == set(IDENTITIES)
    for identity, (tenant_id, role, _) in IDENTITIES.items():
        may_read = {
            f"{owner}:{level}": n
            for owner, level, n in rows
            if (owner, level) == ("global_public", "public")
            or (owner == tenant_id and level in allowed_roles(role))
        }
        assert counted[identity] == may_read, identity

"""One test per audit finding (docs/AUDIT.md) that needs the database.

Each test was written before its fix and failed until the fix landed. The names carry the number of
the finding, so `test_aud_n8_...` belongs to finding N8. They stay so the same bug can't return.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import uuid
from typing import Any

import httpx
import psycopg
import pytest
import redis.asyncio as aioredis

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.governance.retention import run_retention_sweep
from gdelt_intel.governance.tenants import offboard_tenant, provision_tenant
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.mcp_server.artifact_store import maybe_offload_payload, read_artifact
from gdelt_intel.mcp_server.tools import MCP_PROTOCOL_VERSION


class _StubEmbedder:
    model_name = "aud-stub-384"
    dim = 384

    def get_tokenizer(self) -> Any:
        return None

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 383 for _ in texts]


@pytest.mark.integration
async def test_aud_n15_unauthenticated_mcp_request_does_not_write_chained_audit_row(
    tmp_path: Any,
) -> None:
    cfg = Settings(
        auth_private_key_path=tmp_path / "k.pem",
        auth_jwks_path=tmp_path / "jwks.json",
    )
    from gdelt_intel.auth.tokens import ensure_keypair

    ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)
    pools = DatabasePools(cfg)
    await pools.open()
    redis_client = aioredis.from_url(cfg.redis_url.get_secret_value())
    try:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_auditor.get_secret_value()
        ) as aconn:
            async with aconn.cursor() as cur:
                await cur.execute("SELECT COUNT(*) FROM audit_log")
                row = await cur.fetchone()
                before_count = int(row[0]) if row else 0

        app = create_mcp_app(
            settings=cfg,
            pools=pools,
            redis_client=redis_client,
            embedder=_StubEmbedder(),
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://mcp.local",
        ) as client:
            resp = await client.post(
                "/mcp",
                headers={
                    "MCP-Protocol-Version": MCP_PROTOCOL_VERSION,
                    "Accept": "application/json",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
        assert resp.status_code == 401

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_auditor.get_secret_value()
        ) as aconn:
            async with aconn.cursor() as cur:
                await cur.execute("SELECT COUNT(*) FROM audit_log")
                row = await cur.fetchone()
                after_count = int(row[0]) if row else 0

        assert after_count == before_count
    finally:
        await redis_client.aclose()
        await pools.close()


@pytest.mark.integration
async def test_aud_n17_same_tenant_other_user_cannot_read_artifact_by_uuid() -> None:
    cfg = Settings()
    alice = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="alice-n17")
    bob = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="bob-n17")
    payload = {"items": [{"source_id": "s1", "snippet": "x" * 2000}], "returned_count": 1}
    artifact_uuid: uuid.UUID | None = None

    try:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_writer.get_secret_value()
        ) as wconn:
            envelope, _size, offloaded = await maybe_offload_payload(
                wconn,
                payload=payload,
                auth_ctx=alice,
                user_hash=hashlib.sha256(alice.user_id.encode("utf-8")).hexdigest(),
                max_bytes=128,
            )
            assert offloaded is True
            artifact_uuid = uuid.UUID(str(envelope["handle"]).removeprefix("artifact://"))

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url.get_secret_value()
        ) as rconn:
            bob_read = await read_artifact(rconn, artifact_id=artifact_uuid, auth_ctx=bob)
        assert bob_read is None
    finally:
        if artifact_uuid is not None:
            async with await psycopg.AsyncConnection.connect(
                cfg.database_url_maint.get_secret_value()
            ) as mconn:
                async with mconn.transaction():
                    async with mconn.cursor() as cur:
                        await cur.execute(
                            "DELETE FROM artifacts WHERE artifact_id = %s", (artifact_uuid,)
                        )


@pytest.mark.integration
async def test_aud_n18_retention_preserves_thread_with_recent_checkpoint() -> None:
    cfg = Settings()
    thread_id = f"acme_corp:u_n18:{uuid.uuid4().hex[:8]}"
    try:
        async with await psycopg.AsyncConnection.connect(
            cfg.checkpoint_database_url.get_secret_value()
        ) as cconn:
            async with cconn.transaction():
                async with cconn.cursor() as cur:
                    await cur.execute(
                        """
                        INSERT INTO checkpoints (
                            thread_id, checkpoint_ns, checkpoint_id, checkpoint, created_at
                        )
                        VALUES
                            (%s, '', 'cp-old', '{}'::jsonb, %s),
                            (%s, '', 'cp-new', '{}'::jsonb, %s)
                        """,
                        (
                            thread_id,
                            dt.datetime.now(dt.UTC) - dt.timedelta(hours=72),
                            thread_id,
                            dt.datetime.now(dt.UTC) - dt.timedelta(hours=1),
                        ),
                    )

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            # only threads matter here. 30 days would take the demo's November as well
            await run_retention_sweep(mconn, retention_days=1500, checkpoint_ttl_hours=24)

        async with await psycopg.AsyncConnection.connect(
            cfg.checkpoint_database_url.get_secret_value()
        ) as cconn:
            async with cconn.cursor() as cur:
                await cur.execute(
                    "SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s", (thread_id,)
                )
                row = await cur.fetchone()
                remaining = int(row[0]) if row else 0
        assert remaining >= 1
    finally:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            async with mconn.transaction():
                async with mconn.cursor() as cur:
                    await cur.execute("DELETE FROM checkpoints WHERE thread_id = %s", (thread_id,))


@pytest.mark.integration
async def test_aud_n19_tenant_offboarding_does_not_delete_underscore_wildcard_sibling() -> None:
    cfg = Settings()
    suffix = uuid.uuid4().hex[:6]
    tenant_under = f"aud_n19_{suffix}"
    tenant_dash = f"aud-n19-{suffix}"
    thread_under = f"{tenant_under}:u1:c1"
    thread_dash = f"{tenant_dash}:u2:c2"

    try:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            await provision_tenant(mconn, tenant_id=tenant_under, display_name="Underscore Tenant")
            await provision_tenant(mconn, tenant_id=tenant_dash, display_name="Dash Sibling")

        async with await psycopg.AsyncConnection.connect(
            cfg.checkpoint_database_url.get_secret_value()
        ) as cconn:
            async with cconn.transaction():
                async with cconn.cursor() as cur:
                    await cur.execute(
                        """
                        INSERT INTO checkpoints (
                            thread_id, checkpoint_ns, checkpoint_id, checkpoint, created_at
                        )
                        VALUES
                            (%s, '', 'cp1', '{}'::jsonb, %s),
                            (%s, '', 'cp2', '{}'::jsonb, %s)
                        """,
                        (
                            thread_under,
                            dt.datetime.now(dt.UTC),
                            thread_dash,
                            dt.datetime.now(dt.UTC),
                        ),
                    )

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            await offboard_tenant(mconn, tenant_id=tenant_under, delete_tenant_row=True)

        async with await psycopg.AsyncConnection.connect(
            cfg.checkpoint_database_url.get_secret_value()
        ) as cconn:
            async with cconn.cursor() as cur:
                await cur.execute(
                    "SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s", (thread_dash,)
                )
                row = await cur.fetchone()
                sibling_remaining = int(row[0]) if row else 0
        assert sibling_remaining == 1
    finally:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            async with mconn.transaction():
                async with mconn.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM checkpoints WHERE thread_id = ANY(%s)",
                        ([thread_under, thread_dash],),
                    )
                    await cur.execute(
                        "DELETE FROM tenants WHERE tenant_id = ANY(%s)",
                        ([tenant_under, tenant_dash],),
                    )

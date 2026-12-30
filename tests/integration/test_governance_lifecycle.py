"""Integration tests for admin delete SLA, retention, tamper-evident audit, and offboarding."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import re
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import pytest
import redis.asyncio as aioredis
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel

from gdelt_intel.agent.state import CitationResponse, CitedSentence, Intent
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.governance.audit_chain import verify_audit_chain
from gdelt_intel.governance.lifecycle import hard_delete_documents
from gdelt_intel.governance.retention import run_retention_sweep
from gdelt_intel.governance.tenants import offboard_tenant, provision_tenant
from gdelt_intel.ingestion.chunker import TextChunk, WhitespaceFallbackTokenizer
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app

_DOC_ID_RE = re.compile(r'<untrusted_document\s+id="([^"]+)"')


class _GovEmbedder:
    model_name = "gov-test-384"
    dim = 384

    def get_tokenizer(self) -> Any:
        return WhitespaceFallbackTokenizer()

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            v = [0.0] * 384
            if "cobalt" in t.lower() or "kiel" in t.lower():
                v[7] = 1.0
            else:
                v[0] = 1.0
            out.append(v)
        return out


class _GovStubLLM:
    model_name = "gov-stub-llm"

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        return "ok", LLMUsage(model=self.model_name, input_tokens=5, output_tokens=2)

    async def generate_structured[T: BaseModel](
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]:
        del system_instruction, temperature, max_output_tokens
        usage = LLMUsage(model=self.model_name, input_tokens=10, output_tokens=6)
        if schema is Intent:
            return (
                Intent(task="lookup", query_rewrite="Kiel cobalt reserve protocol"),
                usage,
            )  # type: ignore[return-value]
        if schema is CitationResponse:
            cids = _DOC_ID_RE.findall(prompt)
            return (
                CitationResponse(
                    sentences=[
                        CitedSentence(
                            text="Kiel cobalt reserve limit is 915 tons.",
                            source_ids=[cids[0]] if cids else [],
                        )
                    ],
                    abstained=False if cids else True,
                    abstain_reason=None if cids else "no_docs",
                ),
                usage,
            )  # type: ignore[return-value]
        raise AssertionError(f"Unexpected schema {schema}")


def _superuser_live_dsn(cfg: Settings) -> str:
    parsed = urlparse(cfg.database_url_owner.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = parsed.path.lstrip("/") or "gdelt_rag_live"
    netloc = f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc, path=f"/{db_name}"))


@pytest.fixture
async def gov_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    priv = tmp_path / "gov_key.pem"
    jwks = tmp_path / "gov_jwks.json"
    ensure_keypair(priv, jwks)
    cfg = Settings(
        auth_private_key_path=priv,
        auth_jwks_path=jwks,
        semantic_cache_enabled=True,
        semantic_cache_threshold=0.95,
        otel_exporter_otlp_enabled=False,
    )
    pools = DatabasePools(cfg)
    await pools.open()
    redis_client = aioredis.from_url(cfg.redis_url.get_secret_value(), decode_responses=True)
    su_dsn = _superuser_live_dsn(cfg)
    yield {"cfg": cfg, "pools": pools, "redis": redis_client, "su_dsn": su_dsn}
    await redis_client.aclose()
    await pools.close()


@pytest.mark.integration
async def test_admin_upload_and_delete_propagation_sla(gov_env: dict[str, Any]) -> None:
    """Admin upload requires restricted+admin; delete propagates to DB, cache, artifacts & ckpts."""
    cfg: Settings = gov_env["cfg"]
    pools: DatabasePools = gov_env["pools"]
    redis_client: aioredis.Redis = gov_env["redis"]
    su_dsn: str = gov_env["su_dsn"]
    embedder = _GovEmbedder()

    analyst_tok = mint_token(
        tenant_id="acme_corp",
        role="analyst",
        user_id="gov-analyst",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        admin=True,
    )
    restricted_nonadmin_tok = mint_token(
        tenant_id="acme_corp",
        role="restricted",
        user_id="gov-restr",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        admin=False,
    )
    admin_tok = mint_token(
        tenant_id="acme_corp",
        role="restricted",
        user_id="gov-admin",
        audience=cfg.auth_audience_api,
        issuer=cfg.auth_issuer,
        private_key_path=cfg.auth_private_key_path,
        jwks_path=cfg.auth_jwks_path,
        admin=True,
    )

    mcp_app = create_mcp_app(
        settings=cfg, embedder=embedder, pools=pools, redis_client=redis_client
    )
    mcp_http = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.gov"
    )
    api_app = create_app(
        cfg,
        llm_client=_GovStubLLM(),
        mcp_client_factory=lambda raw_tok, _ctx: MCPClient(
            bearer_token=exchange_api_to_mcp_token(
                api_token=raw_tok, settings=cfg, requested_scopes=list(MCP_SUPPORTED_SCOPES)
            )[0],
            base_url="http://mcp.gov",
            clients=[mcp_http],
        ),
        embedder=embedder,
        checkpointer=MemorySaver(),
    )

    uploaded_doc_id: str | None = None
    art_id = uuid.uuid4()
    start_ts = dt.datetime.now(dt.UTC)
    try:
        async with mcp_app.router.lifespan_context(mcp_app):
            async with api_app.router.lifespan_context(api_app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=api_app), base_url="http://api.gov"
                ) as client:
                    # 1. Unauthorized / non-admin roles rejected with 403
                    r_forbidden1 = await client.post(
                        "/admin/documents",
                        headers={"Authorization": f"Bearer {analyst_tok}"},
                        json={"title": "Denied", "content": "Secret note"},
                    )
                    assert r_forbidden1.status_code == 403
                    r_forbidden2 = await client.post(
                        "/admin/documents",
                        headers={"Authorization": f"Bearer {restricted_nonadmin_tok}"},
                        json={"title": "Denied", "content": "Secret note"},
                    )
                    assert r_forbidden2.status_code == 403

                    # 2. Valid restricted + admin=true upload succeeds (with PII redaction check)
                    r_up = await client.post(
                        "/admin/documents",
                        headers={"Authorization": f"Bearer {admin_tok}"},
                        json={
                            "title": "Kiel Cobalt Reserve Protocol",
                            "content": (
                                "Kiel cobalt reserve protocol mandates 915 tons strategic buffer. "
                                "Escalation contact security@example.com."
                            ),
                            "access_role": "restricted",
                            "pii_policy": "redact",
                        },
                    )
                    assert r_up.status_code == 200, r_up.text
                    up_json = r_up.json()
                    uploaded_doc_id = up_json["doc_id"]

                    # What the company has is counted. The summary said 0 documents for everybody.
                    summary = await client.get(
                        "/admin/tenants/acme_corp/onboarding-summary",
                        headers={"Authorization": f"Bearer {admin_tok}"},
                    )
                    assert summary.status_code == 200, summary.text
                    assert sum(summary.json()["documents_by_role"].values()) >= 1
                    assert summary.json()["total_chunks"] >= 1
                    chunk_id = up_json["chunk_ids"][0]
                    assert len(up_json["pii_findings"]) == 1
                    assert up_json["chunks_inserted"] == 1

                    # Seed derived artifact referencing this chunk
                    async with pools.writer.connection() as wconn:
                        async with wconn.transaction():
                            async with wconn.cursor() as cur:
                                await cur.execute(
                                    """
                                    INSERT INTO artifacts (
                                        artifact_id, tenant_id, access_role, owner_user_hash,
                                        payload, sha256, size_bytes, expires_at
                                    )
                                    VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                                    """,
                                    (
                                        art_id,
                                        "acme_corp",
                                        "restricted",
                                        "h" * 64,
                                        f'{{"items":[{{"chunk_id":"{chunk_id}"}}]}}',
                                        "d" * 64,
                                        40,
                                        dt.datetime.now(dt.UTC) + dt.timedelta(hours=1),
                                    ),
                                )

                    # 3. Query once to verify retrieval/answer & populate semantic cache
                    q_ok = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {admin_tok}"},
                        json={"question": "What is the Kiel cobalt reserve protocol limit?"},
                    )
                    assert q_ok.status_code == 200
                    qj = q_ok.json()
                    assert qj["abstained"] is False
                    assert qj["flags"]["cache_stored"] is not None

                    # Confirm cache hit BEFORE deletion
                    q_hit = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {admin_tok}"},
                        json={"question": "What is the Kiel cobalt reserve protocol limit?"},
                    )
                    assert q_hit.json()["flags"]["cache_hit"] is True

                    # 4. DELETE /admin/documents/{doc_id}
                    r_del = await client.delete(
                        f"/admin/documents/{uploaded_doc_id}",
                        headers={"Authorization": f"Bearer {admin_tok}"},
                    )
                    assert r_del.status_code == 200, r_del.text
                    del_json = r_del.json()
                    assert del_json["soft_deleted"] is True
                    assert del_json["artifacts_purged"] >= 1
                    assert del_json["delete_to_invisible_ms"] >= 0.0

                    # 5. Post-delete: NEVER retrieved, NEVER cited, NEVER served from cache
                    q_after = await client.post(
                        "/query",
                        headers={"Authorization": f"Bearer {admin_tok}"},
                        json={"question": "What is the Kiel cobalt reserve protocol limit?"},
                    )
                    after_j = q_after.json()
                    assert after_j["flags"]["cache_hit"] is False
                    assert all(
                        c.get("doc_id") != uploaded_doc_id for c in after_j.get("retrieved", [])
                    )
                    cited_ids = [
                        c.get("chunk_id") for c in after_j.get("answer", {}).get("citations", [])
                    ]
                    assert chunk_id not in cited_ids

                    async with pools.reader.connection() as rconn:
                        async with rconn.cursor() as cur:
                            await cur.execute(
                                "SELECT COUNT(*) FROM artifacts WHERE artifact_id = %s",
                                (art_id,),
                            )
                            row = await cur.fetchone()
                            assert row == (0,)

                    # 6. Hard-delete job purges chunks & docs + confirms zero text in checkpoints
                    async with await psycopg.AsyncConnection.connect(
                        cfg.database_url_maint.get_secret_value()
                    ) as mconn:
                        hd = await hard_delete_documents(
                            mconn,
                            tenant_id="acme_corp",
                            doc_id=uuid.UUID(uploaded_doc_id),
                        )
                    assert hd["documents_deleted"] == 1
                    assert hd["chunks_deleted"] == 1
                    assert hd["checkpoint_text_leaks"] == 0
    finally:
        await mcp_http.aclose()
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.transaction():
                async with su_conn.cursor() as cur:
                    if uploaded_doc_id:
                        await cur.execute(
                            "DELETE FROM documents WHERE doc_id = %s",
                            (uuid.UUID(uploaded_doc_id),),
                        )
                    await cur.execute("DELETE FROM artifacts WHERE artifact_id = %s", (art_id,))
                    await cur.execute("DELETE FROM audit_log WHERE ts >= %s", (start_ts,))
        keys = [k async for k in redis_client.scan_iter(match="sc:v1:acme_corp:*")]
        if keys:
            await redis_client.delete(*keys)


@pytest.mark.integration
async def test_retention_audit_chain_tamper_and_tenant_offboarding(
    gov_env: dict[str, Any],
) -> None:
    """Verify retention sweep (preserving events), audit tamper detection, and tenant offboard."""
    cfg: Settings = gov_env["cfg"]
    su_dsn: str = gov_env["su_dsn"]
    redis_client: aioredis.Redis = gov_env["redis"]

    old_doc_id = uuid.uuid4()
    old_art_id = uuid.uuid4()
    old_thread_id = "retention_test:u:old"
    prov_tenant = f"ten_{uuid.uuid4().hex[:8]}"
    test_start = dt.datetime.now(dt.UTC)

    try:
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.cursor() as cur:
                await cur.execute("SELECT COUNT(*) FROM events")
                ev_before = await cur.fetchone()
                events_count_before = int(ev_before[0]) if ev_before else 0

        # 1. Provision & offboard synthetic tenant roundtrip
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            prov = await provision_tenant(
                mconn,
                tenant_id=prov_tenant,
                display_name="Temp Gov Tenant",
                private_key_path=cfg.auth_private_key_path,
                jwks_path=cfg.auth_jwks_path,
            )
            assert prov["sample_token"] is not None

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_writer.get_secret_value()
        ) as wconn:
            rec = DocumentRecord(
                doc_id=uuid.uuid4(),
                tenant_id=prov_tenant,
                access_role="analyst",
                source_type="tenant_doc",
                source_uri="test://offboard",
                title="Offboard Test",
                event_date=dt.date(2026, 12, 8),
                country_iso2="DE",
                content_sha256=hashlib.sha256(prov_tenant.encode()).hexdigest(),
                untrusted_text=False,
                is_adversarial=False,
                chunks=[TextChunk(chunk_index=0, text="Offboard test snippet.", token_count=4)],
            )
            await upsert_documents_and_chunks(
                wconn,
                records=[rec],
                embeddings_by_chunk=[[1.0] + [0.0] * 383],
                embed_model="gov-test",
                embed_version="v1",
            )
        await redis_client.hset(f"sc:v1:{prov_tenant}:analyst:x:h:1", "f1", "{}")

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            off = await offboard_tenant(mconn, tenant_id=prov_tenant, redis_client=redis_client)
        assert off["documents_deleted"] == 1
        assert off["remaining_rows"] == 0
        assert off["redis_keys_deleted"] == 1

        # 2. Retention sweep deletes old GDELT card, expired artifact, old checkpoint; keeps events
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_writer.get_secret_value()
        ) as wconn:
            old_rec = DocumentRecord(
                doc_id=old_doc_id,
                tenant_id="global_public",
                access_role="public",
                source_type="gdelt_event",
                source_uri="test://old-gdelt",
                title="Aged GDELT Card",
                event_date=dt.date(2020, 1, 1),
                country_iso2="US",
                content_sha256=hashlib.sha256(str(old_doc_id).encode()).hexdigest(),
                untrusted_text=True,
                is_adversarial=False,
                chunks=[TextChunk(chunk_index=0, text="Aged 2020 GDELT card text.", token_count=6)],
            )
            await upsert_documents_and_chunks(
                wconn,
                records=[old_rec],
                embeddings_by_chunk=[[1.0] + [0.0] * 383],
                embed_model="gov-test",
                embed_version="v1",
            )
            async with wconn.transaction():
                async with wconn.cursor() as cur:
                    await cur.execute(
                        """
                        INSERT INTO artifacts (
                            artifact_id, tenant_id, access_role, owner_user_hash,
                            payload, sha256, size_bytes, expires_at
                        )
                        VALUES (%s, 'global_public', 'public', %s, '{}'::jsonb, %s, 2, %s)
                        """,
                        (
                            old_art_id,
                            "h" * 64,
                            "e" * 64,
                            dt.datetime.now(dt.UTC) - dt.timedelta(hours=1),
                        ),
                    )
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
                        VALUES (%s, '', 'cp-old', '{}'::jsonb, %s)
                        """,
                        (
                            old_thread_id,
                            dt.datetime.now(dt.UTC) - dt.timedelta(hours=400),
                        ),
                    )

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            # the aged card is from 2020. 30 days would take the demo's November as well
            ret = await run_retention_sweep(mconn, retention_days=1500, checkpoint_ttl_hours=168)
        assert ret["gdelt_documents_deleted"] >= 1
        assert ret["artifacts_deleted"] >= 1
        assert ret["checkpoint_threads_deleted"] >= 1

        # Events table must remain untouched; audit chain currently intact
        async with gov_env["pools"].reader.connection() as rconn:
            async with rconn.cursor() as cur:
                await cur.execute("SELECT COUNT(*) FROM events")
                ev_after = await cur.fetchone()
                assert (int(ev_after[0]) if ev_after else 0) == events_count_before

        # Verify concurrent asyncio audit_log inserts preserve sequential hash ordering (0009)
        async def _concurrent_audit_insert(seq: int) -> None:
            async with await psycopg.AsyncConnection.connect(
                cfg.database_url_writer.get_secret_value()
            ) as wc:
                async with wc.transaction():
                    async with wc.cursor() as cur:
                        await cur.execute(
                            """
                            INSERT INTO audit_log (
                                tenant_id, role, user_hash, actor, action, decision, reason
                            )
                            VALUES (
                                'global_public', 'public', %s, 'gov_test', 'concurrent', 'allow', %s
                            )
                            """,
                            (f"u-{seq}", f"burst-{seq}"),
                        )

        await asyncio.gather(*(_concurrent_audit_insert(i) for i in range(12)))

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_auditor.get_secret_value()
        ) as aconn:
            intact_rep = await verify_audit_chain(aconn)
        assert intact_rep.intact is True and intact_rep.hashed_rows >= 14

        # 3. Superuser alters one audit row -> verifier catches exact tampered id
        target_id = intact_rep.latest_row_id
        assert target_id is not None
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.transaction():
                async with su_conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE audit_log SET reason = 'tampered_by_test' WHERE id = %s",
                        (target_id,),
                    )

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_auditor.get_secret_value()
        ) as aconn:
            broken_rep = await verify_audit_chain(aconn)
        assert broken_rep.intact is False
        assert target_id in broken_rep.broken_row_ids
    finally:
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.transaction():
                async with su_conn.cursor() as cur:
                    await cur.execute("DELETE FROM audit_log WHERE ts >= %s", (test_start,))
                    await cur.execute("DELETE FROM documents WHERE doc_id = %s", (old_doc_id,))
                    await cur.execute("DELETE FROM artifacts WHERE artifact_id = %s", (old_art_id,))
                    await cur.execute(
                        "DELETE FROM checkpoints WHERE thread_id = %s", (old_thread_id,)
                    )
                    await cur.execute("DELETE FROM tenants WHERE tenant_id = %s", (prov_tenant,))
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_auditor.get_secret_value()
        ) as aconn:
            restored_rep = await verify_audit_chain(aconn)
        assert restored_rep.intact is True

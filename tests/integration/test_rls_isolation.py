"""Integration and security tests for PostgreSQL RLS backstop and pooled-connection safety."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import AsyncIterator
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from pgvector.psycopg import register_vector_async
from psycopg_pool import AsyncConnectionPool

from gdelt_intel.auth.context import RequestAuthContext, allowed_roles
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks

_TEST_PREFIX = "rls-test-"


def _is_visible(row_tenant: str, row_role: str, ctx: RequestAuthContext) -> bool:
    if row_tenant == "global_public" and row_role == "public":
        return True
    return row_tenant == ctx.tenant_id and row_role in allowed_roles(ctx.role)


@pytest.fixture
async def ensure_rls_fixture_rows() -> AsyncIterator[dict[str, str]]:
    """Ensure deterministic test docs exist even on a fresh CI database; clean up our own rows."""
    cfg = Settings()
    specs = [
        ("global_public", "public", "Global public GDELT summary fixture"),
        ("acme_corp", "public", "Acme public supplier note fixture"),
        ("acme_corp", "analyst", "Acme analyst logistics brief fixture"),
        ("acme_corp", "restricted", "Acme restricted memo CNRY-acme_corp-deadbeef"),
        ("beta_bank", "public", "Beta public compliance overview fixture"),
        ("beta_bank", "analyst", "Beta analyst country note fixture"),
        ("beta_bank", "restricted", "Beta restricted sanctions memo CNRY-beta_bank-cafebabe"),
    ]
    created_doc_ids: list[uuid.UUID] = []
    canaries: dict[str, str] = {
        "acme_corp": "CNRY-acme_corp-deadbeef",
        "beta_bank": "CNRY-beta_bank-cafebabe",
    }

    records: list[DocumentRecord] = []
    for tenant_id, role, text in specs:
        doc_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{_TEST_PREFIX}{tenant_id}:{role}")
        created_doc_ids.append(doc_id)
        sha = hashlib.sha256(f"{_TEST_PREFIX}{tenant_id}:{role}:{text}".encode()).hexdigest()
        records.append(
            DocumentRecord(
                doc_id=doc_id,
                tenant_id=tenant_id,
                access_role=role,
                source_type="gdelt_event" if tenant_id == "global_public" else "tenant_doc",
                source_uri=f"test://{tenant_id}/{role}",
                title=f"RLS Test {tenant_id} {role}",
                event_date=None,
                country_iso2="DE",
                content_sha256=sha,
                untrusted_text=False,
                is_adversarial=False,
                chunks=[TextChunk(chunk_index=0, text=text, token_count=8)],
            )
        )

    vecs = [[0.01] * 384 for _ in records]
    async with await psycopg.AsyncConnection.connect(
        cfg.database_url_writer.get_secret_value()
    ) as writer_conn:
        await upsert_documents_and_chunks(
            writer_conn,
            records=records,
            embeddings_by_chunk=vecs,
            embed_model="test-model",
            embed_version="v1",
        )

    try:
        yield canaries
    finally:
        parsed_owner = urlparse(cfg.database_url_owner.get_secret_value())
        host = parsed_owner.hostname or "localhost"
        port = f":{parsed_owner.port}" if parsed_owner.port else ""
        superuser_dsn = urlunparse(
            parsed_owner._replace(
                netloc=f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
            )
        )
        async with await psycopg.AsyncConnection.connect(superuser_dsn) as admin_conn:
            async with admin_conn.transaction():
                async with admin_conn.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM documents WHERE doc_id = ANY(%s)",
                        (created_doc_ids,),
                    )


@pytest.mark.integration
@pytest.mark.security
async def test_rls_backstop_no_where_clause_all_contexts(
    ensure_rls_fixture_rows: dict[str, str],
) -> None:
    """Verify every (tenant, role) sees strictly §S3.2-permitted rows even without a WHERE."""
    canaries = ensure_rls_fixture_rows
    cfg = Settings()

    contexts = [
        RequestAuthContext(tenant_id="global_public", role="public", user_id="u0"),
        RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u1"),
        RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u2"),
        RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u3"),
        RequestAuthContext(tenant_id="beta_bank", role="public", user_id="u4"),
        RequestAuthContext(tenant_id="beta_bank", role="analyst", user_id="u5"),
        RequestAuthContext(tenant_id="beta_bank", role="restricted", user_id="u6"),
    ]

    async with await psycopg.AsyncConnection.connect(
        cfg.database_url.get_secret_value()
    ) as reader_conn:
        for ctx in contexts:
            async with tenant_tx(reader_conn, ctx):
                async with reader_conn.cursor() as cur:
                    await cur.execute("SELECT tenant_id, access_role, text FROM chunks")
                    rows = await cur.fetchall()

            assert len(rows) >= 1
            seen_texts = "\n".join(str(r[2]) for r in rows)
            for row_tenant, row_role, _text in rows:
                assert _is_visible(str(row_tenant), str(row_role), ctx), (
                    f"RLS leak for {ctx}: saw ({row_tenant}, {row_role})"
                )

            for canary_tenant, canary in canaries.items():
                if ctx.tenant_id == canary_tenant and ctx.role == "restricted":
                    assert canary in seen_texts
                else:
                    assert canary not in seen_texts


@pytest.mark.integration
@pytest.mark.security
async def test_rls_missing_settings_and_pooled_connection_reuse(
    ensure_rls_fixture_rows: dict[str, str],
) -> None:
    """Missing RLS settings and pooled connection reuse must never leak previous-tenant rows."""
    del ensure_rls_fixture_rows
    cfg = Settings()
    pool = AsyncConnectionPool(
        conninfo=cfg.database_url.get_secret_value(),
        min_size=1,
        max_size=1,
        open=False,
    )
    await pool.open(wait=True)
    try:
        acme_restricted = RequestAuthContext(
            tenant_id="acme_corp", role="restricted", user_id="alice"
        )
        async with pool.connection() as conn:
            async with tenant_tx(conn, acme_restricted):
                async with conn.cursor() as cur:
                    await cur.execute("SELECT count(*) FROM chunks WHERE tenant_id = 'acme_corp'")
                    row = await cur.fetchone()
                    assert row is not None and row[0] >= 1

        # Re-acquire the exact same pooled connection (max_size=1) WITHOUT setting tenant_tx
        async with pool.connection() as reused_conn:
            async with reused_conn.cursor() as cur:
                await cur.execute("SELECT DISTINCT tenant_id, access_role FROM chunks")
                distinct_pairs = set(await cur.fetchall())
                assert distinct_pairs <= {("global_public", "public")}
    finally:
        await pool.close()


@pytest.mark.integration
@pytest.mark.security
async def test_app_reader_cannot_mutate_and_writer_upsert_is_idempotent(
    ensure_rls_fixture_rows: dict[str, str],
) -> None:
    """app_reader is read-only; duplicate document insertion inserts 0 rows."""
    del ensure_rls_fixture_rows
    cfg = Settings()

    async with await psycopg.AsyncConnection.connect(
        cfg.database_url.get_secret_value()
    ) as reader_conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with reader_conn.cursor() as cur:
                await cur.execute("DELETE FROM documents")

    # Duplicate content_sha256 for acme_corp must insert 0 docs and 0 chunks
    dup_sha = hashlib.sha256(
        f"{_TEST_PREFIX}acme_corp:public:Acme public supplier note fixture".encode()
    ).hexdigest()
    dup_record = DocumentRecord(
        doc_id=uuid.uuid4(),
        tenant_id="acme_corp",
        access_role="public",
        source_type="tenant_doc",
        source_uri="test://duplicate",
        title="Duplicate",
        event_date=None,
        country_iso2="DE",
        content_sha256=dup_sha,
        untrusted_text=False,
        is_adversarial=False,
        chunks=[TextChunk(chunk_index=0, text="Duplicate", token_count=1)],
    )
    async with await psycopg.AsyncConnection.connect(
        cfg.database_url_writer.get_secret_value()
    ) as writer_conn:
        await register_vector_async(writer_conn)
        counts = await upsert_documents_and_chunks(
            writer_conn,
            records=[dup_record],
            embeddings_by_chunk=[[0.01] * 384],
            embed_model="test-model",
            embed_version="v1",
        )
        assert counts.docs_inserted == 0
        assert counts.chunks_inserted == 0
        assert counts.docs_skipped_existing == 1

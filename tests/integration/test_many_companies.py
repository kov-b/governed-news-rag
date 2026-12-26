"""With many companies in one table a search must miss nothing of one's own, and stay quick.

docs/SCALING.md has the measurement with 500 companies. These tests keep what made the difference.
"""

from __future__ import annotations

import hashlib
import math
import uuid
from collections.abc import AsyncIterator

import psycopg
import pytest
import pytest_asyncio

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.retrieval.dense import dense_retrieve

pytestmark = [pytest.mark.integration, pytest.mark.security]
CROWD, OWN = 400, 5


def _near(step: int) -> list[float]:
    """A direction a little off the first axis: the higher the step, the further away."""
    angle = 0.0005 * step
    return [math.cos(angle), math.sin(angle)] + [0.0] * 382


def _document(name: str, tenant: str, steps: range) -> DocumentRecord:
    return DocumentRecord(
        doc_id=uuid.uuid5(uuid.NAMESPACE_URL, f"many-companies/{name}"),
        tenant_id=tenant,
        access_role="public",
        source_type="tenant_doc",
        source_uri=f"test://many/{name}",
        title=name,
        event_date=None,
        country_iso2=None,
        content_sha256=hashlib.sha256(name.encode()).hexdigest(),
        untrusted_text=False,
        is_adversarial=False,
        chunks=[
            TextChunk(chunk_index=i, text=f"{name} {step}", token_count=3)
            for i, step in enumerate(steps)
        ],
    )


@pytest_asyncio.fixture
async def crowd() -> AsyncIterator[None]:
    """Another company's passages are all nearer to the question than one's own."""
    others = _document("the crowd", "beta_bank", range(CROWD))
    mine = _document("mine", "acme_corp", range(CROWD, CROWD + OWN))
    settings = Settings()
    records = [others, mine]
    writer = settings.database_url_writer.get_secret_value()
    async with await psycopg.AsyncConnection.connect(writer) as conn:
        await upsert_documents_and_chunks(
            conn,
            records=records,
            embeddings_by_chunk=[_near(step) for step in range(CROWD + OWN)],
            embed_model="test",
            embed_version="v1",
        )
    try:
        yield
    finally:
        maint = settings.database_url_maint.get_secret_value()
        async with await psycopg.AsyncConnection.connect(maint) as conn:
            ids = [r.doc_id for r in records]
            await conn.execute("DELETE FROM documents WHERE doc_id = ANY(%s)", (ids,))


async def test_a_crowd_of_nearer_neighbours_hides_nothing_of_ones_own(crowd: None) -> None:
    ctx = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u")
    url = Settings().database_url.get_secret_value()
    async with await psycopg.AsyncConnection.connect(url) as conn:
        # "off": a vector index looks once and gives up, as it does sooner or later in a big table
        found = await dense_retrieve(
            conn, query_embedding=_near(0), auth_ctx=ctx, top_k=OWN, iterative_scan="off"
        )
    assert [f.title for f in found] == ["mine"] * OWN
    assert [f.chunk_index for f in found] == list(range(OWN))  # the nearest first


async def test_a_search_by_words_uses_the_index_in_spite_of_row_security() -> None:
    """Without the leave in db/roles.sql the database reads all the news for every question."""
    ctx = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u")
    question = """
        EXPLAIN SELECT chunk_id FROM chunks
        WHERE tsv @@ websearch_to_tsquery('english', 'volcano') AND deleted_at IS NULL
          AND tenant_id = 'global_public' AND access_role = 'public'
    """
    async with await psycopg.AsyncConnection.connect(
        Settings().database_url.get_secret_value()
    ) as conn:
        async with tenant_tx(conn, ctx):
            await conn.execute("SET LOCAL enable_seqscan = off")
            plan = str(await (await conn.execute(question)).fetchall())
    assert "idx_chunks_news_words" in plan or "idx_chunks_tsv_gin" in plan, plan

"""The free lane reads the other pages of a file, and nobody else's (`steps/freely.py`, rule S2)."""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncIterator
from typing import Any

import psycopg
import pytest
import pytest_asyncio
from tests.integration.test_exact_lookup_db import _record

from gdelt_intel.agent.state import AgentDeps
from gdelt_intel.agent.steps import freely
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import upsert_documents_and_chunks

pytestmark = [pytest.mark.integration, pytest.mark.security]
OURS = _record(7101, "acme_corp", "analyst")
SECRET = _record(7102, "acme_corp", "restricted")
THEIRS = _record(7103, "beta_bank", "public")


def _three_pages(record: Any) -> Any:
    title = record.title
    pages = [TextChunk(chunk_index=n, text=f"{title} {n}", token_count=6) for n in range(3)]
    return dataclasses.replace(record, chunks=pages)


@pytest_asyncio.fixture
async def pools() -> AsyncIterator[DatabasePools]:
    settings = Settings()
    records = [_three_pages(r) for r in (OURS, SECRET, THEIRS)]
    writer = settings.database_url_writer.get_secret_value()
    async with await psycopg.AsyncConnection.connect(writer) as conn:
        await upsert_documents_and_chunks(
            conn,
            records=records,
            embeddings_by_chunk=[[1.0] + [0.0] * 383 for r in records for _ in r.chunks],
            embed_model="test",
            embed_version="v1",
        )
    opened = DatabasePools(settings)
    await opened.open()
    try:
        yield opened
    finally:
        await opened.close()
        maint = settings.database_url_maint.get_secret_value()
        async with await psycopg.AsyncConnection.connect(maint) as conn:
            await conn.execute(
                "DELETE FROM documents WHERE doc_id = ANY(%s)", ([r.doc_id for r in records],)
            )


@pytest.mark.parametrize(("role", "files"), [("public", 0), ("analyst", 1), ("restricted", 2)])
async def test_the_other_pages_come_only_of_what_this_person_may_read(
    pools: DatabasePools, role: Any, files: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(freely, "_FILES_IN_FULL", 3)  # all three at once, or one would hide another
    monkeypatch.setattr(freely, "_PAGES_AT_MOST", 12)
    deps = AgentDeps(
        auth_ctx=RequestAuthContext("acme_corp", role, "u"),
        mcp_client=None,
        settings=Settings(_env_file=None),
        pools=pools,
    )
    # as if a broken search had named all three files
    found = {
        f"page-{n}": {"doc_id": str(r.doc_id), "source_type": "tenant_doc"}
        for n, r in enumerate((THEIRS, SECRET, OURS))
    }
    given, pages = await freely._with_whole_files(deps, found, list(found), set())
    read = [deps.text_cache[cid] for cid in given if cid in deps.text_cache]
    assert len(read) == len(pages) == 3 * files
    assert not any(THEIRS.title in text for text in read)
    assert any(SECRET.title in text for text in read) is (role == "restricted")

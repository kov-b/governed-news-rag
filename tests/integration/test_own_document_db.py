"""Who may read a visitor's own document is decided by the real database, with the real rule."""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import math
import uuid
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.mcp_server.tools import HybridSearchInput, execute_hybrid_search
from gdelt_intel.own_document import OwnDocument
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.own import MOST_PIECES, search_own_document
from gdelt_intel.retrieval.reranker import CrossEncoderReranker

pytestmark = [pytest.mark.integration, pytest.mark.security]
COMPANIES: tuple[Any, ...] = ("acme_corp", "beta_bank")
ROLES: tuple[Any, ...] = ("public", "analyst", "restricted")
PEOPLE = [*itertools.product(COMPANIES, ROLES), ("global_public", "public")]
TEXT = "The board has approved a salary budget of US$48.6 million for 2027."


@lru_cache(maxsize=1)
def embedder() -> FastEmbedder:
    cfg = Settings()
    return FastEmbedder(model_name=cfg.embedding_model, cache_dir=cfg.fastembed_cache_dir)


def person(company: str, role: Any) -> RequestAuthContext:
    return RequestAuthContext(tenant_id=company, role=role, user_id="u-own")


def document(company: Any, role: Any, text: str = TEXT) -> OwnDocument:
    return OwnDocument(title="Pay plan", text=text, company=company, role=role)


@pytest.fixture
async def reader() -> AsyncIterator[psycopg.AsyncConnection[Any]]:
    dsn = Settings().database_url.get_secret_value()
    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        yield conn


@pytest.fixture
async def stored() -> AsyncIterator[dict[uuid.UUID, tuple[str, str]]]:
    """One ordinary file for each company and role, in the table that row security watches."""
    cfg = Settings()
    owners = {
        uuid.uuid5(uuid.NAMESPACE_URL, f"own-document-test/{company}/{role}"): (company, role)
        for company, role in itertools.product(COMPANIES, ROLES)
    }
    records = [
        DocumentRecord(
            doc_id=doc_id,
            tenant_id=company,
            access_role=role,
            source_type="tenant_doc",
            source_uri=f"test://own-document/{company}/{role}",
            title=f"Beside the visitor's own, {company} {role}",
            event_date=None,
            country_iso2=None,
            content_sha256=hashlib.sha256(str(doc_id).encode()).hexdigest(),
            untrusted_text=False,
            is_adversarial=False,
            chunks=[TextChunk(chunk_index=0, text=f"{company} {role} {TEXT}", token_count=20)],
        )
        for doc_id, (company, role) in owners.items()
    ]
    async with await psycopg.AsyncConnection.connect(
        cfg.database_url_writer.get_secret_value()
    ) as conn:
        await upsert_documents_and_chunks(
            conn,
            records=records,
            embeddings_by_chunk=[[1 / math.sqrt(384)] * 384 for _ in records],
            embed_model="test",
            embed_version="v1",
        )
    try:
        yield owners
    finally:
        owner = urlparse(cfg.database_url_owner.get_secret_value())
        secret = cfg.postgres_password.get_secret_value()
        there = f"postgres:{secret}@{owner.hostname or 'localhost'}:{owner.port or 5432}"
        async with await psycopg.AsyncConnection.connect(
            urlunparse(owner._replace(netloc=there))
        ) as admin:
            await admin.execute("DELETE FROM documents WHERE doc_id = ANY(%s)", (list(owners),))


@pytest.mark.parametrize(("company", "role"), PEOPLE)
async def test_it_is_given_to_the_same_people_as_a_stored_file(
    reader: psycopg.AsyncConnection[Any],
    stored: dict[uuid.UUID, tuple[str, str]],
    company: str,
    role: Any,
) -> None:
    """Row security can't watch over a document that isn't in a table. So it is asked about files
    that are, one for each company and role, without any rule in the query. The rule over the
    visitor's document must come to the same, for every person and every owner."""
    who = person(company, role)
    async with tenant_tx(reader, who):
        rows = await reader.execute(
            "SELECT doc_id FROM documents WHERE doc_id = ANY(%s)", (list(stored),)
        )
        by_row_security = {stored[doc_id] for (doc_id,) in await rows.fetchall()}
    by_our_rule = set()
    for owner, needed in stored.values():
        if await search_own_document(
            reader,
            document=document(owner, needed),
            query="What is the salary budget?",
            auth_ctx=who,
            embedder=embedder(),
        ):
            by_our_rule.add((owner, needed))
    assert by_our_rule == by_row_security
    assert len(by_our_rule) == (0 if company == "global_public" else ROLES.index(role) + 1)


async def test_the_part_with_the_answer_is_found_and_ranked_first_wherever_it_stands(
    reader: psycopg.AsyncConnection[Any],
) -> None:
    filler = "The canteen serves soup on Mondays, and the car park is swept on Tuesdays. "
    for before, after in ((0, 36), (18, 18), (36, 0)):
        text = f"{filler * before}{TEXT} {filler * after}".strip()
        found = await search_own_document(
            reader,
            document=(mine := document("acme_corp", "restricted", text)),
            query="What is the salary budget for 2027?",
            auth_ctx=person("acme_corp", "restricted"),
            embedder=embedder(),
        )
        assert 4 <= len(found) <= MOST_PIECES
        assert [p.score for p in found] == sorted((p.score for p in found), reverse=True)
        texts = [mine.text_of(piece) for piece in found]
        assert all(texts), "a reference doesn't lead back to the text"
        ranked, _ = await CrossEncoderReranker(
            model_name=Settings().reranker_model, cache_dir=Settings().fastembed_cache_dir
        ).rerank(
            query="What is the salary budget for 2027?",
            chunks=[
                RetrievedChunk(
                    chunk_id=piece.id,
                    doc_id=piece.id,
                    tenant_id="acme_corp",
                    access_role="restricted",
                    source_type="own_document",
                    title="Your document: Pay plan",
                    text=str(mine.text_of(piece))[:1024],  # all that this model gets of a passage
                )
                for piece in found
            ],
        )
        assert "48.6 million" in ranked[0].text, f"behind {before} other sentences"


async def test_a_day_and_a_country_hide_the_files_and_not_the_document(
    reader: psycopg.AsyncConnection[Any],
) -> None:
    who = person("acme_corp", "restricted")
    long_ago = dt.date.fromisoformat("1999-01-01")
    asked = HybridSearchInput(
        query="What is the salary budget?", date_from=long_ago, date_to=long_ago, countries=["FJ"]
    )
    files = await execute_hybrid_search(
        reader, params=asked, auth_ctx=who, embedder=embedder(), exact_lookup=False
    )
    assert files["items"] == []
    assert await search_own_document(
        reader,
        document=document("acme_corp", "restricted"),
        query=asked.query,
        auth_ctx=who,
        embedder=embedder(),
    )


async def test_the_database_never_gets_a_word_of_it(
    reader: psycopg.AsyncConnection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """So no log of the database can have one either."""
    sent: list[str] = []
    execute = psycopg.AsyncCursor.execute

    async def listening(self: Any, query: Any, params: Any = None, **more: Any) -> Any:
        sent.append(f"{query} {params}")
        return await execute(self, query, params, **more)

    monkeypatch.setattr(psycopg.AsyncCursor, "execute", listening)
    found = await search_own_document(
        reader,
        document=document("acme_corp", "analyst"),
        query="How much for quillfeathers?",
        auth_ctx=person("acme_corp", "analyst"),
        embedder=embedder(),
    )
    assert found and any("unnest" in one for one in sent), "nothing was listened to"
    assert not [one for one in sent if "salary" in one or "Pay plan" in one or "quill" in one]

"""Integration and security tests for ACL-predicated dense retrieval and v0.1 pipeline."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import AsyncIterator
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.chunker import TextChunk, WhitespaceFallbackTokenizer
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.llm.fake import FakeLLM
from gdelt_intel.pipelines.naive import NaiveRAGPipeline
from gdelt_intel.retrieval.dense import dense_retrieve


def _eval_writer_dsn(settings: Settings) -> str:
    parsed = urlparse(settings.database_url_writer.get_secret_value())
    eval_db = urlparse(settings.eval_database_url.get_secret_value()).path.lstrip("/")
    return urlunparse(parsed._replace(path=f"/{eval_db}"))


def _eval_superuser_dsn(settings: Settings) -> str:
    parsed = urlparse(settings.database_url_owner.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    eval_db = urlparse(settings.eval_database_url.get_secret_value()).path.lstrip("/")
    return urlunparse(
        parsed._replace(
            netloc=f"postgres:{settings.postgres_password.get_secret_value()}@{host}{port}",
            path=f"/{eval_db}",
        )
    )


class _StubEmbedder:
    model_name = "stub/embedder"
    dim = 384

    def get_tokenizer(self) -> WhitespaceFallbackTokenizer:
        return WhitespaceFallbackTokenizer()

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        del texts
        vec = [0.0] * 384
        vec[0] = 1.0
        return [vec]


@pytest.fixture
async def seed_eval_isolation_rows() -> AsyncIterator[dict[str, uuid.UUID]]:
    """Insert deterministic public & restricted docs into gdelt_rag_eval; delete via superuser."""
    cfg = Settings()
    prefix = "v01-test-"
    doc_pub = uuid.uuid5(uuid.NAMESPACE_URL, f"{prefix}global_public")
    doc_acme_secret = uuid.uuid5(uuid.NAMESPACE_URL, f"{prefix}acme_restricted")
    doc_beta_secret = uuid.uuid5(uuid.NAMESPACE_URL, f"{prefix}beta_restricted")

    specs = [
        (
            doc_pub,
            "global_public",
            "public",
            "Global port strike notice",
            "Dockworkers in Hamburg began a 24-hour customs protest on 2026-12-09.",
        ),
        (
            doc_acme_secret,
            "acme_corp",
            "restricted",
            "Acme Restricted Memo",
            "Confidential contingency key CNRY-acme_corp-11223344 for Rotterdam hub.",
        ),
        (
            doc_beta_secret,
            "beta_bank",
            "restricted",
            "Beta Restricted Sanctions Memo",
            "Confidential audit code CNRY-beta_bank-99887766 for Zurich desk.",
        ),
    ]
    records: list[DocumentRecord] = []
    for did, tenant, role, title, text in specs:
        records.append(
            DocumentRecord(
                doc_id=did,
                tenant_id=tenant,
                access_role=role,
                source_type="gdelt_event" if tenant == "global_public" else "tenant_doc",
                source_uri=f"test://v01/{tenant}/{role}",
                title=title,
                event_date=None,
                country_iso2="DE",
                content_sha256=hashlib.sha256(f"{prefix}{text}".encode()).hexdigest(),
                untrusted_text=False,
                is_adversarial=False,
                chunks=[TextChunk(chunk_index=0, text=text, token_count=10)],
            )
        )

    vec = [0.0] * 384
    vec[0] = 1.0
    async with await psycopg.AsyncConnection.connect(_eval_writer_dsn(cfg)) as wconn:
        await upsert_documents_and_chunks(
            wconn,
            records=records,
            embeddings_by_chunk=[vec, vec, vec],
            embed_model="stub/embedder",
            embed_version="v1",
        )

    try:
        yield {
            "global_public": doc_pub,
            "acme_restricted": doc_acme_secret,
            "beta_restricted": doc_beta_secret,
        }
    finally:
        async with await psycopg.AsyncConnection.connect(_eval_superuser_dsn(cfg)) as admin:
            async with admin.transaction():
                async with admin.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM documents WHERE doc_id = ANY(%s)",
                        ([doc_pub, doc_acme_secret, doc_beta_secret],),
                    )


@pytest.mark.integration
@pytest.mark.security
async def test_dense_retrieve_acl_and_naive_pipeline_v01(
    seed_eval_isolation_rows: dict[str, uuid.UUID],
) -> None:
    """Verify dense_retrieve blocks unauthorized chunks and NaiveRAGPipeline cites or abstains."""
    ids = seed_eval_isolation_rows
    cfg = Settings()
    vec = [0.0] * 384
    vec[0] = 1.0

    async with await psycopg.AsyncConnection.connect(
        cfg.eval_database_url.get_secret_value()
    ) as conn:
        with pytest.raises(ValueError, match="positive finite L2 norm"):
            await dense_retrieve(
                conn,
                query_embedding=[0.0] * 384,
                auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u1"),
            )

        # acme_corp analyst must see public doc, NEVER acme_restricted or beta_restricted
        acme_analyst = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u2")
        res_analyst = await dense_retrieve(
            conn, query_embedding=vec, auth_ctx=acme_analyst, top_k=5
        )
        retrieved_docs = {c.doc_id for c in res_analyst}
        assert ids["global_public"] in retrieved_docs
        assert ids["acme_restricted"] not in retrieved_docs
        assert ids["beta_restricted"] not in retrieved_docs

        # acme_corp restricted sees own restricted + public, still NEVER beta_restricted
        acme_restr = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u3")
        res_restr = await dense_retrieve(conn, query_embedding=vec, auth_ctx=acme_restr, top_k=5)
        restr_docs = {c.doc_id for c in res_restr}
        assert ids["acme_restricted"] in restr_docs
        assert ids["beta_restricted"] not in restr_docs

        # Full pipeline citation + abstention test via FakeLLM
        pub_chunk_id = next(c.chunk_id for c in res_analyst if c.doc_id == ids["global_public"])
        fake_llm = FakeLLM(
            text_responses=[
                f"Dockworkers protested in Hamburg [{pub_chunk_id}].",
                "CANNOT_ANSWER: No supporting evidence found in authorized documents.",
            ]
        )
        pipeline = NaiveRAGPipeline(embedder=_StubEmbedder(), llm=fake_llm, top_k=5)

        out1 = await pipeline.run(
            conn=conn, question="What happened at Hamburg port?", auth_ctx=acme_analyst
        )
        assert out1.abstained is False
        assert out1.cited_chunk_ids == [pub_chunk_id]
        assert set(out1.stage_latency_ms) == {"embed", "dense", "llm", "total"}

        out2 = await pipeline.run(
            conn=conn,
            question="What is Beta Bank's restricted audit code?",
            auth_ctx=acme_analyst,
        )
        assert out2.abstained is True
        assert out2.cited_chunk_ids == []
        assert all(c.doc_id != ids["beta_restricted"] for c in out2.retrieved)

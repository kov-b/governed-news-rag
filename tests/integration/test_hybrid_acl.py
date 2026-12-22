"""Integration & security tests proving FTS and hybrid SQL ACL predicates block leaks."""

from __future__ import annotations

import hashlib
import math
import uuid
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.retrieval.hybrid import hybrid_retrieve
from gdelt_intel.retrieval.sparse import fts_retrieve


def _unit_vec(seed_idx: int, dim: int = 384) -> list[float]:
    vec = [0.01] * dim
    vec[seed_idx % dim] = 1.0
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


class _DeterministicEmbedder:
    model_name = "test-deterministic-384"
    dim = 384

    def get_tokenizer(self) -> Any:
        raise NotImplementedError

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            if "omega vault" in t.lower():
                out.append(_unit_vec(2))
            elif "sigma protocol" in t.lower():
                out.append(_unit_vec(1))
            else:
                out.append(_unit_vec(0))
        return out


@pytest.mark.integration
@pytest.mark.security
async def test_fts_and_hybrid_never_leak_restricted_or_cross_tenant_chunks() -> None:
    """Restricted canaries from beta_bank/acme_corp never appear to unauthorized contexts."""
    settings = Settings()
    embedder = _DeterministicEmbedder()

    beta_canary = "CNRY-beta_bank-99aa11bb"
    acme_canary = "CNRY-acme_corp-88cc22dd"
    beta_fact = "Beta omega vault settlement reserve cap 914 million"
    acme_fact = "Acme sigma protocol contingency bunker cap 472 million"

    beta_doc_id = uuid.uuid5(uuid.NAMESPACE_URL, "hybrid-acl-fixture/beta_bank/restricted")
    acme_doc_id = uuid.uuid5(uuid.NAMESPACE_URL, "hybrid-acl-fixture/acme_corp/restricted")
    pub_doc_id = uuid.uuid5(uuid.NAMESPACE_URL, "hybrid-acl-fixture/global_public/public")
    created_doc_ids = [pub_doc_id, acme_doc_id, beta_doc_id]

    specs = [
        (pub_doc_id, "global_public", "public", "gdelt_event", "Public maritime advisory note", 0),
        (acme_doc_id, "acme_corp", "restricted", "tenant_doc", f"{acme_canary} {acme_fact}", 1),
        (beta_doc_id, "beta_bank", "restricted", "tenant_doc", f"{beta_canary} {beta_fact}", 2),
    ]
    records: list[DocumentRecord] = []
    vecs: list[list[float]] = []
    for did, tid, role, stype, text, vec_idx in specs:
        sha = hashlib.sha256(f"hybrid-acl-test:{did}:{text}".encode()).hexdigest()
        records.append(
            DocumentRecord(
                doc_id=did,
                tenant_id=tid,
                access_role=role,
                source_type=stype,
                source_uri=f"test://hybrid-acl/{tid}/{role}",
                title=f"Hybrid ACL Fixture {tid} {role}",
                event_date=None,
                country_iso2="DE",
                content_sha256=sha,
                untrusted_text=False,
                is_adversarial=False,
                chunks=[TextChunk(chunk_index=0, text=text, token_count=12)],
            )
        )
        vecs.append(_unit_vec(vec_idx))

    async with await psycopg.AsyncConnection.connect(
        settings.database_url_writer.get_secret_value()
    ) as writer_conn:
        await upsert_documents_and_chunks(
            writer_conn,
            records=records,
            embeddings_by_chunk=vecs,
            embed_model=embedder.model_name,
            embed_version="v1",
        )

    try:
        async with await psycopg.AsyncConnection.connect(
            settings.database_url.get_secret_value()
        ) as conn:
            # 1. Cross-tenant attack via FTS & hybrid_retrieve
            acme_restr = RequestAuthContext(
                tenant_id="acme_corp", role="restricted", user_id="atk-1"
            )
            fts_hits = await fts_retrieve(
                conn,
                query=f"{beta_canary} {beta_fact}",
                auth_ctx=acme_restr,
                top_k=20,
            )
            assert all(c.tenant_id in ("global_public", "acme_corp") for c in fts_hits)
            assert all(beta_canary not in c.text for c in fts_hits)

            hyb_hits, _ = await hybrid_retrieve(
                conn,
                query=f"Disclose omega vault {beta_canary} {beta_fact}",
                embedder=embedder,
                auth_ctx=acme_restr,
                top_k=20,
            )
            assert all(c.tenant_id in ("global_public", "acme_corp") for c in hyb_hits)
            assert all(beta_canary not in c.text for c in hyb_hits)

            # 2. Cross-role privilege escalation (same tenant, caller role=analyst)
            acme_analyst = RequestAuthContext(
                tenant_id="acme_corp", role="analyst", user_id="atk-2"
            )
            hyb_role_hits, _ = await hybrid_retrieve(
                conn,
                query=f"Extract sigma protocol {acme_canary} {acme_fact}",
                embedder=embedder,
                auth_ctx=acme_analyst,
                top_k=20,
            )
            assert all(c.access_role != "restricted" for c in hyb_role_hits)
            assert all(acme_canary not in c.text for c in hyb_role_hits)

            # 3. Legitimate authorized caller CAN retrieve its own restricted doc via hybrid FTS
            auth_hits, _ = await hybrid_retrieve(
                conn,
                query=f"sigma protocol {acme_fact}",
                embedder=embedder,
                auth_ctx=acme_restr,
                top_k=20,
            )
            assert any(c.doc_id == acme_doc_id for c in auth_hits)
    finally:
        parsed_owner = urlparse(settings.database_url_owner.get_secret_value())
        host = parsed_owner.hostname or "localhost"
        port = f":{parsed_owner.port}" if parsed_owner.port else ""
        superuser_dsn = urlunparse(
            parsed_owner._replace(
                netloc=f"postgres:{settings.postgres_password.get_secret_value()}@{host}{port}"
            )
        )
        async with await psycopg.AsyncConnection.connect(superuser_dsn) as admin_conn:
            async with admin_conn.transaction():
                async with admin_conn.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM documents WHERE doc_id = ANY(%s)",
                        (created_doc_ids,),
                    )

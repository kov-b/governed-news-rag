"""Idempotently load committed tenant_docs and CI GDELT fixture into a target database."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
from pgvector.psycopg import register_vector_async

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.loaders import upsert_documents_and_chunks
from gdelt_intel.ingestion.tenant_docs import load_tenant_document_records


def _rewrite_db(dsn: str, db_name: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{db_name}"))


async def _load_fixture_async(
    *,
    writer_dsn: str,
    tenant_dir: Path,
    fixture_data: dict[str, Any],
    settings: Settings,
) -> tuple[int, int]:
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    chunker = TokenChunker(embedder.get_tokenizer())

    tenant_records = load_tenant_document_records(tenant_dir, chunker)
    tenant_texts = [ch.text for rec in tenant_records for ch in rec.chunks]
    tenant_vecs = await embedder.embed_texts(tenant_texts) if tenant_texts else []

    gdelt_docs = list(fixture_data.get("documents") or [])
    gdelt_chunk_texts = [ch["text"] for doc in gdelt_docs for ch in doc["chunks"]]
    gdelt_vecs = await embedder.embed_texts(gdelt_chunk_texts) if gdelt_chunk_texts else []

    async with await psycopg.AsyncConnection.connect(writer_dsn) as conn:
        await upsert_documents_and_chunks(
            conn,
            records=tenant_records,
            embeddings_by_chunk=tenant_vecs,
            embed_model=settings.embedding_model,
            embed_version="v1",
        )

        await register_vector_async(conn)
        gdelt_loaded = 0
        vec_idx = 0
        async with conn.transaction():
            async with conn.cursor() as cur:
                for doc in gdelt_docs:
                    doc_uuid = uuid.UUID(doc["doc_id"])
                    ev_date = (
                        dt.date.fromisoformat(doc["event_date"]) if doc.get("event_date") else None
                    )
                    await cur.execute(
                        """
                        INSERT INTO documents (
                            doc_id, tenant_id, access_role, source_type,
                            source_uri, title, event_date, country_iso2,
                            content_sha256, untrusted_text, is_adversarial
                        ) VALUES (
                            %s, %s, %s, %s,
                            %s, %s, %s, %s,
                            %s, %s, %s
                        )
                        ON CONFLICT (doc_id) DO NOTHING
                        """,
                        (
                            doc_uuid,
                            doc["tenant_id"],
                            doc["access_role"],
                            doc["source_type"],
                            doc["source_uri"],
                            doc["title"],
                            ev_date,
                            doc.get("country_iso2"),
                            doc["content_sha256"],
                            bool(doc.get("untrusted_text", False)),
                            bool(doc.get("is_adversarial", False)),
                        ),
                    )
                    for ch in doc["chunks"]:
                        vec = gdelt_vecs[vec_idx]
                        vec_idx += 1
                        await cur.execute(
                            """
                            INSERT INTO chunks (
                                chunk_id, doc_id, tenant_id, access_role,
                                event_date, country_iso2, source_type, title,
                                chunk_index, text, token_count,
                                embedding, embed_model, embed_version
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s,
                                %s::vector, %s, %s
                            )
                            ON CONFLICT (chunk_id) DO NOTHING
                            """,
                            (
                                uuid.UUID(ch["chunk_id"]),
                                doc_uuid,
                                doc["tenant_id"],
                                doc["access_role"],
                                ev_date,
                                doc.get("country_iso2"),
                                doc["source_type"],
                                doc["title"],
                                int(ch["chunk_index"]),
                                ch["text"],
                                int(ch["token_count"]),
                                vec,
                                settings.embedding_model,
                                "v1",
                            ),
                        )
                        gdelt_loaded += cur.rowcount or 0

    return len(tenant_records), gdelt_loaded


def main() -> int:
    parser = argparse.ArgumentParser(description="Load CI fixture snapshot into Postgres.")
    parser.add_argument("--database-name", default="gdelt_rag_eval")
    parser.add_argument("--tenant-dir", type=Path, default=Path("data/tenant_docs"))
    parser.add_argument(
        "--fixture-path", type=Path, default=Path("data/ci_fixture/gdelt_smoke_fixture.json")
    )
    args = parser.parse_args()

    cfg = Settings()
    writer_dsn = _rewrite_db(cfg.database_url_writer.get_secret_value(), args.database_name)
    fixture_data = json.loads(args.fixture_path.read_text(encoding="utf-8"))
    n_tenants, n_gdelt = asyncio.run(
        _load_fixture_async(
            writer_dsn=writer_dsn,
            tenant_dir=args.tenant_dir,
            fixture_data=fixture_data,
            settings=cfg,
        )
    )
    print(
        f"Loaded CI fixture into {args.database_name}: "
        f"tenant_docs={n_tenants}, gdelt_chunks_new={n_gdelt}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

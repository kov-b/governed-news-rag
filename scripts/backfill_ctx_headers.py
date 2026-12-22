"""Backfill contextual chunk headers and contextual embeddings on chunks (§P3.4 Arm B)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
from pgvector.psycopg import register_vector

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.reference import ReferenceTables, load_reference_tables


def build_ctx_header(
    *,
    source_type: str,
    title: str,
    event_date: dt.date | None,
    country_iso2: str | None,
    refs: ReferenceTables,
) -> str:
    """Build a deterministic contextual header for a document chunk."""
    source_label = "GDELT Event Record" if source_type == "gdelt_event" else "Tenant Document"
    date_part = event_date.isoformat() if event_date is not None else "undated"
    iso2_clean = country_iso2.strip().upper() if country_iso2 else ""
    country_name = refs.country_name(iso2_clean) if iso2_clean else None
    if country_name and iso2_clean:
        country_part = f"{country_name} ({iso2_clean})"
    elif iso2_clean:
        country_part = iso2_clean
    else:
        country_part = "global"
    title_part = title.strip() or "untitled"
    return f"[{source_label} | date={date_part} | country={country_part} | title={title_part}]"


def _superuser_dsn(base_dsn: str, superuser_password: str, db_override: str | None = None) -> str:
    parsed = urlparse(base_dsn)
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = db_override or parsed.path.lstrip("/") or "gdelt_rag_live"
    return urlunparse(
        parsed._replace(
            netloc=f"postgres:{superuser_password}@{host}{port}",
            path=f"/{db_name}",
        )
    )


_SELECT_UNPOPULATED_SQL = """
    SELECT chunk_id, source_type, title, event_date, country_iso2, text
    FROM chunks
    WHERE deleted_at IS NULL AND embedding_ctx IS NULL
    ORDER BY chunk_id
"""

_SELECT_ALL_ACTIVE_SQL = """
    SELECT chunk_id, source_type, title, event_date, country_iso2, text
    FROM chunks
    WHERE deleted_at IS NULL
    ORDER BY chunk_id
"""


def backfill_database(
    conninfo: str,
    *,
    embedder: FastEmbedder,
    refs: ReferenceTables,
    batch_size: int = 128,
    force: bool = False,
) -> dict[str, Any]:
    """Populate `ctx_header` and `embedding_ctx` (bypassing FORCE RLS via superuser)."""
    started = time.perf_counter()
    select_sql = _SELECT_ALL_ACTIVE_SQL if force else _SELECT_UNPOPULATED_SQL
    total_updated = 0

    with psycopg.connect(conninfo, autocommit=False) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute(select_sql)
            rows = cur.fetchall()

        for offset in range(0, len(rows), batch_size):
            batch = rows[offset : offset + batch_size]
            headers = [
                build_ctx_header(
                    source_type=str(r[1]),
                    title=str(r[2] or ""),
                    event_date=r[3],
                    country_iso2=r[4],
                    refs=refs,
                )
                for r in batch
            ]
            texts_to_embed = [f"{hdr}\n{r[5]!s}" for hdr, r in zip(headers, batch, strict=True)]
            vectors = asyncio.run(embedder.embed_texts(texts_to_embed))

            with conn.cursor() as cur:
                cur.executemany(
                    """
                    UPDATE chunks
                    SET ctx_header = %s,
                        embedding_ctx = %s::vector
                    WHERE chunk_id = %s
                    """,
                    [(hdr, vec, r[0]) for hdr, vec, r in zip(headers, vectors, batch, strict=True)],
                )
            conn.commit()
            total_updated += len(batch)

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*), COUNT(embedding_ctx)
                FROM chunks
                WHERE deleted_at IS NULL
                """
            )
            count_row = cur.fetchone()
            total_active = int(count_row[0]) if count_row else 0
            populated = int(count_row[1]) if count_row else 0
        conn.commit()

        # Reindex HNSW and GIN contextual indexes cleanly outside a multi-statement txn.
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("REINDEX INDEX idx_chunks_embedding_ctx_hnsw")
            cur.execute("REINDEX INDEX idx_chunks_tsv_ctx_gin")
            cur.execute(
                """
                SELECT
                    pg_total_relation_size('chunks'),
                    pg_table_size('chunks'),
                    pg_relation_size('idx_chunks_embedding_hnsw'),
                    pg_relation_size('idx_chunks_embedding_ctx_hnsw'),
                    pg_relation_size('idx_chunks_tsv_gin'),
                    pg_relation_size('idx_chunks_tsv_ctx_gin')
                """
            )
            sz_row = cur.fetchone()
            storage_bytes = (
                {
                    "chunks_total_bytes": int(sz_row[0]),
                    "chunks_table_bytes": int(sz_row[1]),
                    "idx_chunks_embedding_hnsw_bytes": int(sz_row[2]),
                    "idx_chunks_embedding_ctx_hnsw_bytes": int(sz_row[3]),
                    "idx_chunks_tsv_gin_bytes": int(sz_row[4]),
                    "idx_chunks_tsv_ctx_gin_bytes": int(sz_row[5]),
                    "contextual_overhead_bytes": int(sz_row[3]) + int(sz_row[5]),
                }
                if sz_row
                else {}
            )

    elapsed = round(time.perf_counter() - started, 3)
    return {
        "updated_rows": total_updated,
        "total_active_chunks": total_active,
        "populated_embedding_ctx": populated,
        "elapsed_sec": elapsed,
        "storage_bytes": storage_bytes,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill contextual chunk headers & vectors.")
    parser.add_argument("--target", choices=["live", "eval", "both"], default="both")
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("reports/retrieval/phase3_ctx_backfill.json"),
    )
    args = parser.parse_args(argv)

    settings = Settings()
    refs = load_reference_tables()
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    su_pw = settings.postgres_password.get_secret_value()
    owner_dsn = settings.database_url_owner.get_secret_value()
    eval_path = urlparse(settings.eval_database_url.get_secret_value()).path.lstrip("/")
    eval_db = eval_path or "gdelt_rag_eval"

    targets: list[tuple[str, str]] = []
    if args.target in ("live", "both"):
        targets.append(("live", _superuser_dsn(owner_dsn, su_pw)))
    if args.target in ("eval", "both"):
        targets.append(("eval", _superuser_dsn(owner_dsn, su_pw, db_override=eval_db)))

    results: dict[str, Any] = {}
    for label, dsn in targets:
        print(f"[backfill_ctx] starting target={label} ...", flush=True)
        res = backfill_database(
            dsn,
            embedder=embedder,
            refs=refs,
            batch_size=args.batch_size,
            force=args.force,
        )
        results[label] = res
        print(f"[backfill_ctx] target={label} -> {json.dumps(res)}", flush=True)

    payload = {
        "schema_version": "1.0",
        "kind": "env_snapshot",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "embed_model": settings.embedding_model,
        "targets": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

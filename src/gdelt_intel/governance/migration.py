"""Zero-downtime embedding-model migration helpers (`v1` 384-d -> `v2` 768-d, §P7.6)."""

from __future__ import annotations

import sys
import time
from typing import Any

import psycopg
from pgvector.psycopg import register_vector_async

from gdelt_intel.ingestion.embedder import EmbedderProtocol


async def backfill_embeddings_v2(
    conn: psycopg.AsyncConnection[Any],
    *,
    embedder_v2: EmbedderProtocol,
    batch_size: int = 32,
    only_missing: bool = True,
) -> dict[str, Any]:
    """Backfill `chunks.embedding_v2` in length-sorted batches and report throughput."""
    await register_vector_async(conn)
    t0 = time.perf_counter()

    where_sql = "WHERE embedding_v2 IS NULL" if only_missing else ""
    async with conn.cursor() as cur:
        await cur.execute(
            f"SELECT chunk_id, text FROM chunks {where_sql} "  # noqa: S608
            "ORDER BY length(text) ASC, chunk_id ASC"
        )
        rows = await cur.fetchall()
    # Commit read snapshot so each batch transaction below commits at top level cleanly.
    await conn.commit()

    total = len(rows)
    updated = 0
    total_batches = (total + batch_size - 1) // batch_size
    for batch_idx, start in enumerate(range(0, total, batch_size), start=1):
        batch = rows[start : start + batch_size]
        texts = [str(r[1]) for r in batch]
        vecs = await embedder_v2.embed_texts(texts)

        async with conn.transaction():
            async with conn.cursor() as cur:
                for (chunk_id, _text), vec in zip(batch, vecs, strict=True):
                    await cur.execute(
                        """
                        UPDATE chunks
                        SET embedding_v2 = %s,
                            embed_model_v2 = %s
                        WHERE chunk_id = %s
                        """,
                        (vec, embedder_v2.model_name, chunk_id),
                    )
                    updated += cur.rowcount or 0
        if batch_idx % 10 == 0 or batch_idx == total_batches:
            print(
                f"[backfill_v2] batch {batch_idx}/{total_batches} ({updated}/{total})",
                file=sys.stderr,
                flush=True,
            )

    elapsed_sec = max(1e-6, time.perf_counter() - t0)
    return {
        "target_model": embedder_v2.model_name,
        "target_dim": embedder_v2.dim,
        "chunks_scanned": total,
        "chunks_backfilled": updated,
        "elapsed_sec": round(elapsed_sec, 3),
        "throughput_chunks_per_sec": round(updated / elapsed_sec, 2),
    }

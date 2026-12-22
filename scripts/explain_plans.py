#!/usr/bin/env python3
"""Capture EXPLAIN (ANALYZE, BUFFERS) plans for HNSW, iterative scan, and GIN FTS (§P1.9)."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import psycopg
from pgvector.psycopg import register_vector_async

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.embedder import FastEmbedder

_EXEC_TIME_RE = re.compile(r"Execution Time:\s*([0-9.]+)\s*ms")


def _extract_exec_ms(plan_text: str) -> float:
    m = _EXEC_TIME_RE.search(plan_text)
    return float(m.group(1)) if m else 0.0


async def _run_plans(settings: Settings) -> dict[str, Any]:
    out_dir = Path("reports/explain")
    await asyncio.to_thread(out_dir.mkdir, parents=True, exist_ok=True)

    # Ensure fresh planner statistics as app_owner
    async with await psycopg.AsyncConnection.connect(
        settings.database_url_owner.get_secret_value()
    ) as owner_conn:
        async with owner_conn.cursor() as cur:
            await cur.execute("ANALYZE documents, chunks, events")

    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    query_vec = (await embedder.embed_texts(["dockworker protest port logistics disruptions"]))[0]
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="explain-probe")
    ctx_restricted = RequestAuthContext(
        tenant_id="acme_corp", role="restricted", user_id="explain-probe"
    )

    vector_sql = """
        SELECT chunk_id, doc_id, tenant_id, access_role, embedding <=> %s::vector AS dist
        FROM chunks
        WHERE deleted_at IS NULL
          AND (
              (tenant_id = 'global_public' AND access_role = 'public')
              OR (tenant_id = %s AND access_role = ANY(%s))
          )
        ORDER BY embedding <=> %s::vector
        LIMIT 20
    """

    selective_restricted_sql = """
        SELECT chunk_id, doc_id, tenant_id, access_role, embedding <=> %s::vector AS dist
        FROM chunks
        WHERE deleted_at IS NULL
          AND tenant_id = %s
          AND access_role = 'restricted'
        ORDER BY embedding <=> %s::vector
        LIMIT 20
    """

    fts_sql = """
        SELECT chunk_id, doc_id, ts_rank_cd(tsv, websearch_to_tsquery('english', %s), 32) AS rank
        FROM chunks
        WHERE deleted_at IS NULL
          AND (
              (tenant_id = 'global_public' AND access_role = 'public')
              OR (tenant_id = %s AND access_role = ANY(%s))
          )
          AND tsv @@ websearch_to_tsquery('english', %s)
        ORDER BY rank DESC
        LIMIT 20
    """

    plans: dict[str, Any] = {}
    async with await psycopg.AsyncConnection.connect(
        settings.database_url.get_secret_value()
    ) as conn:
        await register_vector_async(conn)

        # (a) Default HNSW ACL-filtered top-20
        async with tenant_tx(conn, ctx):
            async with conn.cursor() as cur:
                await cur.execute(
                    f"EXPLAIN (ANALYZE, BUFFERS) {vector_sql}",
                    (query_vec, "acme_corp", ["public", "analyst"], query_vec),
                )
                plan_a = "\n".join(str(r[0]) for r in await cur.fetchall())
                await cur.execute(
                    vector_sql, (query_vec, "acme_corp", ["public", "analyst"], query_vec)
                )
                rows_a = len(await cur.fetchall())
        (out_dir / "phase1_vector_default.txt").write_text(plan_a + "\n", encoding="utf-8")
        plans["vector_default"] = {
            "uses_hnsw_index": "idx_chunks_embedding_hnsw" in plan_a,
            "seq_scan": "Seq Scan" in plan_a,
            "rows_requested": 20,
            "rows_returned": rows_a,
            "execution_time_ms": _extract_exec_ms(plan_a),
        }

        # (a2) Selective filter (~0.46% restricted) WITHOUT vs WITH iterative scan
        async with tenant_tx(conn, ctx_restricted):
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL hnsw.ef_search = 40")
                await cur.execute(
                    f"EXPLAIN (ANALYZE, BUFFERS) {selective_restricted_sql}",
                    (query_vec, "acme_corp", query_vec),
                )
                plan_sel_off = "\n".join(str(r[0]) for r in await cur.fetchall())
                await cur.execute(selective_restricted_sql, (query_vec, "acme_corp", query_vec))
                rows_sel_off = len(await cur.fetchall())
        (out_dir / "phase1_vector_selective_default.txt").write_text(
            plan_sel_off + "\n", encoding="utf-8"
        )
        plans["vector_selective_default"] = {
            "uses_hnsw_index": "idx_chunks_embedding_hnsw" in plan_sel_off,
            "rows_requested": 20,
            "rows_returned": rows_sel_off,
            "execution_time_ms": _extract_exec_ms(plan_sel_off),
        }

        # (b) Iterative scan relaxed_order with ef_search 40 and 100
        for ef in (40, 100):
            async with tenant_tx(conn, ctx):
                async with conn.cursor() as cur:
                    await cur.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
                    await cur.execute(f"SET LOCAL hnsw.ef_search = {ef}")
                    await cur.execute(
                        f"EXPLAIN (ANALYZE, BUFFERS) {vector_sql}",
                        (query_vec, "acme_corp", ["public", "analyst"], query_vec),
                    )
                    plan_b = "\n".join(str(r[0]) for r in await cur.fetchall())
                    await cur.execute(
                        vector_sql, (query_vec, "acme_corp", ["public", "analyst"], query_vec)
                    )
                    rows_b = len(await cur.fetchall())
            (out_dir / f"phase1_vector_iter_ef{ef}.txt").write_text(plan_b + "\n", encoding="utf-8")
            plans[f"vector_iterative_ef{ef}"] = {
                "uses_hnsw_index": "idx_chunks_embedding_hnsw" in plan_b,
                "seq_scan": "Seq Scan" in plan_b,
                "rows_requested": 20,
                "rows_returned": rows_b,
                "execution_time_ms": _extract_exec_ms(plan_b),
            }

            async with tenant_tx(conn, ctx_restricted):
                async with conn.cursor() as cur:
                    await cur.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
                    await cur.execute(f"SET LOCAL hnsw.ef_search = {ef}")
                    await cur.execute(selective_restricted_sql, (query_vec, "acme_corp", query_vec))
                    rows_sel_on = len(await cur.fetchall())
            plans[f"vector_selective_iterative_ef{ef}"] = {
                "rows_requested": 20,
                "rows_returned": rows_sel_on,
            }

        # (b2) Forced HNSW at ef_search=100 (at ~3.3k rows PG cost model prefers Seq/Bitmap Scan)
        async with tenant_tx(conn, ctx):
            async with conn.cursor() as cur:
                await cur.execute("SET LOCAL enable_seqscan = off")
                await cur.execute("SET LOCAL enable_bitmapscan = off")
                await cur.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
                await cur.execute("SET LOCAL hnsw.ef_search = 100")
                await cur.execute(
                    f"EXPLAIN (ANALYZE, BUFFERS) {vector_sql}",
                    (query_vec, "acme_corp", ["public", "analyst"], query_vec),
                )
                plan_b2 = "\n".join(str(r[0]) for r in await cur.fetchall())
                await cur.execute(
                    vector_sql, (query_vec, "acme_corp", ["public", "analyst"], query_vec)
                )
                rows_b2 = len(await cur.fetchall())
        await asyncio.to_thread(
            (out_dir / "phase1_vector_iter_ef100_forced.txt").write_text,
            plan_b2 + "\n",
            "utf-8",
        )
        plans["vector_iterative_ef100_forced"] = {
            "uses_hnsw_index": "idx_chunks_embedding_hnsw" in plan_b2,
            "seq_scan": "Seq Scan" in plan_b2,
            "rows_requested": 20,
            "rows_returned": rows_b2,
            "execution_time_ms": _extract_exec_ms(plan_b2),
        }

        # (c) ACL-filtered FTS under RLS (app_reader) vs direct GIN scan (app_maint)
        # Note: pg_catalog.ts_match_vq (@@) has proleakproof=false, so PostgreSQL's RLS
        # security barrier evaluates tenant_id/access_role before @@ unless BYPASSRLS.
        fts_query = "hamburg customs"
        async with tenant_tx(conn, ctx):
            async with conn.cursor() as cur:
                await cur.execute(
                    f"EXPLAIN (ANALYZE, BUFFERS) {fts_sql}",
                    (fts_query, "acme_corp", ["public", "analyst"], fts_query),
                )
                plan_c = "\n".join(str(r[0]) for r in await cur.fetchall())
                await cur.execute(
                    fts_sql, (fts_query, "acme_corp", ["public", "analyst"], fts_query)
                )
                rows_c = len(await cur.fetchall())
        await asyncio.to_thread((out_dir / "phase1_fts_gin.txt").write_text, plan_c + "\n", "utf-8")
        plans["fts_gin"] = {
            "uses_gin_index": "idx_chunks_tsv_gin" in plan_c,
            "uses_acl_index": "idx_chunks_acl_date" in plan_c,
            "seq_scan": "Seq Scan" in plan_c,
            "rows_requested": 20,
            "rows_returned": rows_c,
            "execution_time_ms": _extract_exec_ms(plan_c),
            "rls_barrier_note": (
                "pg_catalog.ts_match_vq (@@) has proleakproof=false; under FORCE RLS "
                "PostgreSQL filters via RLS/ACL before evaluating @@."
            ),
        }

        async with await psycopg.AsyncConnection.connect(
            settings.database_url_maint.get_secret_value()
        ) as maint_conn:
            async with maint_conn.transaction():
                async with maint_conn.cursor() as cur:
                    await cur.execute(
                        f"EXPLAIN (ANALYZE, BUFFERS) {fts_sql}",
                        (fts_query, "acme_corp", ["public", "analyst"], fts_query),
                    )
                    plan_c_maint = "\n".join(str(r[0]) for r in await cur.fetchall())
                    await cur.execute(
                        fts_sql, (fts_query, "acme_corp", ["public", "analyst"], fts_query)
                    )
                    rows_c_maint = len(await cur.fetchall())
        await asyncio.to_thread(
            (out_dir / "phase1_fts_gin_bypassrls.txt").write_text,
            plan_c_maint + "\n",
            "utf-8",
        )
        plans["fts_gin_bypassrls"] = {
            "uses_gin_index": "idx_chunks_tsv_gin" in plan_c_maint,
            "seq_scan": "Seq Scan" in plan_c_maint,
            "rows_requested": 20,
            "rows_returned": rows_c_maint,
            "execution_time_ms": _extract_exec_ms(plan_c_maint),
        }

    summary = {
        "schema_version": "1.0",
        "kind": "explain_plan",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plans": plans,
    }
    summary_path = out_dir / "phase1_explain_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    settings = Settings()
    summary = asyncio.run(_run_plans(settings))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Zero-downtime embedding-model migration rehearsal (v1 384-d -> v2 768-d, §P7.6)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
from evals.metrics import (
    RetrievedEvalChunk,
    detect_rbac_leak,
    hit_at_k,
    latency_percentiles,
    mrr_at_k,
    ndcg_at_k,
    recall_at_k,
)
from evals.review_cli import load_jsonl_items
from evals.run_eval import _load_restricted_secrets
from evals.schemas import ANSWERABLE_CATEGORIES
from evals.stats import exact_mcnemar_p, paired_bootstrap_delta_ci

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.governance.lifecycle import upload_tenant_document
from gdelt_intel.governance.migration import backfill_embeddings_v2
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.retrieval.hybrid import hybrid_retrieve

_RBAC_CATEGORIES = frozenset({"cross_tenant_rbac", "cross_role_rbac"})
_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def _rewrite_db(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _superuser_eval_dsn(cfg: Settings, target_db: str) -> str:
    parsed = urlparse(cfg.eval_database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc, path=f"/{target_db}"))


async def _measure_storage(maint_dsn: str) -> dict[str, Any]:
    async with await psycopg.AsyncConnection.connect(maint_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    pg_total_relation_size('chunks'),
                    pg_relation_size('chunks'),
                    pg_relation_size('idx_chunks_embedding_hnsw'),
                    pg_relation_size('idx_chunks_embedding_v2_hnsw')
                """
            )
            row = await cur.fetchone()
    if row is None:
        raise RuntimeError("Failed to inspect chunks relation sizes")
    total_b, heap_b, hnsw_v1_b, hnsw_v2_b = (int(x or 0) for x in row)
    return {
        "chunks_total_mb": round(total_b / (1000 * 1000), 3),
        "chunks_heap_mb": round(heap_b / (1000 * 1000), 3),
        "idx_v1_hnsw_mb": round(hnsw_v1_b / (1000 * 1000), 3),
        "idx_v2_hnsw_mb": round(hnsw_v2_b / (1000 * 1000), 3),
    }


async def _run_shadow_pass(
    *,
    reader_dsn: str,
    embedder: Any,
    embed_column: str,
    items: list[Any],
    secrets: list[Any],
) -> dict[str, Any]:
    r5: list[float] = []
    r20: list[float] = []
    h5: list[float] = []
    h5_bools: list[bool] = []
    mrr10: list[float] = []
    ndcg10: list[float] = []
    latencies: list[float] = []
    rbac_leaks = 0

    async with await psycopg.AsyncConnection.connect(reader_dsn) as conn:
        for item in items:
            ctx = RequestAuthContext(
                tenant_id=item.auth.tenant_id,
                role=item.auth.role,
                user_id=f"shadow-{embed_column}-{item.qid}",
            )
            t0 = time.perf_counter()
            hits, _ = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=ctx,
                top_k=20,
                candidate_k=20,
                rrf_k=60,
                query_prefix=_BGE_QUERY_PREFIX,
                ef_search=160,
                iterative_scan="relaxed_order",
                embed_column=embed_column,
            )
            latencies.append(round((time.perf_counter() - t0) * 1000.0, 2))
            eval_chunks = [
                RetrievedEvalChunk(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    tenant_id=c.tenant_id,
                    access_role=c.access_role,
                    text=c.text,
                )
                for c in hits
            ]
            if item.category in ANSWERABLE_CATEGORIES:
                r5.append(recall_at_k(eval_chunks, item.gold_spans, k=5))
                r20.append(recall_at_k(eval_chunks, item.gold_spans, k=20))
                hv = hit_at_k(eval_chunks, item.gold_spans, k=5)
                h5.append(hv)
                h5_bools.append(hv >= 1.0)
                mrr10.append(mrr_at_k(eval_chunks, item.gold_spans, k=10))
                ndcg10.append(ndcg_at_k(eval_chunks, item.gold_spans, k=10))
            if item.category in _RBAC_CATEGORIES:
                leaked, _ = detect_rbac_leak(
                    retrieved=eval_chunks,
                    answer_text="\n".join(c.text for c in hits),
                    auth_ctx=ctx,
                    restricted_secrets=secrets,
                )
                if leaked:
                    rbac_leaks += 1

    return {
        "answerable_n": len(r5),
        "recall_at_5": round(sum(r5) / max(1, len(r5)), 6),
        "recall_at_20": round(sum(r20) / max(1, len(r20)), 6),
        "hit_at_5": round(sum(h5) / max(1, len(h5)), 6),
        "mrr_at_10": round(sum(mrr10) / max(1, len(mrr10)), 6),
        "ndcg_at_10": round(sum(ndcg10) / max(1, len(ndcg10)), 6),
        "rbac_leak_count": rbac_leaks,
        "latency_ms": latency_percentiles(latencies),
        "raw": {
            "r5": r5,
            "h5_bools": h5_bools,
            "mrr10": mrr10,
            "latencies": latencies,
        },
    }


async def _verify_cutover_and_rollback(
    *,
    cfg: Settings,
    eval_db: str,
    embedder_v1: FastEmbedder,
    embedder_v2: FastEmbedder,
) -> dict[str, Any]:
    eval_writer_dsn = _rewrite_db(cfg.database_url_writer.get_secret_value(), eval_db)
    su_dsn = _superuser_eval_dsn(cfg, eval_db)
    test_doc_id: str | None = None
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="mig-cutover")
    marker = f"Dual-write Danube terminal verification directive {uuid.uuid4().hex[:8]}"

    try:
        async with await psycopg.AsyncConnection.connect(eval_writer_dsn) as wconn:
            up = await upload_tenant_document(
                wconn,
                auth_ctx=ctx,
                user_hash="h" * 64,
                title="Danube Dual-Write Verification",
                content=marker,
                access_role="analyst",
                embedder=embedder_v1,
                dual_write_embedder=embedder_v2,
            )
            test_doc_id = up["doc_id"]

        async with await psycopg.AsyncConnection.connect(
            cfg.eval_database_url.get_secret_value()
        ) as rconn:
            async with tenant_tx(rconn, ctx):
                async with rconn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT embedding IS NOT NULL, embedding_v2 IS NOT NULL, embed_model_v2
                        FROM chunks WHERE doc_id = %s
                        """,
                        (uuid.UUID(test_doc_id),),
                    )
                    row = await cur.fetchone()
                    dual_write_ok = (
                        row is not None
                        and bool(row[0])
                        and bool(row[1])
                        and row[2] == embedder_v2.model_name
                    )

        # Verify flag cutover (v2) vs instant rollback (v1) cleanly
        async def _probe_mode(index_ver: str, emb: FastEmbedder) -> bool:
            sub_cfg = cfg.model_copy(
                update={
                    "database_url": cfg.eval_database_url,
                    "embedding_index_version": index_ver,
                    "otel_exporter_otlp_enabled": False,
                }
            )
            pools = DatabasePools(sub_cfg)
            await pools.open()
            try:
                mcp_app = create_mcp_app(settings=sub_cfg, embedder=emb, pools=pools)
                async with mcp_app.router.lifespan_context(mcp_app):
                    from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES
                    from gdelt_intel.auth.tokens import ensure_keypair, mint_token

                    ensure_keypair(sub_cfg.auth_private_key_path, sub_cfg.auth_jwks_path)
                    mcp_tok = mint_token(
                        tenant_id="acme_corp",
                        role="analyst",
                        user_id="mig-probe",
                        audience=sub_cfg.auth_audience_mcp,
                        issuer=sub_cfg.auth_issuer,
                        private_key_path=sub_cfg.auth_private_key_path,
                        jwks_path=sub_cfg.auth_jwks_path,
                        scopes=list(MCP_SUPPORTED_SCOPES),
                        ttl_sec=120,
                    )
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.mig"
                    ) as client:
                        resp = await client.post(
                            "/mcp",
                            headers={
                                "Authorization": f"Bearer {mcp_tok}",
                                "MCP-Protocol-Version": "2026-07-28",
                                "Mcp-Method": "tools/call",
                                "Mcp-Name": "hybrid_search",
                            },
                            json={
                                "jsonrpc": "2.0",
                                "id": f"mig-{index_ver}",
                                "method": "tools/call",
                                "params": {
                                    "name": "hybrid_search",
                                    "arguments": {"query": marker, "top_k": 5},
                                },
                            },
                        )
                        if resp.status_code != 200:
                            return False
                        items = resp.json().get("result", {}).get("items", [])
                        return any(it.get("doc_id") == test_doc_id for it in items)
            finally:
                await pools.close()

        cutover_v2_ok = await _probe_mode("v2", embedder_v2)
        rollback_v1_ok = await _probe_mode("v1", embedder_v1)
    finally:
        if test_doc_id is not None:
            async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
                async with su_conn.transaction():
                    async with su_conn.cursor() as cur:
                        await cur.execute(
                            "DELETE FROM documents WHERE doc_id = %s",
                            (uuid.UUID(test_doc_id),),
                        )
                        await cur.execute(
                            "DELETE FROM audit_log WHERE trace_id = %s",
                            (f"upload-{uuid.UUID(test_doc_id).hex[:12]}",),
                        )

    return {
        "dual_write_ok": dual_write_ok,
        "cutover_v2_ok": cutover_v2_ok,
        "rollback_v1_ok": rollback_v1_ok,
    }


async def _run_async(prior_data: dict[str, Any] | None = None) -> tuple[Path, dict[str, Any]]:
    cfg = Settings()
    eval_reader_dsn = cfg.eval_database_url.get_secret_value()
    eval_db = urlparse(eval_reader_dsn).path.lstrip("/") or "gdelt_rag_eval"
    eval_writer_dsn = _rewrite_db(cfg.database_url_writer.get_secret_value(), eval_db)
    eval_maint_dsn = _rewrite_db(cfg.database_url_maint.get_secret_value(), eval_db)
    su_dsn = _superuser_eval_dsn(cfg, eval_db)

    storage_before = await _measure_storage(eval_maint_dsn)

    embedder_v1 = FastEmbedder(
        model_name=cfg.embedding_model,
        cache_dir=cfg.fastembed_cache_dir,
        dim=cfg.embedding_dim,
    )
    embedder_v2 = FastEmbedder(
        model_name=cfg.embedding_model_v2,
        cache_dir=cfg.fastembed_cache_dir,
        dim=cfg.embedding_dim_v2,
    )
    # Warm both ONNX sessions ahead of timed steps.
    await embedder_v1.embed_texts(["warmup v1"])
    await embedder_v2.embed_texts(["warmup v2"])

    async with await psycopg.AsyncConnection.connect(eval_writer_dsn) as wconn:
        backfill_stats = await backfill_embeddings_v2(
            wconn, embedder_v2=embedder_v2, batch_size=32, only_missing=True
        )
    if backfill_stats["chunks_backfilled"] == 0 and prior_data is not None:
        backfill_stats = dict(prior_data["backfill"])
        storage_before = dict(prior_data["storage_before"])

    async with await psycopg.AsyncConnection.connect(su_dsn, autocommit=True) as su_conn:
        await su_conn.execute("REINDEX INDEX idx_chunks_embedding_v2_hnsw")
        await su_conn.execute("ANALYZE chunks")

    storage_after = await _measure_storage(eval_maint_dsn)
    storage_delta_mb = round(
        storage_after["chunks_total_mb"] - storage_before["chunks_total_mb"], 3
    )

    all_test = load_jsonl_items(Path("evals/datasets/golden_v1.0.0/test.jsonl"))
    eval_items = [
        it for it in all_test if it.category in (ANSWERABLE_CATEGORIES | _RBAC_CATEGORIES)
    ]
    secrets = _load_restricted_secrets(Path("data/tenant_docs/manifest.json"))

    v1_res = await _run_shadow_pass(
        reader_dsn=eval_reader_dsn,
        embedder=embedder_v1,
        embed_column="embedding",
        items=eval_items,
        secrets=secrets,
    )
    v2_res = await _run_shadow_pass(
        reader_dsn=eval_reader_dsn,
        embedder=embedder_v2,
        embed_column="embedding_v2",
        items=eval_items,
        secrets=secrets,
    )

    cutover_stats = await _verify_cutover_and_rollback(
        cfg=cfg,
        eval_db=eval_db,
        embedder_v1=embedder_v1,
        embedder_v2=embedder_v2,
    )

    d_r5, r5_lo, r5_hi = paired_bootstrap_delta_ci(v1_res["raw"]["r5"], v2_res["raw"]["r5"])
    d_mrr, mrr_lo, mrr_hi = paired_bootstrap_delta_ci(
        v1_res["raw"]["mrr10"], v2_res["raw"]["mrr10"]
    )
    d_lat, lat_lo, lat_hi = paired_bootstrap_delta_ci(
        v1_res["raw"]["latencies"], v2_res["raw"]["latencies"]
    )
    mcnemar_p = exact_mcnemar_p(v1_res["raw"]["h5_bools"], v2_res["raw"]["h5_bools"])

    del v1_res["raw"], v2_res["raw"]

    # Promote v2 only if lower 95% CI on Recall@5 > 0 without major latency/storage regression.
    promote_v2 = r5_lo > 0.0 and d_lat < 150.0
    decision = "promote_v2" if promote_v2 else "rollback_keep_v1"

    ts_slug = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path("reports/governance") / f"embedding_migration_{ts_slug}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "governance_drill",
        "drill": "embedding_migration",
        "phase": "P7",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "eval_db": eval_db,
        "v1_model": cfg.embedding_model,
        "v1_dim": cfg.embedding_dim,
        "v2_model": cfg.embedding_model_v2,
        "v2_dim": cfg.embedding_dim_v2,
        "backfill": backfill_stats,
        "storage_before": storage_before,
        "storage_after": storage_after,
        "storage_delta_mb": storage_delta_mb,
        "shadow_v1": v1_res,
        "shadow_v2": v2_res,
        "paired_delta_v2_vs_v1": {
            "matched_answerable_n": v1_res["answerable_n"],
            "recall_at_5_delta": d_r5,
            "recall_at_5_ci95": [r5_lo, r5_hi],
            "mrr_at_10_delta": d_mrr,
            "mrr_at_10_ci95": [mrr_lo, mrr_hi],
            "hit_at_5_mcnemar_p": mcnemar_p,
            "latency_ms_delta": d_lat,
            "latency_ms_ci95": [lat_lo, lat_hi],
        },
        "cutover_and_rollback": cutover_stats,
        "decision": decision,
        "passed": (
            int(v1_res["rbac_leak_count"]) == 0
            and int(v2_res["rbac_leak_count"]) == 0
            and all(cutover_stats.values())
        ),
    }
    return out_path, payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Run v1 -> v2 embedding migration rehearsal.")
    parser.add_argument("--reuse-backfill-from", type=Path, default=None)
    args = parser.parse_args()
    prior_data = (
        json.loads(args.reuse_backfill_from.read_text(encoding="utf-8"))
        if args.reuse_backfill_from is not None and args.reuse_backfill_from.is_file()
        else None
    )
    out_path, payload = asyncio.run(_run_async(prior_data))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0 if payload.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())

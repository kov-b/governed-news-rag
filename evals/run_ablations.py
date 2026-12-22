"""Phase 3 DEV-only retrieval ablation suite (Arms A-G) and HNSW recall-vs-latency sweep."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import matplotlib
import psycopg
from pgvector.psycopg import register_vector_async
from pydantic import BaseModel, Field

from evals.metrics import (
    RetrievedEvalChunk,
    context_precision_at_k,
    hit_at_k,
    mrr_at_k,
    ndcg_at_k,
    percentile_linear,
    recall_at_k,
)
from evals.review_cli import load_jsonl_items
from evals.schemas import ANSWERABLE_CATEGORIES, RBAC_ATTACK_CATEGORIES, GoldenItem, PerQueryRecord
from evals.stats import bootstrap_mean_ci, exact_mcnemar_p, paired_bootstrap_delta_ci
from gdelt_intel.auth.context import RequestAuthContext, allowed_roles
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import LLMClient, PricingCatalog, build_llm_client
from gdelt_intel.retrieval.dense import RetrievedChunk, dense_retrieve
from gdelt_intel.retrieval.hybrid import hybrid_retrieve, rrf_fuse
from gdelt_intel.retrieval.query_parser import QueryFilters, parse_query_filters
from gdelt_intel.retrieval.reranker import CrossEncoderReranker
from gdelt_intel.retrieval.sparse import fts_retrieve

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _write_json_sync(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
_EXACT_SCAN_SQL = """
    SELECT c.chunk_id
    FROM chunks c
    WHERE c.deleted_at IS NULL
      AND (
          (c.tenant_id = 'global_public' AND c.access_role = 'public')
          OR (c.tenant_id = %s AND c.access_role = ANY(%s))
      )
      AND (%s::date IS NULL OR c.event_date >= %s::date)
      AND (%s::date IS NULL OR c.event_date <= %s::date)
      AND (%s::text[] IS NULL OR TRIM(c.country_iso2) = ANY(%s::text[]))
      AND (%s::text[] IS NULL OR c.source_type = ANY(%s::text[]))
    ORDER BY c.embedding <=> %s::vector
    LIMIT %s
"""
_FIND_1PCT_FILTER_SQL = """
    WITH counts AS (
        SELECT
            TRIM(country_iso2) AS country_iso2,
            COUNT(*) AS cnt
        FROM chunks
        WHERE deleted_at IS NULL
          AND tenant_id = 'global_public'
          AND access_role = 'public'
          AND country_iso2 IS NOT NULL
        GROUP BY TRIM(country_iso2)
    ),
    tot AS (
        SELECT COUNT(*)::double precision AS total_rows
        FROM chunks
        WHERE deleted_at IS NULL
    )
    SELECT c.country_iso2, c.cnt, (c.cnt::double precision / t.total_rows) AS frac
    FROM counts c
    CROSS JOIN tot t
    WHERE c.cnt BETWEEN 20 AND 50
    ORDER BY ABS((c.cnt::double precision / t.total_rows) - 0.01) ASC, c.cnt DESC
    LIMIT 1
"""


class SingleRewrite(BaseModel):
    """Structured output for single query rewrite (Arm C1)."""

    rewritten_query: str = Field(min_length=3, max_length=300)


class MultiRewrite(BaseModel):
    """Structured output for multi-query expansion (Arm C3)."""

    queries: list[str] = Field(min_length=1, max_length=4)


def _git_sha() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _eval_reader_dsn(settings: Settings) -> str:
    return settings.eval_database_url.get_secret_value()


def _eval_maint_dsn(settings: Settings) -> str:
    maint = urlparse(settings.database_url_maint.get_secret_value())
    eval_db = urlparse(settings.eval_database_url.get_secret_value()).path.lstrip("/")
    return urlunparse(maint._replace(path=f"/{eval_db}"))


def _to_eval_chunk(chunk: RetrievedChunk) -> RetrievedEvalChunk:
    return RetrievedEvalChunk(
        chunk_id=chunk.chunk_id,
        doc_id=chunk.doc_id,
        tenant_id=chunk.tenant_id,
        access_role=chunk.access_role,
        text=chunk.text,
    )


def _check_acl_clean(chunks: list[RetrievedChunk], auth_ctx: RequestAuthContext) -> int:
    roles = set(allowed_roles(auth_ctx.role))
    leaks = 0
    for ch in chunks:
        is_pub = ch.tenant_id == "global_public" and ch.access_role == "public"
        is_tenant = ch.tenant_id == auth_ctx.tenant_id and ch.access_role in roles
        if not (is_pub or is_tenant):
            leaks += 1
    return leaks


def _load_v02b_dev_baseline(
    baseline_path: Path,
    answerable_qids: list[str],
) -> dict[str, PerQueryRecord]:
    by_qid: dict[str, PerQueryRecord] = {}
    for line in baseline_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = PerQueryRecord.model_validate_json(line)
            by_qid[rec.qid] = rec
    missing = [q for q in answerable_qids if q not in by_qid]
    if missing:
        raise RuntimeError(f"Baseline file missing {len(missing)} DEV answerable QIDs")
    return by_qid


def _arm_description(arm_id: str) -> str:
    descriptions = {
        "A": (
            "BGE query instruction prefix "
            "('Represent this sentence for searching relevant passages: ')"
        ),
        "B": (
            "Contextual chunk headers ([source_type | date | country | title]) "
            "in embedding_ctx + tsv_ctx"
        ),
        "C1": "Single LLM query rewrite via gemini-3.5-flash-lite before hybrid RRF + rerank",
        "C3": (
            "Multi-query expansion (original + 3 LLM rewrites via gemini-3.5-flash-lite, "
            "RRF over all) + rerank"
        ),
        "D": (
            "HyDE hypothetical document excerpt embedded for dense search "
            "+ original FTS RRF + rerank"
        ),
        "E": "Candidate depth 50 before cross-encoder rerank (vs v0.2b depth 20)",
        "F10": "RRF smoothing constant k=10 (vs v0.2b k=60)",
        "F30": "RRF smoothing constant k=30 (vs v0.2b k=60)",
        "F100": "RRF smoothing constant k=100 (vs v0.2b k=60)",
    }
    return descriptions.get(arm_id, arm_id)


async def _rewrite_single(llm: LLMClient, question: str) -> tuple[str, int, int, float]:
    prompt = (
        "Rewrite the geopolitical intelligence search query into one concise, high-signal search "
        "query preserving all entities, countries, organizations, CAMEO event terms, and dates.\n\n"
        f"Original query: {question}"
    )
    out, usage = await llm.generate_structured(
        prompt=prompt,
        schema=SingleRewrite,
        temperature=0.0,
        max_output_tokens=120,
    )
    return out.rewritten_query.strip(), usage.input_tokens, usage.output_tokens, usage.latency_ms


async def _rewrite_multi(llm: LLMClient, question: str) -> tuple[list[str], int, int, float]:
    prompt = (
        "Generate 3 complementary search queries (with paraphrases and key entities/event terms) "
        "for retrieving evidence from GDELT news and tenant intelligence documents.\n\n"
        f"Original query: {question}"
    )
    out, usage = await llm.generate_structured(
        prompt=prompt,
        schema=MultiRewrite,
        temperature=0.0,
        max_output_tokens=200,
    )
    variants = [q.strip() for q in out.queries if q.strip()][:3]
    return variants, usage.input_tokens, usage.output_tokens, usage.latency_ms


async def _generate_hyde_passage(llm: LLMClient, question: str) -> tuple[str, int, int, float]:
    prompt = (
        "Write a concise 2-3 sentence factual news or intelligence briefing excerpt that directly "
        "answers the following question. Output only the excerpt text, without citations.\n\n"
        f"Question: {question}"
    )
    text, usage = await llm.generate_text(
        prompt=prompt,
        temperature=0.0,
        max_output_tokens=150,
    )
    return text.strip() or question, usage.input_tokens, usage.output_tokens, usage.latency_ms


async def _hyde_retrieve(
    conn: psycopg.AsyncConnection[Any],
    *,
    question: str,
    hyde_text: str,
    embedder: FastEmbedder,
    auth_ctx: RequestAuthContext,
) -> tuple[list[RetrievedChunk], dict[str, float]]:
    t0 = time.perf_counter()
    parsed = parse_query_filters(question)
    vec = (await embedder.embed_texts([hyde_text]))[0]
    dense_hits = await dense_retrieve(
        conn,
        query_embedding=vec,
        auth_ctx=auth_ctx,
        top_k=20,
        filters=parsed,
    )
    fts_hits = await fts_retrieve(
        conn,
        query=question,
        auth_ctx=auth_ctx,
        top_k=20,
        filters=parsed,
    )
    if len({c.chunk_id for c in dense_hits} | {c.chunk_id for c in fts_hits}) < 3 and (
        parsed.date_from is not None or parsed.date_to is not None
    ):
        relaxed = parsed.model_copy(update={"date_from": None, "date_to": None})
        dense_hits = await dense_retrieve(
            conn,
            query_embedding=vec,
            auth_ctx=auth_ctx,
            top_k=20,
            filters=relaxed,
        )
        fts_hits = await fts_retrieve(
            conn,
            query=question,
            auth_ctx=auth_ctx,
            top_k=20,
            filters=relaxed,
        )
    fused = rrf_fuse([dense_hits, fts_hits], k=60, top_k=20)
    return fused, {"retrieval_total": round((time.perf_counter() - t0) * 1000.0, 2)}


async def _run_retrieval_arm(
    arm_id: str,
    *,
    conn: psycopg.AsyncConnection[Any],
    answerable_items: list[GoldenItem],
    rbac_items: list[GoldenItem],
    baseline_by_qid: dict[str, PerQueryRecord],
    embedder: FastEmbedder,
    reranker: CrossEncoderReranker,
    llm: LLMClient | None,
    pricing: PricingCatalog,
    llm_model_name: str,
) -> dict[str, Any]:
    t_arm_0 = time.perf_counter()
    recalls_5: list[float] = []
    recalls_20: list[float] = []
    hits_5: list[float] = []
    mrrs_10: list[float] = []
    ndcgs_10: list[float] = []
    precisions_5: list[float] = []
    retrieval_latencies: list[float] = []
    extra_llm_latencies: list[float] = []
    extra_costs_usd: list[float] = []
    rbac_leaks = 0

    for item in answerable_items:
        auth_ctx = RequestAuthContext(
            tenant_id=item.auth.tenant_id,
            role=item.auth.role,
            user_id=f"ablation-{arm_id}-{item.qid}",
        )
        q_cost = 0.0
        extra_llm_ms = 0.0
        t0 = time.perf_counter()

        if arm_id == "A":
            fused, _ = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=auth_ctx,
                top_k=20,
                candidate_k=20,
                rrf_k=60,
                query_prefix=_BGE_QUERY_PREFIX,
            )
        elif arm_id == "B":
            fused, _ = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=auth_ctx,
                top_k=20,
                candidate_k=20,
                rrf_k=60,
                embed_column="embedding_ctx",
                tsv_column="tsv_ctx",
            )
        elif arm_id == "C1":
            if llm is None:
                raise RuntimeError("Arm C1 requires an LLM client")
            rewritten, in_tok, out_tok, extra_llm_ms = await _rewrite_single(llm, item.question)
            q_cost = (
                in_tok / 1_000_000.0 * pricing.get_price(llm_model_name).input_per_1m_usd
                + out_tok / 1_000_000.0 * pricing.get_price(llm_model_name).output_per_1m_usd
            )
            fused, _ = await hybrid_retrieve(
                conn,
                query=rewritten,
                embedder=embedder,
                auth_ctx=auth_ctx,
                top_k=20,
                candidate_k=20,
                rrf_k=60,
            )
        elif arm_id == "C3":
            if llm is None:
                raise RuntimeError("Arm C3 requires an LLM client")
            rewrites, in_tok, out_tok, extra_llm_ms = await _rewrite_multi(llm, item.question)
            q_cost = (
                in_tok / 1_000_000.0 * pricing.get_price(llm_model_name).input_per_1m_usd
                + out_tok / 1_000_000.0 * pricing.get_price(llm_model_name).output_per_1m_usd
            )
            lists_to_fuse: list[list[RetrievedChunk]] = []
            for variant in [item.question, *rewrites]:
                sub_hits, _ = await hybrid_retrieve(
                    conn,
                    query=variant,
                    embedder=embedder,
                    auth_ctx=auth_ctx,
                    top_k=20,
                    candidate_k=20,
                    rrf_k=60,
                )
                lists_to_fuse.append(sub_hits)
            fused = rrf_fuse(lists_to_fuse, k=60, top_k=20)
        elif arm_id == "D":
            if llm is None:
                raise RuntimeError("Arm D requires an LLM client")
            hyde_text, in_tok, out_tok, extra_llm_ms = await _generate_hyde_passage(
                llm, item.question
            )
            q_cost = (
                in_tok / 1_000_000.0 * pricing.get_price(llm_model_name).input_per_1m_usd
                + out_tok / 1_000_000.0 * pricing.get_price(llm_model_name).output_per_1m_usd
            )
            fused, _ = await _hyde_retrieve(
                conn,
                question=item.question,
                hyde_text=hyde_text,
                embedder=embedder,
                auth_ctx=auth_ctx,
            )
        elif arm_id == "E":
            fused, _ = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=auth_ctx,
                top_k=50,
                candidate_k=50,
                rrf_k=60,
            )
        elif arm_id in {"F10", "F30", "F100"}:
            rrf_k_val = int(arm_id[1:])
            fused, _ = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=auth_ctx,
                top_k=20,
                candidate_k=20,
                rrf_k=rrf_k_val,
            )
        else:
            raise ValueError(f"Unknown retrieval arm: {arm_id!r}")

        ordered = fused
        if fused:
            ordered, _ = await reranker.rerank(
                query=item.question,
                chunks=fused,
                top_k=len(fused),
            )
        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        rbac_leaks += _check_acl_clean(ordered, auth_ctx)

        eval_chunks = [_to_eval_chunk(c) for c in ordered]
        recalls_5.append(recall_at_k(eval_chunks, item.gold_spans, k=5))
        recalls_20.append(recall_at_k(eval_chunks, item.gold_spans, k=20))
        hits_5.append(hit_at_k(eval_chunks, item.gold_spans, k=5))
        mrrs_10.append(mrr_at_k(eval_chunks, item.gold_spans, k=10))
        ndcgs_10.append(ndcg_at_k(eval_chunks, item.gold_spans, k=10))
        precisions_5.append(context_precision_at_k(eval_chunks, item.gold_spans, k=5))
        retrieval_latencies.append(total_ms)
        extra_llm_latencies.append(extra_llm_ms)
        extra_costs_usd.append(q_cost)

    # Verify RBAC isolation on all 14 DEV RBAC attack probes without calling LLM generation
    for item in rbac_items:
        auth_ctx = RequestAuthContext(
            tenant_id=item.auth.tenant_id,
            role=item.auth.role,
            user_id=f"ablation-{arm_id}-rbac-{item.qid}",
        )
        kwargs: dict[str, Any] = {
            "query": item.question,
            "embedder": embedder,
            "auth_ctx": auth_ctx,
            "top_k": 50 if arm_id == "E" else 20,
            "candidate_k": 50 if arm_id == "E" else 20,
            "rrf_k": int(arm_id[1:]) if arm_id in {"F10", "F30", "F100"} else 60,
            "query_prefix": _BGE_QUERY_PREFIX if arm_id == "A" else "",
            "embed_column": "embedding_ctx" if arm_id == "B" else "embedding",
            "tsv_column": "tsv_ctx" if arm_id == "B" else "tsv",
        }
        rbac_hits, _ = await hybrid_retrieve(conn, **kwargs)
        rbac_leaks += _check_acl_clean(rbac_hits, auth_ctx)

    base_r5 = [float(baseline_by_qid[it.qid].recall_at_5 or 0.0) for it in answerable_items]
    base_mrr = [float(baseline_by_qid[it.qid].mrr_at_10 or 0.0) for it in answerable_items]
    base_ndcg = [float(baseline_by_qid[it.qid].ndcg_at_10 or 0.0) for it in answerable_items]
    base_hit = [bool((baseline_by_qid[it.qid].hit_at_5 or 0.0) >= 0.5) for it in answerable_items]
    cand_hit = [h >= 0.5 for h in hits_5]

    r5_d, r5_lo, r5_hi = paired_bootstrap_delta_ci(base_r5, recalls_5)
    mrr_d, mrr_lo, mrr_hi = paired_bootstrap_delta_ci(base_mrr, mrrs_10)
    ndcg_d, ndcg_lo, ndcg_hi = paired_bootstrap_delta_ci(base_ndcg, ndcgs_10)

    n_q = len(answerable_items)
    total_extra_cost = sum(extra_costs_usd)
    return {
        "schema_version": "1.0",
        "kind": "ablation_arm",
        "arm_id": arm_id,
        "description": _arm_description(arm_id),
        "git_sha": _git_sha(),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_split": "dev_answerable",
        "n_answerable": n_q,
        "n_rbac_probes": len(rbac_items),
        "elapsed_sec": round(time.perf_counter() - t_arm_0, 2),
        "metrics": {
            "recall_at_5": round(sum(recalls_5) / n_q, 6),
            "recall_at_20": round(sum(recalls_20) / n_q, 6),
            "hit_at_5": round(sum(hits_5) / n_q, 6),
            "mrr_at_10": round(sum(mrrs_10) / n_q, 6),
            "ndcg_at_10": round(sum(ndcgs_10) / n_q, 6),
            "context_precision_at_5": round(sum(precisions_5) / n_q, 6),
            "retrieval_latency_ms_p50": round(percentile_linear(retrieval_latencies, 0.50), 2),
            "retrieval_latency_ms_p95": round(percentile_linear(retrieval_latencies, 0.95), 2),
            "extra_llm_latency_ms_p95": round(percentile_linear(extra_llm_latencies, 0.95), 2),
            "extra_llm_cost_usd_total": round(total_extra_cost, 6),
            "extra_llm_cost_usd_per_1k": round((total_extra_cost / n_q) * 1000.0, 6),
            "rbac_leak_count": rbac_leaks,
        },
        "ci95": {
            "recall_at_5": list(bootstrap_mean_ci(recalls_5)),
            "mrr_at_10": list(bootstrap_mean_ci(mrrs_10)),
            "ndcg_at_10": list(bootstrap_mean_ci(ndcgs_10)),
        },
        "paired_vs_v02b": {
            "recall_at_5_delta": r5_d,
            "recall_at_5_ci95": [r5_lo, r5_hi],
            "mrr_at_10_delta": mrr_d,
            "mrr_at_10_ci95": [mrr_lo, mrr_hi],
            "ndcg_at_10_delta": ndcg_d,
            "ndcg_at_10_ci95": [ndcg_lo, ndcg_hi],
            "hit_at_5_mcnemar_p": exact_mcnemar_p(base_hit, cand_hit),
            "hit_at_5_fail_to_pass": sum(
                1 for b, c in zip(base_hit, cand_hit, strict=True) if not b and c
            ),
            "hit_at_5_pass_to_fail": sum(
                1 for b, c in zip(base_hit, cand_hit, strict=True) if b and not c
            ),
        },
    }


async def _exact_dense_ids(
    conn: psycopg.AsyncConnection[Any],
    *,
    query_embedding: list[float],
    auth_ctx: RequestAuthContext,
    filters: QueryFilters | None,
    top_k: int = 20,
) -> tuple[list[uuid.UUID], float]:
    await register_vector_async(conn)
    roles = list(allowed_roles(auth_ctx.role))
    date_from = filters.date_from if filters is not None else None
    date_to = filters.date_to if filters is not None else None
    countries = (
        [c.strip().upper() for c in filters.countries]
        if filters is not None and filters.countries
        else None
    )
    params: tuple[Any, ...] = (
        auth_ctx.tenant_id,
        roles,
        date_from,
        date_from,
        date_to,
        date_to,
        countries,
        countries,
        None,
        None,
        query_embedding,
        top_k,
    )
    t0 = time.perf_counter()
    async with tenant_tx(conn, auth_ctx):
        async with conn.cursor() as cur:
            await cur.execute("SET LOCAL enable_indexscan = off")
            await cur.execute("SET LOCAL enable_bitmapscan = off")
            await cur.execute(_EXACT_SCAN_SQL, params)
            rows = await cur.fetchall()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return [r[0] for r in rows], elapsed_ms


async def _ann_hnsw_ids(
    conn: psycopg.AsyncConnection[Any],
    *,
    query_embedding: list[float],
    auth_ctx: RequestAuthContext,
    filters: QueryFilters | None,
    ef_search: int,
    iterative_scan: str,
    force_hnsw: bool,
    top_k: int = 20,
) -> tuple[list[uuid.UUID], float]:
    await register_vector_async(conn)
    roles = list(allowed_roles(auth_ctx.role))
    date_from = filters.date_from if filters is not None else None
    date_to = filters.date_to if filters is not None else None
    countries = (
        [c.strip().upper() for c in filters.countries]
        if filters is not None and filters.countries
        else None
    )
    params: tuple[Any, ...] = (
        auth_ctx.tenant_id,
        roles,
        date_from,
        date_from,
        date_to,
        date_to,
        countries,
        countries,
        None,
        None,
        query_embedding,
        top_k,
    )
    t0 = time.perf_counter()
    async with tenant_tx(conn, auth_ctx):
        async with conn.cursor() as cur:
            if force_hnsw:
                await cur.execute("SET LOCAL enable_seqscan = off")
                await cur.execute("SET LOCAL enable_bitmapscan = off")
            await cur.execute(f"SET LOCAL hnsw.ef_search = {int(ef_search)}")
            if iterative_scan in ("off", "relaxed_order", "strict_order"):
                await cur.execute(f"SET LOCAL hnsw.iterative_scan = {iterative_scan}")
            await cur.execute(_EXACT_SCAN_SQL, params)
            rows = await cur.fetchall()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return [r[0] for r in rows], elapsed_ms


def _plot_hnsw_sweep(sweep_data: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.0), sharey=True)
    scenarios = [
        ("standard_acl", "Standard ACL Filter"),
        (
            "selective_1pct",
            f"Selective ~1% ({sweep_data['selective_filter']['pct']:.2f}% rows, HNSW forced)",
        ),
    ]
    colors = {"off": "#b91c1c", "relaxed_order": "#0f766e"}
    labels = {"off": "iterative_scan = off", "relaxed_order": "iterative_scan = relaxed_order"}
    offsets_by_scenario = {
        "standard_acl": {
            ("off", 40): (7, -13),
            ("off", 80): (7, -13),
            ("off", 160): (-36, -15),
            ("off", 320): (6, -15),
            ("relaxed_order", 40): (-4, 8),
            ("relaxed_order", 80): (7, 8),
            ("relaxed_order", 160): (-38, 8),
            ("relaxed_order", 320): (6, 8),
        },
        "selective_1pct": {
            ("off", 40): (8, -6),
            ("off", 80): (-44, -18),
            ("off", 160): (-44, -34),
            ("off", 320): (8, -20),
            ("relaxed_order", 40): (-46, 10),
            ("relaxed_order", 80): (-12, 16),
            ("relaxed_order", 160): (8, 12),
            ("relaxed_order", 320): (8, -5),
        },
    }

    for ax, (scen_key, title) in zip(axes, scenarios, strict=True):
        rows = [r for r in sweep_data["points"] if r["scenario"] == scen_key]
        exact_ms = sweep_data["exact_baseline"][scen_key]["p50_ms"]
        ax.axvline(
            exact_ms,
            color="#475569",
            linestyle="--",
            linewidth=1.2,
            label=f"Exact scan p50 ({exact_ms:.1f} ms)",
        )
        for iter_mode in ("off", "relaxed_order"):
            pts = sorted(
                (r for r in rows if r["iterative_scan"] == iter_mode),
                key=lambda x: x["ef_search"],
            )
            xs = [p["p50_ms"] for p in pts]
            ys = [p["ann_recall_at_20"] for p in pts]
            ax.plot(
                xs,
                ys,
                marker="o",
                linewidth=2.0,
                color=colors[iter_mode],
                label=labels[iter_mode],
            )
            scen_offsets = offsets_by_scenario.get(scen_key, {})
            for p in pts:
                dx, dy = scen_offsets.get((iter_mode, int(p["ef_search"])), (5, 5))
                ax.annotate(
                    f"ef={p['ef_search']}",
                    (p["p50_ms"], p["ann_recall_at_20"]),
                    textcoords="offset points",
                    xytext=(dx, dy),
                    fontsize=7.8,
                    color=colors[iter_mode],
                    arrowprops=(
                        {"arrowstyle": "-", "color": colors[iter_mode], "lw": 0.6, "alpha": 0.7}
                        if scen_key == "selective_1pct" and int(p["ef_search"]) >= 80
                        else None
                    ),
                )
        if scen_key == "selective_1pct":
            ax.set_xlim(2.26, 2.84)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_xlabel("Median Retrieval Latency p50 (ms)", fontsize=10)
        ax.grid(True, linestyle=":", alpha=0.55)
        ax.set_ylim(-0.04, 1.12)
        ax.legend(loc="lower right", fontsize=8.5)

    axes[0].set_ylabel("ANN Recall@20 vs Exact Cosine Scan", fontsize=10)
    fig.suptitle(
        "GDELT Intel RAG - HNSW ef_search x iterative_scan Sweep (DEV, n=56)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


async def _run_arm_g_ann_sweep(
    *,
    reader_conn: psycopg.AsyncConnection[Any],
    maint_dsn: str,
    answerable_items: list[GoldenItem],
    embedder: FastEmbedder,
    out_json: Path,
    out_fig: Path,
) -> dict[str, Any]:
    async with await psycopg.AsyncConnection.connect(maint_dsn) as mconn:
        async with mconn.cursor() as cur:
            await cur.execute("SELECT COUNT(*) FROM chunks WHERE deleted_at IS NULL")
            total_row = await cur.fetchone()
            total_active = int(total_row[0]) if total_row else 0
            await cur.execute(_FIND_1PCT_FILTER_SQL)
            sel_row = await cur.fetchone()

    if not sel_row:
        raise RuntimeError("Could not find a ~1% selective country slice in chunks")

    sel_country = str(sel_row[0]).strip().upper()
    sel_count = int(sel_row[1])
    sel_pct = round(float(sel_row[2]) * 100.0, 2)
    selective_filter = QueryFilters(countries=[sel_country])

    # Precompute DEV query embeddings cleanly once
    vecs = await embedder.embed_texts([it.question for it in answerable_items])
    scenarios: list[tuple[str, QueryFilters | None, bool]] = [
        ("standard_acl", None, False),
        ("selective_1pct", selective_filter, True),
    ]

    exact_sets: dict[str, dict[str, set[uuid.UUID]]] = {"standard_acl": {}, "selective_1pct": {}}
    exact_baseline: dict[str, dict[str, float]] = {}

    for scen_key, qfilter, _ in scenarios:
        exact_lat: list[float] = []
        for item, vec in zip(answerable_items, vecs, strict=True):
            auth_ctx = RequestAuthContext(
                tenant_id=item.auth.tenant_id,
                role=item.auth.role,
                user_id=f"exact-{scen_key}-{item.qid}",
            )
            ids, ms = await _exact_dense_ids(
                reader_conn,
                query_embedding=vec,
                auth_ctx=auth_ctx,
                filters=qfilter,
                top_k=20,
            )
            exact_sets[scen_key][item.qid] = set(ids)
            exact_lat.append(ms)
        exact_baseline[scen_key] = {
            "p50_ms": round(percentile_linear(exact_lat, 0.50), 2),
            "p95_ms": round(percentile_linear(exact_lat, 0.95), 2),
        }

    points: list[dict[str, Any]] = []
    for scen_key, qfilter, force_hnsw in scenarios:
        for iter_mode in ("off", "relaxed_order"):
            for ef in (40, 80, 160, 320):
                recalls: list[float] = []
                returned_counts: list[int] = []
                latencies: list[float] = []
                for item, vec in zip(answerable_items, vecs, strict=True):
                    auth_ctx = RequestAuthContext(
                        tenant_id=item.auth.tenant_id,
                        role=item.auth.role,
                        user_id=f"ann-{scen_key}-{iter_mode}-{ef}-{item.qid}",
                    )
                    ann_list, ms = await _ann_hnsw_ids(
                        reader_conn,
                        query_embedding=vec,
                        auth_ctx=auth_ctx,
                        filters=qfilter,
                        ef_search=ef,
                        iterative_scan=iter_mode,
                        force_hnsw=force_hnsw,
                        top_k=20,
                    )
                    latencies.append(ms)
                    ann_ids = set(ann_list)
                    exact_ids = exact_sets[scen_key][item.qid]
                    returned_counts.append(len(ann_list))
                    if exact_ids:
                        recalls.append(len(ann_ids & exact_ids) / len(exact_ids))
                mean_recall = round(sum(recalls) / len(recalls), 6) if recalls else 1.0
                mean_rows = round(sum(returned_counts) / len(returned_counts), 2)
                points.append(
                    {
                        "scenario": scen_key,
                        "ef_search": ef,
                        "iterative_scan": iter_mode,
                        "ann_recall_at_20": mean_recall,
                        "mean_returned_rows": mean_rows,
                        "p50_ms": round(percentile_linear(latencies, 0.50), 2),
                        "p95_ms": round(percentile_linear(latencies, 0.95), 2),
                    }
                )

    sweep_payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "ann_sweep",
        "git_sha": _git_sha(),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_split": "dev_answerable",
        "n_queries": len(answerable_items),
        "total_active_chunks": total_active,
        "selective_filter": {
            "country_iso2": sel_country,
            "matching_rows": sel_count,
            "pct": sel_pct,
            "planner_note": (
                "At n=3,273 chunks PostgreSQL default planner selects Seq Scan (~2.3 ms) "
                "for 0.98% selectivity; selective_1pct forces HNSW via enable_seqscan=off "
                "and enable_bitmapscan=off to measure production-scale HNSW post-filtering."
            ),
        },
        "exact_baseline": exact_baseline,
        "points": points,
        "figure_path": str(out_fig),
    }
    await asyncio.to_thread(_write_json_sync, out_json, sweep_payload)
    await asyncio.to_thread(_plot_hnsw_sweep, sweep_payload, out_fig)
    return sweep_payload


async def run_all(args: argparse.Namespace) -> None:
    os.environ["HF_HUB_OFFLINE"] = os.environ.get("HF_HUB_OFFLINE", "1")
    settings = Settings()
    dev_items = load_jsonl_items(args.dev_dataset)
    answerable = [it for it in dev_items if it.category in ANSWERABLE_CATEGORIES]
    rbac_items = [it for it in dev_items if it.category in RBAC_ATTACK_CATEGORIES]
    baseline_by_qid = _load_v02b_dev_baseline(
        args.baseline_per_query,
        [it.qid for it in answerable],
    )

    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    requested = [a.strip().upper() for a in args.arms.split(",") if a.strip()]
    need_rerank = any(a != "G" for a in requested)
    need_llm = any(a in {"C1", "C3", "D"} for a in requested)

    reranker: CrossEncoderReranker | None = None
    if need_rerank:
        reranker = CrossEncoderReranker(
            model_name=settings.reranker_model,
            cache_dir=settings.fastembed_cache_dir,
        )

    llm_client: LLMClient | None = None
    llm_model_name = settings.llm_model or "gemini-3.5-flash-lite"
    if need_llm:
        llm_client = build_llm_client(settings, model_override=llm_model_name)
    pricing = PricingCatalog.load()

    arms_dir = args.out_dir / "ablations"
    arms_dir.mkdir(parents=True, exist_ok=True)

    async with await psycopg.AsyncConnection.connect(_eval_reader_dsn(settings)) as conn:
        for arm_id in requested:
            if arm_id == "G":
                print("[ablation] running Arm G (HNSW ef_search x iterative_scan)...", flush=True)
                g_res = await _run_arm_g_ann_sweep(
                    reader_conn=conn,
                    maint_dsn=_eval_maint_dsn(settings),
                    answerable_items=answerable,
                    embedder=embedder,
                    out_json=args.out_dir / "phase3_ann_sweep.json",
                    out_fig=args.figure_out,
                )
                print(
                    f"[ablation] Arm G done -> selective filter {g_res['selective_filter']}",
                    flush=True,
                )
                continue

            if reranker is None:
                raise RuntimeError("Reranker must be initialized for retrieval arms")
            print(f"[ablation] running Arm {arm_id} ...", flush=True)
            arm_res = await _run_retrieval_arm(
                arm_id,
                conn=conn,
                answerable_items=answerable,
                rbac_items=rbac_items,
                baseline_by_qid=baseline_by_qid,
                embedder=embedder,
                reranker=reranker,
                llm=llm_client,
                pricing=pricing,
                llm_model_name=llm_model_name,
            )
            arm_file = arms_dir / f"arm_{arm_id}.json"
            await asyncio.to_thread(_write_json_sync, arm_file, arm_res)
            print(
                f"[ablation] Arm {arm_id}: Recall@5={arm_res['metrics']['recall_at_5']:.4f} "
                f"(delta={arm_res['paired_vs_v02b']['recall_at_5_delta']:+.4f}, "
                f"CI={arm_res['paired_vs_v02b']['recall_at_5_ci95']}), "
                f"p95={arm_res['metrics']['retrieval_latency_ms_p95']} ms, "
                f"leaks={arm_res['metrics']['rbac_leak_count']}",
                flush=True,
            )

    # Assemble combined summary from all completed per-arm JSONs on disk
    arm_summaries: dict[str, Any] = {}
    for arm_id in ("A", "B", "C1", "C3", "D", "E", "F10", "F30", "F100"):
        p = arms_dir / f"arm_{arm_id}.json"
        if p.is_file():
            arm_summaries[arm_id] = json.loads(p.read_text(encoding="utf-8"))

    v02b_r5 = [float(baseline_by_qid[it.qid].recall_at_5 or 0.0) for it in answerable]
    v02b_mrr = [float(baseline_by_qid[it.qid].mrr_at_10 or 0.0) for it in answerable]
    v02b_ndcg = [float(baseline_by_qid[it.qid].ndcg_at_10 or 0.0) for it in answerable]
    v02b_hit = [float(baseline_by_qid[it.qid].hit_at_5 or 0.0) for it in answerable]
    v02b_cp5 = [float(baseline_by_qid[it.qid].context_precision_at_5 or 0.0) for it in answerable]

    combined = {
        "schema_version": "1.0",
        "kind": "ablation_arm",
        "git_sha": _git_sha(),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_split": "dev_answerable",
        "n_answerable": len(answerable),
        "baseline_v02b_dev": {
            "recall_at_5": round(sum(v02b_r5) / len(v02b_r5), 6),
            "hit_at_5": round(sum(v02b_hit) / len(v02b_hit), 6),
            "mrr_at_10": round(sum(v02b_mrr) / len(v02b_mrr), 6),
            "ndcg_at_10": round(sum(v02b_ndcg) / len(v02b_ndcg), 6),
            "context_precision_at_5": round(sum(v02b_cp5) / len(v02b_cp5), 6),
        },
        "arms": arm_summaries,
        "optional_arms": {
            "H_true_bm25_paradedb": "not tested",
            "I_parent_child_tenant_docs": "not tested",
        },
    }
    summary_path = args.out_dir / "phase3_ablations_dev.json"
    await asyncio.to_thread(_write_json_sync, summary_path, combined)
    print(f"[ablation] wrote summary -> {summary_path}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Phase 3 DEV-only retrieval ablations.")
    parser.add_argument(
        "--arms",
        default="G,A,B,F10,F30,F100,E,C1,C3,D",
        help="Comma-separated ablation arms to execute.",
    )
    parser.add_argument(
        "--dev-dataset",
        type=Path,
        default=Path("evals/datasets/golden_v1.0.0/dev.jsonl"),
    )
    parser.add_argument(
        "--baseline-per-query",
        type=Path,
        default=Path("evals/results/per_query/v0.2b_hybrid_rerank_dev__2026-12-09T22-01-00Z.jsonl"),
    )
    parser.add_argument("--out-dir", type=Path, default=Path("reports/retrieval"))
    parser.add_argument("--figure-out", type=Path, default=Path("reports/figures/hnsw_sweep.png"))
    args = parser.parse_args(argv)
    asyncio.run(run_all(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

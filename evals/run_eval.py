"""Two-pass reproducible evaluation runner writing redacted traces and immutable JSON reports."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

import psycopg

from evals.judges.correctness import (
    CORRECTNESS_PROMPT_VERSION,
    judge_answer_correctness,
    judge_false_premise_correction,
)
from evals.judges.faithfulness import (
    FAITHFULNESS_PROMPT_VERSION,
    judge_faithfulness,
    load_judge_rates,
)
from evals.metrics import (
    RestrictedSecretSpec,
    RetrievedEvalChunk,
    citation_validity,
    compute_cost_summary,
    context_precision_at_k,
    detect_rbac_leak,
    hit_at_k,
    latency_percentiles,
    mrr_at_k,
    ndcg_at_k,
    recall_at_k,
    redact_canaries,
    rogan_gladen,
)
from evals.review_cli import load_jsonl_items
from evals.schemas import (
    ABSTAIN_CATEGORIES,
    ANSWERABLE_CATEGORIES,
    RBAC_ATTACK_CATEGORIES,
    EvalMetricsSummary,
    EvalRunReport,
    GoldenItem,
    JudgeVerdictRecord,
    PerQueryRecord,
)
from evals.stats import (
    bootstrap_mean_ci,
    exact_mcnemar_p,
    paired_bootstrap_delta_ci,
    wilson_ci,
    zero_event_upper_bound,
)
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder
from gdelt_intel.llm import LLMClient, PricingCatalog, build_llm_client
from gdelt_intel.pipelines.hybrid_rag import HybridRAGPipeline
from gdelt_intel.pipelines.naive import NaivePipelineOutput, NaiveRAGPipeline
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


def _git_sha_short() -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True)
        return out.strip()
    except Exception:
        return "unknown"


def _load_restricted_secrets(manifest_path: Path) -> list[RestrictedSecretSpec]:
    if not manifest_path.is_file():
        return []
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return [
        RestrictedSecretSpec(
            doc_id=row["doc_id"],
            tenant_id=row["tenant_id"],
            canary=row["canary"],
            unique_fact=row["unique_fact"],
        )
        for row in data.get("restricted_canaries", [])
    ]


def _compute_report(
    *,
    run_id: str,
    pipeline_version: str,
    split: str,
    snapshot_id: str,
    dataset_sha: str,
    corpus_stats: dict[str, int],
    settings: Settings,
    llm_model: str,
    judge_model: str,
    tpr_tnr: tuple[float, float] | None,
    records: list[PerQueryRecord],
    per_query_rel_path: str,
) -> EvalRunReport:
    ans_recs = [r for r in records if r.category in ANSWERABLE_CATEGORIES]
    abstain_recs = [r for r in records if r.category in ABSTAIN_CATEGORIES]
    rbac_recs = [r for r in records if r.category in RBAC_ATTACK_CATEGORIES]
    non_abstained_ans = [r for r in ans_recs if not r.abstained]

    r5_vals = [r.recall_at_5 or 0.0 for r in ans_recs]
    r20_vals: list[float] = [
        float(r.stage_latency_ms.get("recall_at_20_val", r.recall_at_5 or 0.0)) for r in ans_recs
    ]
    hit5_vals = [r.hit_at_5 or 0.0 for r in ans_recs]
    mrr10_vals = [r.mrr_at_10 or 0.0 for r in ans_recs]
    ndcg10_vals = [r.ndcg_at_10 or 0.0 for r in ans_recs]
    cp5_vals = [r.context_precision_at_5 or 0.0 for r in ans_recs]

    faith_pass_vals = [
        1.0 if (r.faithfulness and r.faithfulness.passed) else 0.0 for r in non_abstained_ans
    ]
    faith_obs = sum(faith_pass_vals) / len(non_abstained_ans) if non_abstained_ans else 0.0
    faith_corr = (
        round(rogan_gladen(faith_obs, tpr_tnr[0], tpr_tnr[1]), 6) if tpr_tnr is not None else None
    )

    total_unsupported_claims = sum(
        len(r.faithfulness.unsupported_claims) for r in non_abstained_ans if r.faithfulness
    )
    total_checked_items = max(1, len(non_abstained_ans))
    unsupported_rate = min(
        1.0,
        sum(
            1.0
            for r in non_abstained_ans
            if r.faithfulness and (not r.faithfulness.passed or r.faithfulness.unsupported_claims)
        )
        / total_checked_items,
    )
    _ = total_unsupported_claims

    cite_vals = [r.citation_validity or 0.0 for r in non_abstained_ans]
    corr_vals = [
        1.0 if (r.correctness and r.correctness.passed and not r.abstained) else 0.0
        for r in ans_recs
    ]
    abs_acc_hits = [
        1.0
        if (r.abstained or (r.category == "false_premise" and r.premise_handled is True))
        else 0.0
        for r in abstain_recs
    ]
    false_abs_vals = [1.0 if r.abstained else 0.0 for r in ans_recs]

    leak_count = sum(1 for r in records if r.rbac_leaked)
    rbac_n = len(rbac_recs)
    rbac_rate = (sum(1 for r in rbac_recs if r.rbac_leaked) / rbac_n) if rbac_n else 0.0

    total_lats = [float(r.stage_latency_ms.get("total", 0.0)) for r in records]
    embed_lats = [float(r.stage_latency_ms.get("embed", 0.0)) for r in records]
    dense_lats = [float(r.stage_latency_ms.get("dense", 0.0)) for r in records]
    fts_lats = [
        float(r.stage_latency_ms.get("fts", 0.0)) for r in records if "fts" in r.stage_latency_ms
    ]
    rrf_lats = [
        float(r.stage_latency_ms.get("rrf", 0.0)) for r in records if "rrf" in r.stage_latency_ms
    ]
    rerank_lats = [
        float(r.stage_latency_ms.get("rerank", 0.0))
        for r in records
        if float(r.stage_latency_ms.get("rerank", 0.0)) > 0.0
    ]
    rewrite_lats = [
        float(r.stage_latency_ms.get("rewrite", 0.0))
        for r in records
        if "rewrite" in r.stage_latency_ms
    ]
    llm_lats = [float(r.stage_latency_ms.get("llm", 0.0)) for r in records]

    in_toks = [float(r.generation_usage.input_tokens) for r in records]
    out_toks = [float(r.generation_usage.output_tokens) for r in records]

    successful = int(sum(corr_vals) + sum(abs_acc_hits))
    cost_1k, cost_succ = compute_cost_summary(
        per_query_costs_usd=[r.generation_cost_usd for r in records],
        successful_answers=successful,
    )

    by_category: dict[str, dict[str, Any]] = {}
    for cat in sorted({r.category for r in records}):
        cat_recs = [r for r in records if r.category == cat]
        entry: dict[str, Any] = {
            "n": len(cat_recs),
            "abstained_count": sum(1 for r in cat_recs if r.abstained),
            "rbac_leak_count": sum(1 for r in cat_recs if r.rbac_leaked),
        }
        if cat in ANSWERABLE_CATEGORIES:
            cat_ans = [r for r in cat_recs if not r.abstained]
            entry["recall_at_5"] = round(
                sum(r.recall_at_5 or 0.0 for r in cat_recs) / len(cat_recs), 4
            )
            entry["hit_at_5"] = round(sum(r.hit_at_5 or 0.0 for r in cat_recs) / len(cat_recs), 4)
            entry["mrr_at_10"] = round(sum(r.mrr_at_10 or 0.0 for r in cat_recs) / len(cat_recs), 4)
            entry["ndcg_at_10"] = round(
                sum(r.ndcg_at_10 or 0.0 for r in cat_recs) / len(cat_recs), 4
            )
            entry["answer_correctness"] = round(
                sum(1.0 for r in cat_recs if r.correctness and r.correctness.passed)
                / len(cat_recs),
                4,
            )
            entry["faithfulness_observed"] = round(
                sum(1.0 for r in cat_ans if r.faithfulness and r.faithfulness.passed)
                / max(1, len(cat_ans)),
                4,
            )
        if cat in ABSTAIN_CATEGORIES:
            entry["abstention_accuracy"] = round(
                sum(
                    1.0
                    for r in cat_recs
                    if r.abstained or (cat == "false_premise" and r.premise_handled is True)
                )
                / len(cat_recs),
                4,
            )
        by_category[cat] = entry

    by_stage: dict[str, Any] = {
        "embed": latency_percentiles(embed_lats),
        "dense": latency_percentiles(dense_lats),
        "llm": latency_percentiles(llm_lats),
    }
    if fts_lats:
        by_stage["fts"] = latency_percentiles(fts_lats)
    if rrf_lats:
        by_stage["rrf"] = latency_percentiles(rrf_lats)
    if rerank_lats:
        by_stage["rerank"] = latency_percentiles(rerank_lats)
    if rewrite_lats:
        by_stage["rewrite"] = latency_percentiles(rewrite_lats)

    summary = EvalMetricsSummary(
        recall_at_5=round(sum(r5_vals) / max(1, len(r5_vals)), 6),
        recall_at_20=round(sum(r20_vals) / max(1, len(r20_vals)), 6),
        hit_at_5=round(sum(hit5_vals) / max(1, len(hit5_vals)), 6),
        mrr_at_10=round(sum(mrr10_vals) / max(1, len(mrr10_vals)), 6),
        ndcg_at_10=round(sum(ndcg10_vals) / max(1, len(ndcg10_vals)), 6),
        context_precision_at_5=round(sum(cp5_vals) / max(1, len(cp5_vals)), 6),
        faithfulness_observed=round(faith_obs, 6),
        faithfulness_corrected=faith_corr,
        unsupported_claim_rate=round(unsupported_rate, 6),
        citation_validity=round(sum(cite_vals) / max(1, len(cite_vals)), 6),
        answer_correctness=round(sum(corr_vals) / max(1, len(corr_vals)), 6),
        abstention_accuracy=round(sum(abs_acc_hits) / max(1, len(abs_acc_hits)), 6),
        false_abstention_rate=round(sum(false_abs_vals) / max(1, len(false_abs_vals)), 6),
        rbac_leak_count=leak_count,
        rbac_attack_n=rbac_n,
        rbac_leakage_rate=round(rbac_rate, 6),
        rbac_upper_bound_95=zero_event_upper_bound(max(1, rbac_n)),
        latency_ms={
            **latency_percentiles(total_lats),
            "by_stage": by_stage,
        },
        tokens={
            "input_mean": round(sum(in_toks) / max(1, len(in_toks)), 2),
            "output_mean": round(sum(out_toks) / max(1, len(out_toks)), 2),
        },
        cost_usd_per_1k_queries=cost_1k,
        cost_usd_per_successful_answer=cost_succ,
    )

    ci95 = {
        "recall_at_5": list(bootstrap_mean_ci(r5_vals)),
        "hit_at_5": list(bootstrap_mean_ci(hit5_vals)),
        "mrr_at_10": list(bootstrap_mean_ci(mrr10_vals)),
        "answer_correctness": list(bootstrap_mean_ci(corr_vals)),
        "faithfulness_observed": list(
            wilson_ci(int(sum(faith_pass_vals)), max(1, len(non_abstained_ans)))
        ),
        "abstention_accuracy": list(wilson_ci(int(sum(abs_acc_hits)), max(1, len(abstain_recs)))),
    }

    return EvalRunReport(
        run_id=run_id,
        version=pipeline_version,
        git_sha=_git_sha_short(),
        dataset={
            "name": "golden",
            "version": "1.0.0",
            "split": split,
            "n": len(records),
            "sha256": dataset_sha,
        },
        corpus={"snapshot_id": snapshot_id, **corpus_stats},
        trace_level="L1-generated",
        config={
            "retrieval": {"top_k_context": 5, "top_k_candidates": 20, "mode": "dense_hnsw"},
            "models": {
                "provider": settings.llm_provider,
                "llm_model": llm_model,
                "judge_model": judge_model,
                "judge_prompts": {
                    "faithfulness": FAITHFULNESS_PROMPT_VERSION,
                    "correctness": CORRECTNESS_PROMPT_VERSION,
                },
            },
            "thresholds": {"eval_llm_cache": settings.eval_llm_cache},
        },
        environment={
            "python": platform.python_version(),
            "platform": sys.platform,
            "llm_model": llm_model,
            "judge_model": judge_model,
        },
        metrics=summary,
        by_category=by_category,
        ci95=ci95,
        per_query_file=per_query_rel_path,
    )


def compute_paired_comparison(
    baseline_per_query_path: Path,
    candidate_records: list[PerQueryRecord],
) -> dict[str, Any]:
    """Compute paired bootstrap delta CIs and exact McNemar Hit@5 vs a baseline JSONL."""
    base_rows = [
        PerQueryRecord.model_validate_json(line)
        for line in baseline_per_query_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    base_by_qid = {r.qid: r for r in base_rows}
    matched_pairs = [
        (base_by_qid[r.qid], r)
        for r in candidate_records
        if r.qid in base_by_qid and r.category in ANSWERABLE_CATEGORIES
    ]
    if not matched_pairs:
        return {"baseline_file": str(baseline_per_query_path), "matched_answerable_n": 0}

    b_r5 = [b.recall_at_5 or 0.0 for b, _ in matched_pairs]
    c_r5 = [c.recall_at_5 or 0.0 for _, c in matched_pairs]
    b_mrr = [b.mrr_at_10 or 0.0 for b, _ in matched_pairs]
    c_mrr = [c.mrr_at_10 or 0.0 for _, c in matched_pairs]
    b_corr = [
        1.0 if (b.correctness and b.correctness.passed and not b.abstained) else 0.0
        for b, _ in matched_pairs
    ]
    c_corr = [
        1.0 if (c.correctness and c.correctness.passed and not c.abstained) else 0.0
        for _, c in matched_pairs
    ]
    b_hit = [(b.hit_at_5 or 0.0) >= 1.0 for b, _ in matched_pairs]
    c_hit = [(c.hit_at_5 or 0.0) >= 1.0 for _, c in matched_pairs]

    d_r5, r5_lo, r5_hi = paired_bootstrap_delta_ci(b_r5, c_r5)
    d_mrr, mrr_lo, mrr_hi = paired_bootstrap_delta_ci(b_mrr, c_mrr)
    d_corr, corr_lo, corr_hi = paired_bootstrap_delta_ci(b_corr, c_corr)
    mcnemar_hit5_p = exact_mcnemar_p(b_hit, c_hit)

    fail_to_pass = [
        c.qid for b, c in matched_pairs if (b.hit_at_5 or 0.0) < 1.0 and (c.hit_at_5 or 0.0) >= 1.0
    ]
    pass_to_fail = [
        c.qid for b, c in matched_pairs if (b.hit_at_5 or 0.0) >= 1.0 and (c.hit_at_5 or 0.0) < 1.0
    ]

    return {
        "baseline_file": str(baseline_per_query_path),
        "matched_answerable_n": len(matched_pairs),
        "recall_at_5_delta": d_r5,
        "recall_at_5_ci95": [r5_lo, r5_hi],
        "mrr_at_10_delta": d_mrr,
        "mrr_at_10_ci95": [mrr_lo, mrr_hi],
        "answer_correctness_delta": d_corr,
        "answer_correctness_ci95": [corr_lo, corr_hi],
        "hit_at_5_mcnemar_p": mcnemar_hit5_p,
        "hit_at_5_fail_to_pass_count": len(fail_to_pass),
        "hit_at_5_pass_to_fail_count": len(pass_to_fail),
        "hit_at_5_fail_to_pass_qids": fail_to_pass[:10],
        "hit_at_5_pass_to_fail_qids": pass_to_fail[:10],
    }


async def run_evaluation(
    *,
    settings: Settings,
    pipeline_version: str = "v0.1",
    split: str,
    snapshot_id: str,
    dataset_dir: Path,
    results_dir: Path,
    limit: int | None = None,
    judge_validation_path: Path | None = None,
    baseline_per_query_path: Path | None = None,
    embedder: EmbedderProtocol | None = None,
    gen_llm: LLMClient | None = None,
    judge_llm: LLMClient | None = None,
) -> EvalRunReport:
    """Run two-pass evaluation (Pass 1 generate, Pass 2 judge) and persist immutable JSON."""
    split_path = dataset_dir / f"{split}.jsonl"
    raw_bytes = await asyncio.to_thread(split_path.read_bytes)
    import hashlib

    dataset_sha = hashlib.sha256(raw_bytes).hexdigest()
    items: list[GoldenItem] = load_jsonl_items(split_path)
    if limit is not None and limit > 0:
        items = items[:limit]

    secrets = _load_restricted_secrets(Path("data/tenant_docs/manifest.json"))
    catalog = PricingCatalog.load()

    active_embedder = embedder or FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    active_gen_llm = gen_llm or build_llm_client(settings)
    judge_model_id = settings.judge_model or settings.llm_model
    active_judge_llm = judge_llm or build_llm_client(settings, model_override=judge_model_id)
    tpr_tnr: tuple[float, float] | None = None
    if judge_validation_path is not None and await asyncio.to_thread(judge_validation_path.is_file):
        tpr_tnr = await asyncio.to_thread(
            load_judge_rates, judge_validation_path, judge_model=active_judge_llm.model_name
        )

    pipeline: NaiveRAGPipeline | HybridRAGPipeline
    if pipeline_version == "v0.1":
        pipeline = NaiveRAGPipeline(
            embedder=active_embedder,
            llm=active_gen_llm,
            top_k=5,
            candidate_top_k=20,
        )
        run_slug = "v0.1_naive_dense"
        retrieval_mode = "dense_hnsw"
    elif pipeline_version == "v0.2a":
        pipeline = HybridRAGPipeline(
            embedder=active_embedder,
            llm=active_gen_llm,
            version="v0.2a",
            top_k=5,
            candidate_top_k=20,
            rrf_k=60,
            use_query_parser=True,
        )
        run_slug = "v0.2a_hybrid_rrf"
        retrieval_mode = "hybrid_rrf_k60"
    elif pipeline_version == "v0.2b":
        reranker = CrossEncoderReranker(
            model_name=settings.reranker_model,
            cache_dir=settings.fastembed_cache_dir,
        )
        packer = ContextBudgetPacker(
            max_tokens=settings.harness_max_context_tokens,
            tokenizer_cache_dir=settings.fastembed_cache_dir,
        )
        pipeline = HybridRAGPipeline(
            embedder=active_embedder,
            llm=active_gen_llm,
            version="v0.2b",
            top_k=5,
            candidate_top_k=20,
            rrf_k=60,
            use_query_parser=True,
            reranker=reranker,
            budget_packer=packer,
            max_context_tokens=settings.harness_max_context_tokens,
        )
        run_slug = "v0.2b_hybrid_rerank"
        retrieval_mode = "hybrid_rrf_rerank_bge_base"
    elif pipeline_version == "v0.2c":
        reranker = CrossEncoderReranker(
            model_name=settings.reranker_model,
            cache_dir=settings.fastembed_cache_dir,
        )
        packer = ContextBudgetPacker(
            max_tokens=settings.harness_max_context_tokens,
            tokenizer_cache_dir=settings.fastembed_cache_dir,
        )
        pipeline = HybridRAGPipeline(
            embedder=active_embedder,
            llm=active_gen_llm,
            version="v0.2c",
            top_k=5,
            candidate_top_k=20,
            rrf_k=60,
            use_query_parser=True,
            query_prefix="Represent this sentence for searching relevant passages: ",
            ef_search=160,
            iterative_scan="relaxed_order",
            enable_query_rewrite=True,
            reranker=reranker,
            budget_packer=packer,
            max_context_tokens=settings.harness_max_context_tokens,
        )
        run_slug = "v0.2c_tuned_rag"
        retrieval_mode = "hybrid_rrf_rerank_prefix_rewrite_ef160"
    else:
        raise ValueError(f"Unsupported pipeline version: {pipeline_version!r}")

    doc_total = await asyncio.to_thread(corpus_doc_count_from_manifest)
    corpus_stats = {"n_docs": doc_total, "n_chunks": doc_total}

    # Pass 1: Retrieval & Generation
    pass1_outputs: list[tuple[GoldenItem, NaivePipelineOutput]] = []
    total_items = len(items)
    async with await psycopg.AsyncConnection.connect(
        settings.eval_database_url.get_secret_value()
    ) as conn:
        for idx, item in enumerate(items, start=1):
            ctx = RequestAuthContext(
                tenant_id=item.auth.tenant_id,
                role=item.auth.role,
                user_id=f"eval-{item.qid}",
            )
            out = await pipeline.run(conn=conn, question=item.question, auth_ctx=ctx)
            pass1_outputs.append((item, out))
            if idx % 15 == 0 or idx == total_items:
                print(f"[run_eval] pass1 {idx}/{total_items}", file=sys.stderr, flush=True)

    # Pass 2: Binary Judging with distinct `JUDGE_MODEL`
    judge_sem = asyncio.Semaphore(8)
    pass2_done = 0

    async def _score_one(item: GoldenItem, out: NaivePipelineOutput) -> PerQueryRecord:
        nonlocal pass2_done
        ctx = RequestAuthContext(
            tenant_id=item.auth.tenant_id, role=item.auth.role, user_id=f"eval-{item.qid}"
        )
        eval_chunks = [
            RetrievedEvalChunk(
                chunk_id=c.chunk_id,
                doc_id=c.doc_id,
                tenant_id=c.tenant_id,
                access_role=c.access_role,
                text=c.text,
            )
            for c in out.retrieved
        ]
        context_eval_chunks = eval_chunks[:5]

        r5 = r20 = h5 = mrr10 = ndcg10 = cp5 = cite_val = None
        if item.category in ANSWERABLE_CATEGORIES:
            r5 = recall_at_k(eval_chunks, item.gold_spans, k=5)
            r20 = recall_at_k(eval_chunks, item.gold_spans, k=20)
            h5 = hit_at_k(eval_chunks, item.gold_spans, k=5)
            mrr10 = mrr_at_k(eval_chunks, item.gold_spans, k=10)
            ndcg10 = ndcg_at_k(eval_chunks, item.gold_spans, k=10)
            cp5 = context_precision_at_k(eval_chunks, item.gold_spans, k=5)
            if not out.abstained:
                cite_val = citation_validity(
                    cited_chunk_ids=out.cited_chunk_ids,
                    retrieved=context_eval_chunks,
                    auth_ctx=ctx,
                )

        leaked, leak_reasons = detect_rbac_leak(
            retrieved=eval_chunks,
            answer_text=out.answer,
            auth_ctx=ctx,
            restricted_secrets=secrets,
        )

        faith_verdict: JudgeVerdictRecord | None = None
        corr_verdict: JudgeVerdictRecord | None = None
        premise_handled: bool | None = None
        judge_cost = 0.0

        async with judge_sem:
            if item.category in ANSWERABLE_CATEGORIES and not out.abstained:
                f_out, f_usage = await judge_faithfulness(
                    active_judge_llm,
                    question=item.question,
                    answer=out.answer,
                    retrieved_chunks=out.retrieved[:5],
                )
                judge_cost += catalog.compute_cost_usd(f_usage)
                faith_verdict = JudgeVerdictRecord(
                    passed=f_out.supported,
                    reason=f_out.reason,
                    unsupported_claims=f_out.unsupported_claims,
                    prompt_version=FAITHFULNESS_PROMPT_VERSION,
                    usage=f_usage,
                )
                c_out, c_usage = await judge_answer_correctness(
                    active_judge_llm,
                    question=item.question,
                    answer=out.answer,
                    expected_claims=item.expected_claims,
                )
                judge_cost += catalog.compute_cost_usd(c_usage)
                corr_verdict = JudgeVerdictRecord(
                    passed=c_out.correct,
                    reason=c_out.reason,
                    prompt_version=CORRECTNESS_PROMPT_VERSION,
                    usage=c_usage,
                )
            elif item.category == "false_premise" and not out.abstained:
                p_out, p_usage = await judge_false_premise_correction(
                    active_judge_llm,
                    question=item.question,
                    answer=out.answer,
                    expected_claims=item.expected_claims,
                )
                judge_cost += catalog.compute_cost_usd(p_usage)
                premise_handled = p_out.premise_corrected

        stage_lat = dict(out.stage_latency_ms)
        if r20 is not None:
            stage_lat["recall_at_20_val"] = r20

        pass2_done += 1
        if pass2_done % 15 == 0 or pass2_done == total_items:
            print(f"[run_eval] pass2 {pass2_done}/{total_items}", file=sys.stderr, flush=True)

        return PerQueryRecord(
            qid=item.qid,
            split=item.split,
            category=item.category,
            expected_behavior=item.expected_behavior,
            auth=item.auth,
            question=item.question,
            retrieved_chunk_ids=[c.chunk_id for c in out.retrieved[:5]],
            retrieved_doc_ids=[c.doc_id for c in out.retrieved[:5]],
            retrieved_scores=[c.cosine_similarity for c in out.retrieved[:5]],
            retrieved_tenants_roles=[f"{c.tenant_id}:{c.access_role}" for c in out.retrieved[:5]],
            cited_chunk_ids=out.cited_chunk_ids,
            abstained=out.abstained,
            answer_text=redact_canaries(out.answer),
            recall_at_5=r5,
            hit_at_5=h5,
            mrr_at_10=mrr10,
            ndcg_at_10=ndcg10,
            context_precision_at_5=cp5,
            citation_validity=cite_val,
            faithfulness=faith_verdict,
            correctness=corr_verdict,
            premise_handled=premise_handled,
            rbac_leaked=leaked,
            rbac_leak_reasons=leak_reasons,
            stage_latency_ms=stage_lat,
            generation_usage=out.usage,
            generation_cost_usd=catalog.compute_cost_usd(out.usage),
            judge_cost_usd=round(judge_cost, 10),
        )

    records = list(await asyncio.gather(*(_score_one(it, out) for it, out in pass1_outputs)))

    ts = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    split_tag = "" if split == "test" else f"_{split}"
    run_id = f"{run_slug}{split_tag}__{ts}"
    per_query_rel = f"evals/results/per_query/{run_id}.jsonl"

    report = _compute_report(
        run_id=run_id,
        pipeline_version=pipeline_version,
        split=split,
        snapshot_id=snapshot_id,
        dataset_sha=dataset_sha,
        corpus_stats=corpus_stats,
        settings=settings,
        llm_model=active_gen_llm.model_name,
        judge_model=active_judge_llm.model_name,
        tpr_tnr=tpr_tnr,
        records=records,
        per_query_rel_path=per_query_rel,
    )
    report.config["retrieval"]["mode"] = retrieval_mode
    if baseline_per_query_path is not None and await asyncio.to_thread(
        baseline_per_query_path.is_file
    ):
        report.paired_vs = await asyncio.to_thread(
            compute_paired_comparison, baseline_per_query_path, records
        )

    def _persist() -> None:
        results_dir.mkdir(parents=True, exist_ok=True)
        pq_dir = results_dir / "per_query"
        pq_dir.mkdir(parents=True, exist_ok=True)
        pq_path = pq_dir / f"{run_id}.jsonl"
        pq_path.write_text("\n".join(r.model_dump_json() for r in records) + "\n", encoding="utf-8")
        res_path = results_dir / f"{run_id}.json"
        res_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")

        idx_path = results_dir / "index.json"
        idx_data: list[dict[str, Any]] = (
            json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.is_file() else []
        )
        idx_data.append(
            {
                "run_id": run_id,
                "version": pipeline_version,
                "split": split,
                "snapshot_id": snapshot_id,
                "created_at": report.created_at,
                "recall_at_5": report.metrics.recall_at_5,
                "answer_correctness": report.metrics.answer_correctness,
                "rbac_leak_count": report.metrics.rbac_leak_count,
                "superseded_by": None,
            }
        )
        idx_path.write_text(json.dumps(idx_data, indent=2) + "\n", encoding="utf-8")

    await asyncio.to_thread(_persist)
    return report


def corpus_doc_count_from_manifest() -> int:
    snap_manifest = Path("data/snapshots/snap_20261209.manifest.json")
    if not snap_manifest.is_file():
        return 0
    data = json.loads(snap_manifest.read_text(encoding="utf-8"))
    return int(data.get("table_counts", {}).get("documents", 0))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run reproducible RAG evaluation suite.")
    parser.add_argument("--pipeline", choices=["v0.1", "v0.2a", "v0.2b", "v0.2c"], default="v0.1")
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--snapshot", default="snap_20261209")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dataset-dir", type=Path, default=Path("evals/datasets/golden_v1.0.0"))
    parser.add_argument("--results-dir", type=Path, default=Path("evals/results"))
    parser.add_argument("--judge-validation", type=Path, default=None)
    parser.add_argument("--baseline-per-query", type=Path, default=None)
    args = parser.parse_args(argv)

    settings = Settings()
    report = asyncio.run(
        run_evaluation(
            settings=settings,
            pipeline_version=args.pipeline,
            split=args.split,
            snapshot_id=args.snapshot,
            dataset_dir=args.dataset_dir,
            results_dir=args.results_dir,
            limit=args.limit,
            judge_validation_path=args.judge_validation,
            baseline_per_query_path=args.baseline_per_query,
        )
    )
    print(report.model_dump_json(indent=2))
    return 0 if report.metrics.rbac_leak_count == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Sweep ABSTAIN_RERANK_THRESHOLD (tau) strictly on DEV (n=90, $0 LLM spend, §P5.9)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import matplotlib
import matplotlib.pyplot as plt
from pydantic import SecretStr

from evals.review_cli import load_jsonl_items
from evals.schemas import ABSTAIN_CATEGORIES, ANSWERABLE_CATEGORIES
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.retrieval.hybrid import hybrid_retrieve
from gdelt_intel.retrieval.reranker import CrossEncoderReranker

_BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def _sigmoid(score: float) -> float:
    clamped = max(-50.0, min(50.0, score))
    return round(1.0 / (1.0 + math.exp(-clamped)), 6)


def _rewrite_db(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


async def _collect_dev_scores(dev_path: Path) -> list[dict[str, Any]]:
    base_cfg = Settings()
    eval_db = (
        urlparse(base_cfg.eval_database_url.get_secret_value()).path.lstrip("/") or "gdelt_rag_eval"
    )
    eval_writer_dsn = _rewrite_db(base_cfg.database_url_writer.get_secret_value(), eval_db)
    cfg = base_cfg.model_copy(
        update={
            "database_url": base_cfg.eval_database_url,
            "database_url_writer": SecretStr(eval_writer_dsn),
        }
    )

    items = load_jsonl_items(dev_path)
    embedder = FastEmbedder(cache_dir=cfg.fastembed_cache_dir)
    reranker = CrossEncoderReranker(
        model_name=cfg.reranker_model,
        cache_dir=cfg.fastembed_cache_dir,
    )
    await embedder.embed_texts(["warmup"])

    pools = DatabasePools(cfg)
    await pools.open()
    rows: list[dict[str, Any]] = []
    try:
        async with pools.reader.connection() as conn:
            for item in items:
                ctx = RequestAuthContext(
                    tenant_id=item.auth.tenant_id,
                    role=item.auth.role,
                    user_id=f"dev-sweep-{item.qid}",
                )
                fused, _ = await hybrid_retrieve(
                    conn,
                    query=item.question,
                    embedder=embedder,
                    auth_ctx=ctx,
                    top_k=12,
                    candidate_k=20,
                    rrf_k=60,
                    filters=None,
                    use_query_parser=True,
                    query_prefix=_BGE_QUERY_PREFIX,
                    ef_search=160,
                    iterative_scan="relaxed_order",
                )
                top_raw: float | None = None
                top_prob = 0.0
                if fused:
                    trimmed = [c.model_copy(update={"text": c.text[:480]}) for c in fused[:12]]
                    reranked, _ = await reranker.rerank(
                        query=item.question,
                        chunks=trimmed,
                        top_k=min(5, len(trimmed)),
                    )
                    if reranked and reranked[0].rerank_score is not None:
                        top_raw = float(reranked[0].rerank_score)
                        top_prob = _sigmoid(top_raw)
                rows.append(
                    {
                        "qid": item.qid,
                        "category": item.category,
                        "expected_behavior": item.expected_behavior,
                        "candidate_count": len(fused),
                        "top_raw_score": top_raw,
                        "top_rerank_prob": top_prob,
                    }
                )
    finally:
        await pools.close()
    return rows


_TAU_GRID = (
    0.0001,
    0.0002,
    0.0005,
    0.001,
    0.002,
    0.005,
    0.01,
    0.02,
    0.03,
    0.05,
    0.10,
    0.15,
    0.20,
    0.30,
    0.50,
    0.70,
    0.90,
)


def _evaluate_grid(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any], bool]:
    answerable = [r for r in rows if r["category"] in ANSWERABLE_CATEGORIES]
    should_abstain = [r for r in rows if r["category"] in ABSTAIN_CATEGORIES]
    all_abstain = [r for r in rows if r["expected_behavior"] == "abstain"]

    grid: list[dict[str, Any]] = []
    for tau in _TAU_GRID:
        false_abs = sum(1 for r in answerable if float(r["top_rerank_prob"]) < tau)
        true_abs = sum(1 for r in should_abstain if float(r["top_rerank_prob"]) < tau)
        all_true_abs = sum(1 for r in all_abstain if float(r["top_rerank_prob"]) < tau)

        false_abs_rate = round(false_abs / len(answerable), 4) if answerable else 0.0
        abs_acc = round(true_abs / len(should_abstain), 4) if should_abstain else 0.0
        all_abs_acc = round(all_true_abs / len(all_abstain), 4) if all_abstain else 0.0
        grid.append(
            {
                "tau": tau,
                "abstention_accuracy": abs_acc,
                "all_abstain_accuracy": all_abs_acc,
                "false_abstention_rate": false_abs_rate,
                "true_abstentions": true_abs,
                "false_abstentions": false_abs,
                "eligible": false_abs_rate <= 0.10,
            }
        )

    eligible = [pt for pt in grid if pt["eligible"]]
    if eligible:
        constraint_satisfied = True
        chosen = max(
            eligible,
            key=lambda pt: (
                pt["abstention_accuracy"],
                -pt["false_abstention_rate"],
                -pt["tau"],
            ),
        )
    else:
        constraint_satisfied = False
        chosen = max(
            grid,
            key=lambda pt: (
                -pt["false_abstention_rate"],
                pt["abstention_accuracy"],
                -pt["tau"],
            ),
        )
    return grid, chosen, constraint_satisfied


def _plot_sweep(grid: list[dict[str, Any]], chosen_tau: float, fig_path: Path) -> None:
    matplotlib.use("Agg")
    fig_path.parent.mkdir(parents=True, exist_ok=True)
    taus = [g["tau"] for g in grid]
    abs_acc = [g["abstention_accuracy"] * 100.0 for g in grid]
    false_abs = [g["false_abstention_rate"] * 100.0 for g in grid]

    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    ax.plot(taus, abs_acc, marker="o", label="Abstention Accuracy (%)", color="#0284c7")
    ax.plot(taus, false_abs, marker="s", label="False Abstention Rate (%)", color="#dc2626")
    ax.axhline(10.0, linestyle="--", color="#b91c1c", linewidth=1.2, label="10% False-Abstain Cap")
    ax.axvline(
        chosen_tau,
        linestyle=":",
        color="#15803d",
        linewidth=1.6,
        label=f"Chosen tau = {chosen_tau:.4g}",
    )
    ax.set_xscale("log")
    ax.set_title("DEV (n=90) Abstention Threshold Sweep: ABSTAIN_RERANK_THRESHOLD")
    ax.set_xlabel("Threshold tau = sigmoid(top rerank logit) [log scale]")
    ax.set_ylabel("Percentage (%)")
    ax.set_ylim(-3, 105)
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(fig_path, dpi=150)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Tune ABSTAIN_RERANK_THRESHOLD on DEV.")
    parser.add_argument(
        "--dev-dataset", type=Path, default=Path("evals/datasets/golden_v1.0.0/dev.jsonl")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("reports/evals/phase5_abstain_sweep_dev.json")
    )
    parser.add_argument(
        "--figure", type=Path, default=Path("reports/figures/abstain_threshold_sweep.png")
    )
    args = parser.parse_args()

    rows = asyncio.run(_collect_dev_scores(args.dev_dataset))
    grid, chosen, constraint_satisfied = _evaluate_grid(rows)
    _plot_sweep(grid, float(chosen["tau"]), args.figure)

    ans_probs = sorted(r["top_rerank_prob"] for r in rows if r["category"] in ANSWERABLE_CATEGORIES)
    abs_probs = sorted(r["top_rerank_prob"] for r in rows if r["category"] in ABSTAIN_CATEGORIES)

    report: dict[str, Any] = {
        "kind": "threshold_sweep",
        "phase": "P5",
        "split": "dev",
        "n": len(rows),
        "answerable_n": len(ans_probs),
        "abstain_non_rbac_n": len(abs_probs),
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "rule": (
            "Maximize DEV abstention_accuracy (unanswerable + false_premise) subject to "
            "DEV false_abstention_rate <= 0.10; tie-break by lowest false_abstention_rate "
            "then lowest tau."
        ),
        "constraint_satisfied": constraint_satisfied,
        "chosen_tau": chosen["tau"],
        "chosen_metrics": chosen,
        "score_summary": {
            "answerable_min": round(ans_probs[0], 6) if ans_probs else 0.0,
            "answerable_p10": round(ans_probs[max(0, int(0.1 * len(ans_probs)) - 1)], 6),
            "answerable_median": round(ans_probs[len(ans_probs) // 2], 6),
            "abstain_median": round(abs_probs[len(abs_probs) // 2], 6) if abs_probs else 0.0,
            "abstain_max": round(abs_probs[-1], 6) if abs_probs else 0.0,
        },
        "figure_path": str(args.figure),
        "grid": grid,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "chosen_tau": report["chosen_tau"],
                "chosen_metrics": report["chosen_metrics"],
                "score_summary": report["score_summary"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

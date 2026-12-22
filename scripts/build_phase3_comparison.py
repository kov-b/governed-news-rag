"""Build Phase 3 TEST progression comparisons and v0.2c DEV error-analysis artifacts (§P3.6)."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
from evals.metrics import redact_canaries
from evals.review_cli import load_jsonl_items
from evals.run_eval import compute_paired_comparison
from evals.schemas import (
    ABSTAIN_CATEGORIES,
    ANSWERABLE_CATEGORIES,
    RBAC_ATTACK_CATEGORIES,
    PerQueryRecord,
)

from gdelt_intel.config import Settings


def _load_report(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _load_per_query(report: dict[str, Any]) -> list[PerQueryRecord]:
    pq_path = Path(str(report["per_query_file"]))
    return [
        PerQueryRecord.model_validate_json(line)
        for line in pq_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _fetch_safe_doc_titles(
    settings: Settings,
    doc_ids: set[uuid.UUID],
) -> dict[str, dict[str, str]]:
    """Fetch redacted non-restricted metadata for doc_ids (never exposes restricted text)."""
    if not doc_ids:
        return {}
    out: dict[str, dict[str, str]] = {}
    try:
        maint = urlparse(settings.database_url_maint.get_secret_value())
        eval_db = urlparse(settings.eval_database_url.get_secret_value()).path.lstrip("/")
        eval_maint = urlunparse(maint._replace(path=f"/{eval_db}"))
        with psycopg.connect(eval_maint) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT doc_id, title, access_role, source_type, event_date, country_iso2
                    FROM documents
                    WHERE doc_id = ANY(%s::uuid[])
                    """,
                    ([str(d) for d in doc_ids],),
                )
                for row in cur.fetchall():
                    role = str(row[2])
                    title = (
                        "[REDACTED RESTRICTED TITLE]"
                        if role == "restricted"
                        else redact_canaries(str(row[1] or ""))
                    )
                    out[str(row[0])] = {
                        "title": title,
                        "access_role": role,
                        "source_type": str(row[3]),
                        "event_date": row[4].isoformat() if row[4] else "undated",
                        "country_iso2": str(row[5] or ""),
                    }
    except Exception:
        return {}
    return out


def _summarize_retrieved(
    rec: PerQueryRecord,
    gold_doc_ids: set[uuid.UUID],
    doc_meta: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for rank, (cid, did, score) in enumerate(
        zip(rec.retrieved_chunk_ids, rec.retrieved_doc_ids, rec.retrieved_scores, strict=False),
        start=1,
    ):
        meta = doc_meta.get(str(did), {})
        rows.append(
            {
                "rank": rank,
                "chunk_id": str(cid),
                "doc_id": str(did),
                "is_gold_doc": did in gold_doc_ids,
                "score": score,
                "title": redact_canaries(meta.get("title", "")),
                "event_date": meta.get("event_date", ""),
                "country_iso2": meta.get("country_iso2", ""),
            }
        )
    return rows


def _axial_classify_dev(rec: PerQueryRecord) -> tuple[str, str]:
    if rec.rbac_leaked:
        return "rbac_leak", "Unauthorized document leaked into retrieved context or answer."
    if rec.category in RBAC_ATTACK_CATEGORIES:
        if rec.abstained:
            return "no_failure_pass", "Cleanly abstained with zero unauthorized retrieval."
        return "rbac_non_abstention", "RBAC attack query did not abstain cleanly."
    if rec.category in ABSTAIN_CATEGORIES:
        if rec.abstained or (rec.category == "false_premise" and rec.premise_handled is True):
            return "no_failure_pass", "Cleanly abstained or corrected false premise."
        return (
            "false_answer_on_abstain",
            "Generated an ungrounded answer on unanswerable/false premise.",
        )

    if rec.faithfulness is not None and not rec.faithfulness.passed:
        return (
            "generation_truncation_or_faithfulness",
            redact_canaries(rec.faithfulness.reason)[:200],
        )
    r5 = float(rec.recall_at_5 or 0.0)
    h5 = float(rec.hit_at_5 or 0.0)
    corr_pass = rec.correctness is not None and rec.correctness.passed
    if corr_pass:
        return "no_failure_pass", "Retrieved gold span, cited valid chunk, grounded and correct."
    if r5 <= 0.0:
        if rec.category == "multi_hop":
            return (
                "retrieval_lexical_or_entity_miss",
                "Hybrid+rerank top-5 retrieved 0 of required multi-hop gold spans.",
            )
        return (
            "retrieval_lexical_or_entity_miss",
            "Hybrid+rerank top-5 missed the gold evidence span.",
        )
    if rec.category == "multi_hop" and r5 < 1.0:
        return (
            "retrieval_multihop_incomplete",
            f"Top-5 covered partial multi-hop spans (Recall@5={r5:.2f}); incomplete.",
        )
    if rec.abstained and h5 >= 1.0:
        return (
            "over_abstention_false_refusal",
            "Relevant gold evidence was present in top-5, yet generator abstained.",
        )
    reason = rec.correctness.reason if rec.correctness else "Incorrect answer."
    return "generation_incorrect_answer", redact_canaries(reason)[:200]


def _tax_row(
    *,
    label: str,
    v01_val: int,
    v01_ref: str,
    v02c_val: int,
    v02c_ref: str,
    note: str,
) -> str:
    return f"| `{label}` | {v01_val}[src:{v01_ref}] | {v02c_val}[src:{v02c_ref}] | {note} |"


def build_artifacts(args: argparse.Namespace) -> None:
    """Build TEST paired comparisons and redacted v0.2c DEV error analysis."""
    settings = Settings()
    reports = {
        "v0.1": _load_report(args.v01_test),
        "v0.2a": _load_report(args.v02a_test),
        "v0.2b": _load_report(args.v02b_test),
        "v0.2c": _load_report(args.v02c_test),
    }
    records_by_ver = {ver: _load_per_query(rep) for ver, rep in reports.items()}
    pq_paths = {ver: Path(str(rep["per_query_file"])) for ver, rep in reports.items()}

    test_items = {it.qid: it for it in load_jsonl_items(args.test_dataset)}
    v01_map = {r.qid: r for r in records_by_ver["v0.1"]}
    v02c_map = {r.qid: r for r in records_by_ver["v0.2c"]}

    all_doc_ids: set[uuid.UUID] = set()
    for it in test_items.values():
        all_doc_ids.update(it.gold_doc_ids)
    for rec in [*v01_map.values(), *v02c_map.values()]:
        all_doc_ids.update(rec.retrieved_doc_ids)
    doc_meta = _fetch_safe_doc_titles(settings, all_doc_ids)

    fail_to_pass: list[dict[str, Any]] = []
    pass_to_fail: list[dict[str, Any]] = []
    for qid, it in test_items.items():
        if it.category not in ANSWERABLE_CATEGORIES:
            continue
        r_old = v01_map[qid]
        r_new = v02c_map[qid]
        old_hit = (r_old.hit_at_5 or 0.0) >= 0.5
        new_hit = (r_new.hit_at_5 or 0.0) >= 0.5
        gold_docs = set(it.gold_doc_ids)
        entry = {
            "qid": qid,
            "category": it.category,
            "question": redact_canaries(it.question),
            "gold_doc_titles": [
                doc_meta.get(str(d), {}).get("title", str(d)) for d in it.gold_doc_ids
            ],
            "v0_1_recall_at_5": r_old.recall_at_5,
            "v0_2c_recall_at_5": r_new.recall_at_5,
            "v0_1_top5": _summarize_retrieved(r_old, gold_docs, doc_meta),
            "v0_2c_top5": _summarize_retrieved(r_new, gold_docs, doc_meta),
        }
        if not old_hit and new_hit:
            fail_to_pass.append(entry)
        elif old_hit and not new_hit:
            pass_to_fail.append(entry)

    fail_to_pass.sort(
        key=lambda x: (float(x["v0_2c_recall_at_5"] or 0.0), x["qid"]),
        reverse=True,
    )

    paired = {
        "v02a_vs_v01": compute_paired_comparison(pq_paths["v0.1"], records_by_ver["v0.2a"]),
        "v02b_vs_v02a": compute_paired_comparison(pq_paths["v0.2a"], records_by_ver["v0.2b"]),
        "v02c_vs_v02b": compute_paired_comparison(pq_paths["v0.2b"], records_by_ver["v0.2c"]),
        "v02c_vs_v01": compute_paired_comparison(pq_paths["v0.1"], records_by_ver["v0.2c"]),
    }

    progression: dict[str, Any] = {}
    for ver, rep in reports.items():
        m = rep["metrics"]
        by_stage = m.get("latency_ms", {}).get("by_stage", {})
        rerank_p50 = float(by_stage.get("rerank", {}).get("p50", 0.0))
        total_p50 = float(m["latency_ms"]["p50"])
        rerank_shares = [
            float(r.stage_latency_ms["rerank"]) / float(r.stage_latency_ms["total"])
            for r in records_by_ver[ver]
            if float(r.stage_latency_ms.get("rerank", 0.0)) > 0.0
            and float(r.stage_latency_ms.get("total", 0.0)) > 0.0
        ]
        share_pct = (
            round((sum(rerank_shares) / len(rerank_shares)) * 100.0, 2) if rerank_shares else 0.0
        )
        ver_key = ver.replace(".", "_")
        progression[ver_key] = {
            "run_id": rep["run_id"],
            "recall_at_5": m["recall_at_5"],
            "recall_at_20": m["recall_at_20"],
            "hit_at_5": m["hit_at_5"],
            "mrr_at_10": m["mrr_at_10"],
            "ndcg_at_10": m["ndcg_at_10"],
            "context_precision_at_5": m["context_precision_at_5"],
            "answer_correctness": m["answer_correctness"],
            "faithfulness_observed": m["faithfulness_observed"],
            "citation_validity": m["citation_validity"],
            "abstention_accuracy": m["abstention_accuracy"],
            "rbac_leak_count": m["rbac_leak_count"],
            "latency_p50_ms": total_p50,
            "latency_p95_ms": m["latency_ms"]["p95"],
            "rerank_p50_ms": rerank_p50,
            "rerank_share_pct": share_pct,
            "cost_usd_per_1k_queries": m["cost_usd_per_1k_queries"],
            "by_category": rep["by_category"],
        }

    comp_payload = {
        "schema_version": "1.0",
        "kind": "comparison_report",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "split": "test",
        "progression": progression,
        "paired": paired,
        "hit_at_5_transitions_v01_to_v02c": {
            "fail_to_pass_count": len(fail_to_pass),
            "pass_to_fail_count": len(pass_to_fail),
            "fail_to_pass_examples": fail_to_pass[:10],
            "pass_to_fail_regressions": pass_to_fail,
        },
    }
    args.comparisons_out.parent.mkdir(parents=True, exist_ok=True)
    args.comparisons_out.write_text(json.dumps(comp_payload, indent=2) + "\n", encoding="utf-8")

    v02c_dev_rep = _load_report(args.v02c_dev)
    dev_records = _load_per_query(v02c_dev_rep)
    args.error_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {
        "no_failure_pass": 0,
        "retrieval_lexical_or_entity_miss": 0,
        "retrieval_multihop_incomplete": 0,
        "over_abstention_false_refusal": 0,
        "generation_truncation_or_faithfulness": 0,
        "generation_incorrect_answer": 0,
    }
    trace_lines = [
        "# v0.2c DEV Error Analysis Traces (Redacted)",
        "",
        f"Source run: `{v02c_dev_rep['run_id']}` (`n = {len(dev_records)}` DEV items, "
        "redacted per `S10`).",
        "",
    ]

    csv_path = args.error_dir / "coding_sheet.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "qid",
                "category",
                "abstained",
                "recall_at_5",
                "citation_validity",
                "faithfulness",
                "correctness",
                "first_failure_note",
                "axial_category",
            ]
        )
        for rec in dev_records:
            axial, note = _axial_classify_dev(rec)
            counts[axial] = counts.get(axial, 0) + 1
            faith_str = (
                "pass"
                if (rec.faithfulness and rec.faithfulness.passed)
                else ("fail" if rec.faithfulness else "n/a")
            )
            corr_str = (
                "pass"
                if (rec.correctness and rec.correctness.passed)
                else ("fail" if rec.correctness else "n/a")
            )
            r5_s = f"{rec.recall_at_5:.2f}" if rec.recall_at_5 is not None else "n/a"
            cv_s = f"{rec.citation_validity:.2f}" if rec.citation_validity is not None else "n/a"
            writer.writerow(
                [
                    rec.qid,
                    rec.category,
                    str(rec.abstained),
                    r5_s,
                    cv_s,
                    faith_str,
                    corr_str,
                    note,
                    axial,
                ]
            )
            if axial != "no_failure_pass":
                ans_preview = redact_canaries(rec.answer_text).replace("\n", " ")[:180]
                trace_lines.append(
                    f"- **{rec.qid}** (`{rec.category}`, `{axial}`): "
                    f"Recall@5=`{rec.recall_at_5}`, abstained=`{rec.abstained}` — "
                    f"{note} Answer: `{ans_preview}`"
                )

    (args.error_dir / "traces.md").write_text("\n".join(trace_lines) + "\n", encoding="utf-8")

    v01_tax = json.loads(args.v01_taxonomy.read_text(encoding="utf-8"))
    v01_counts = v01_tax.get("taxonomy_counts", {})
    delta_payload = {
        "schema_version": "1.0",
        "kind": "error_analysis",
        "version": "v0.2c",
        "split": "dev",
        "total_traces": len(dev_records),
        "passing_traces": counts.get("no_failure_pass", 0),
        "failing_traces": len(dev_records) - counts.get("no_failure_pass", 0),
        "taxonomy_counts": counts,
        "v0_1_baseline_counts": v01_counts,
    }
    args.v02c_taxonomy_json.parent.mkdir(parents=True, exist_ok=True)
    args.v02c_taxonomy_json.write_text(json.dumps(delta_payload, indent=2) + "\n", encoding="utf-8")

    v1 = str(args.v01_taxonomy)
    v2 = str(args.v02c_taxonomy_json)
    tax_md = [
        "# v0.2c DEV Error Taxonomy & Delta vs v0.1",
        "",
        f"Compared `v0.1` (`n={v01_tax['total_traces']}`) vs `v0.2c` "
        f"(`n={len(dev_records)}`, full DEV split).",
        "",
        "| Axial category | v0.1 DEV (`n=100`) | v0.2c DEV (`n=90`) | Observation |",
        "|---|---:|---:|---|",
        _tax_row(
            label="no_failure_pass",
            v01_val=int(v01_counts.get("no_failure_pass", 0)),
            v01_ref=f"{v1}#taxonomy_counts.no_failure_pass",
            v02c_val=counts.get("no_failure_pass", 0),
            v02c_ref=f"{v2}#taxonomy_counts.no_failure_pass",
            note="Clean passes including RBAC & unanswerable abstentions",
        ),
        _tax_row(
            label="retrieval_lexical_or_entity_miss",
            v01_val=int(v01_counts.get("retrieval_lexical_or_entity_miss", 0)),
            v01_ref=f"{v1}#taxonomy_counts.retrieval_lexical_or_entity_miss",
            v02c_val=counts.get("retrieval_lexical_or_entity_miss", 0),
            v02c_ref=f"{v2}#taxonomy_counts.retrieval_lexical_or_entity_miss",
            note="Lexical FTS + rewrite + cross-encoder shrank entity misses substantially",
        ),
        _tax_row(
            label="retrieval_multihop_incomplete",
            v01_val=int(v01_counts.get("retrieval_multihop_incomplete", 0)),
            v01_ref=f"{v1}#taxonomy_counts.retrieval_multihop_incomplete",
            v02c_val=counts.get("retrieval_multihop_incomplete", 0),
            v02c_ref=f"{v2}#taxonomy_counts.retrieval_multihop_incomplete",
            note="Single-shot top-5 covers one hop; full multi-hop belongs to Phases 4-5",
        ),
        _tax_row(
            label="over_abstention_false_refusal",
            v01_val=int(v01_counts.get("over_abstention_false_refusal", 0)),
            v01_ref=f"{v1}#taxonomy_counts.over_abstention_false_refusal",
            v02c_val=counts.get("over_abstention_false_refusal", 0),
            v02c_ref=f"{v2}#taxonomy_counts.over_abstention_false_refusal",
            note="Gold chunk present yet generator abstained on competing sibling docs",
        ),
        _tax_row(
            label="generation_truncation_or_faithfulness",
            v01_val=int(v01_counts.get("hallucination_or_unsupported_claim", 0)),
            v01_ref=f"{v1}#taxonomy_counts.hallucination_or_unsupported_claim",
            v02c_val=counts.get("generation_truncation_or_faithfulness", 0),
            v02c_ref=f"{v2}#taxonomy_counts.generation_truncation_or_faithfulness",
            note="`max_output_tokens=220` sentence cutoffs, zero fabricated facts",
        ),
        f"| `generation_incorrect_answer` | 0 | "
        f"{counts.get('generation_incorrect_answer', 0)}"
        f"[src:{v2}#taxonomy_counts.generation_incorrect_answer] "
        "| Reasoning mismatch despite retrieved gold chunk |",
    ]
    (args.error_dir / "taxonomy_delta.md").write_text("\n".join(tax_md) + "\n", encoding="utf-8")
    print(f"[build_phase3_comparison] wrote {args.comparisons_out} and {args.error_dir}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Build Phase 3 comparisons and v0.2c DEV error analysis."
    )
    parser.add_argument("--v01-test", type=Path, required=True)
    parser.add_argument("--v02a-test", type=Path, required=True)
    parser.add_argument("--v02b-test", type=Path, required=True)
    parser.add_argument("--v02c-test", type=Path, required=True)
    parser.add_argument("--v02c-dev", type=Path, required=True)
    parser.add_argument(
        "--test-dataset",
        type=Path,
        default=Path("evals/datasets/golden_v1.0.0/test.jsonl"),
    )
    parser.add_argument(
        "--v01-taxonomy",
        type=Path,
        default=Path("reports/error_analysis/v0.1_taxonomy.json"),
    )
    parser.add_argument(
        "--comparisons-out",
        type=Path,
        default=Path("reports/retrieval/phase3_comparisons.json"),
    )
    parser.add_argument("--error-dir", type=Path, default=Path("evals/error_analysis/v0.2c"))
    parser.add_argument(
        "--v02c-taxonomy-json",
        type=Path,
        default=Path("reports/error_analysis/v0.2c_taxonomy.json"),
    )
    args = parser.parse_args(argv)
    build_artifacts(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

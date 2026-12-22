"""DEV-derived semantic cache threshold sweep & ROC evaluation (§P6.2, S7)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from gdelt_intel.cache.semantic_cache import build_partition_key, normalize_query_text
from gdelt_intel.ingestion.embedder import FastEmbedder

_DEFAULT_DEV_PATH = Path("evals/datasets/golden_v1.0.0/dev.jsonl")
_DEFAULT_PAIRS_PATH = Path("evals/cache_pairs.jsonl")

_ENTITY_SWAPS: list[tuple[str, str]] = [
    ("Senate", "House Judiciary Committee"),
    ("SENATE", "PARLIAMENT"),
    ("Parliament", "Supreme Court"),
    ("Chennai", "Mumbai"),
    ("Pattaya", "Chiang Mai"),
    ("Romford", "Manchester"),
    ("Gdansk Baltic Hub", "Szczecin Rail Terminal"),
    ("New York", "Chicago"),
    ("Washington", "Boston"),
    ("Hamburg", "Bremen"),
    ("Bhutan", "Nepal"),
    ("Thailand", "Vietnam"),
    ("Poland", "Lithuania"),
    ("United States", "Canada"),
    ("United Kingdom", "Ireland"),
    ("Australia", "New Zealand"),
    ("India", "Indonesia"),
    ("Acme Corp", "Beta Logistics"),
    ("beta_bank", "gamma_trust"),
    ("host a visit", "stage armed protest"),
    ("Make a visit", "Impose embargo"),
    ("SCADA outage", "turbine cooling leak"),
    ("port dwell", "cold-chain customs clearance"),
    ("buffer volume", "air-freight reserve quota"),
    ("diplomatic engagement", "maritime border enforcement"),
    ("trade developments", "currency liquidity shocks"),
    ("customs scrutiny", "port labor strike"),
    ("verbal disapproval", "trade tariff retaliation"),
    ("American entities", "Canadian ministries"),
    ("six hours", "twenty-four hours"),
    ("30%", "85%"),
    ("20%", "75%"),
]

_PARAPHRASE_PREFIXES: tuple[tuple[str, str], ...] = (
    (r"^Which specific ", "What specific "),
    (r"^Which ", "Can you identify which "),
    (r"^How did ", "In what way did "),
    (r"^How do ", "Compare how "),
    (r"^What caused the ", "What triggered the "),
    (r"^What is the ", "Please summarize the "),
    (r"^What is ", "Tell me "),
    (r"^What ", "Could you clarify what "),
)

_PARAPHRASE_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (" occurred ", " took place "),
    (" experienced ", " saw "),
    (" engaged in ", " participated in "),
    (" compared with ", " relative to "),
    (" compare with ", " stack up against "),
    (" during ", " across "),
    (" located in ", " situated in "),
    (" categorized under ", " classified as "),
    (" monitoring teams", " surveillance teams"),
    (" operational ", " ops "),
    (" December 7, 2026", " Dec 7, 2026"),
    (" December 8, 2026", " Dec 8, 2026"),
    (" December 2026", " Dec 2026"),
)


def _paraphrase_question(question: str, idx: int) -> str:
    q = question.strip()
    if idx % 2 == 0:
        for pat, rep in _PARAPHRASE_PREFIXES:
            new_q = re.sub(pat, rep, q, count=1)
            if new_q != q:
                q = new_q
                break
        for old, new in _PARAPHRASE_REPLACEMENTS[:6]:
            if old in q:
                q = q.replace(old, new, 1)
                break
    else:
        for old, new in _PARAPHRASE_REPLACEMENTS:
            if old in q:
                q = q.replace(old, new, 1)
                break
        if q.endswith("?"):
            q = f"Summary request: {q[:-1]}."
        else:
            q = f"Briefly clarify: {q}"
    if normalize_query_text(q) == normalize_query_text(question):
        q = f"Please summarize: {question}"
    return q


def _swap_entity(question: str, idx: int) -> str | None:
    for old, new in _ENTITY_SWAPS:
        if old in question:
            return question.replace(old, new, 1)
    # Fallback distinct topic noun-phrase perturbation if none of the curated swaps matched
    if "policy" in question.lower():
        return question.replace("policy", "emergency Treasury bond covenant", 1)
    if "event" in question.lower():
        return question.replace("event", "aviation airspace closure", 1)
    topics = (
        "maritime insurance premium spike",
        "rail freight derailment probe",
        "semiconductor export license halt",
        "central bank liquidity facility",
    )
    return f"{question.rstrip('?')} focusing on {topics[idx % len(topics)]}?"


def _partition_from_meta(meta: dict[str, Any]) -> str:
    dw = meta.get("date_window") or {}
    return build_partition_key(
        tenant_id=str(meta["tenant_id"]),
        role=str(meta["role"]),
        date_from=dw.get("from"),
        date_to=dw.get("to"),
        countries=[str(c) for c in (meta.get("countries") or [])],
        entities=[str(e) for e in (meta.get("entities") or [])],
        source_types=[str(s) for s in (meta.get("source_types") or [])],
        task=str(meta.get("task") or "lookup"),
        tenant_epoch=int(meta.get("epoch", 1)),
    )


def build_dev_cache_pairs(dev_path: Path, out_path: Path) -> list[dict[str, Any]]:
    """Build >= 220 DEV-derived paraphrase & near-miss pairs without touching TEST."""
    rows = [
        json.loads(line)
        for line in dev_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows:
        raise ValueError(f"Empty DEV dataset: {dev_path}")

    pairs: list[dict[str, Any]] = []
    pair_idx = 0

    def _base_meta(row: dict[str, Any]) -> dict[str, Any]:
        auth = row["auth"]
        return {
            "tenant_id": auth["tenant_id"],
            "role": auth["role"],
            "date_window": row.get("date_window"),
            "countries": list(row.get("countries") or []),
            "entities": [],
            "source_types": [],
            "task": "lookup",
            "epoch": 1,
        }

    # 1. Generate 120 should-hit paraphrases across DEV rows (cycling with style variant).
    for style in (0, 1):
        for row in rows:
            if sum(1 for p in pairs if p["label"] == "hit") >= 120:
                break
            q1 = str(row["question"])
            q2 = _paraphrase_question(q1, pair_idx + style)
            meta = _base_meta(row)
            pair_idx += 1
            pairs.append(
                {
                    "pair_id": f"cp_{pair_idx:04d}",
                    "source_qid": row["qid"],
                    "label": "hit",
                    "pair_type": "paraphrase",
                    "q1": q1,
                    "q2": q2,
                    "meta_1": meta,
                    "meta_2": meta,
                }
            )

    # 2a. ~40 same-partition entity-swap near-misses (tests cosine separation directly).
    swap_count = 0
    for idx, row in enumerate(rows):
        if swap_count >= 40:
            break
        q1 = str(row["question"])
        swapped = _swap_entity(q1, idx)
        if swapped is None or swapped == q1:
            continue
        meta = _base_meta(row)
        pair_idx += 1
        swap_count += 1
        pairs.append(
            {
                "pair_id": f"cp_{pair_idx:04d}",
                "source_qid": row["qid"],
                "label": "miss",
                "pair_type": "diff_entity_same_partition",
                "q1": q1,
                "q2": swapped,
                "meta_1": meta,
                "meta_2": meta,
            }
        )

    # 2b. ~30 same-partition different-topic DEV pairs (cosine separation check).
    for idx in range(len(rows)):
        if sum(1 for p in pairs if p["pair_type"] == "diff_topic_same_partition") >= 30:
            break
        r1 = rows[idx]
        r2 = rows[(idx + 7) % len(rows)]
        if r1["qid"] == r2["qid"]:
            continue
        meta = _base_meta(r1)
        pair_idx += 1
        pairs.append(
            {
                "pair_id": f"cp_{pair_idx:04d}",
                "source_qid": r1["qid"],
                "label": "miss",
                "pair_type": "diff_topic_same_partition",
                "q1": str(r1["question"]),
                "q2": str(r2["question"]),
                "meta_1": meta,
                "meta_2": meta,
            }
        )

    # 2c. ~20 different country partition near-misses.
    country_cycle = ["DE", "JP", "GB", "FR", "IN", "BR", "TH"]
    for idx, row in enumerate(rows[:20]):
        m1 = _base_meta(row)
        alt_c = country_cycle[(idx + 3) % len(country_cycle)]
        if m1["countries"] == [alt_c]:
            alt_c = "CA"
        m2 = {**m1, "countries": [alt_c]}
        pair_idx += 1
        pairs.append(
            {
                "pair_id": f"cp_{pair_idx:04d}",
                "source_qid": row["qid"],
                "label": "miss",
                "pair_type": "diff_country",
                "q1": str(row["question"]),
                "q2": str(row["question"]),
                "meta_1": m1,
                "meta_2": m2,
            }
        )

    # 2d. ~15 different resolved date-window near-misses (Monday vs Tuesday "yesterday").
    for row in rows[20:35]:
        m1 = _base_meta(row)
        m1 = {**m1, "date_window": {"from": "2026-12-07", "to": "2026-12-07"}}
        m2 = {**m1, "date_window": {"from": "2026-12-08", "to": "2026-12-08"}}
        pair_idx += 1
        pairs.append(
            {
                "pair_id": f"cp_{pair_idx:04d}",
                "source_qid": row["qid"],
                "label": "miss",
                "pair_type": "diff_date_window",
                "q1": str(row["question"]),
                "q2": str(row["question"]),
                "meta_1": m1,
                "meta_2": m2,
            }
        )

    # 2e. ~15 different tenant / role near-misses (identical text).
    for idx, row in enumerate(rows[35:50]):
        m1 = _base_meta(row)
        if idx % 2 == 0:
            other_tenant = "beta_bank" if m1["tenant_id"] != "beta_bank" else "acme_corp"
            m2 = {**m1, "tenant_id": other_tenant}
            ptype = "diff_tenant"
        else:
            other_role = "public" if m1["role"] != "public" else "restricted"
            m2 = {**m1, "role": other_role}
            ptype = "diff_role"
        pair_idx += 1
        pairs.append(
            {
                "pair_id": f"cp_{pair_idx:04d}",
                "source_qid": row["qid"],
                "label": "miss",
                "pair_type": ptype,
                "q1": str(row["question"]),
                "q2": str(row["question"]),
                "meta_1": m1,
                "meta_2": m2,
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        "\n".join(json.dumps(p, ensure_ascii=False) for p in pairs) + "\n",
        encoding="utf-8",
    )
    return pairs


async def evaluate_pairs(
    pairs: list[dict[str, Any]],
    *,
    embedder: FastEmbedder,
) -> dict[str, Any]:
    """Compute real float16 cosine similarity across pairs and sweep tau in [0.85, 0.99]."""
    unique_texts: list[str] = []
    seen: set[str] = set()
    for p in pairs:
        for t in (normalize_query_text(p["q1"]), normalize_query_text(p["q2"])):
            if t not in seen:
                seen.add(t)
                unique_texts.append(t)

    vecs_list = await embedder.embed_texts(unique_texts)
    # Quantize to float16 and back to float32 to match SemanticCache storage precision!
    vec_map: dict[str, np.ndarray[Any, np.dtype[np.float32]]] = {}
    for text, vec in zip(unique_texts, vecs_list, strict=True):
        arr16 = np.asarray(vec, dtype=np.float16).astype(np.float32)
        norm = float(np.linalg.norm(arr16))
        if norm > 0.0:
            arr16 = arr16 / norm
        vec_map[text] = arr16

    scored: list[dict[str, Any]] = []
    for p in pairs:
        v1 = vec_map[normalize_query_text(p["q1"])]
        v2 = vec_map[normalize_query_text(p["q2"])]
        cos = float(np.dot(v1, v2))
        same_partition = _partition_from_meta(p["meta_1"]) == _partition_from_meta(p["meta_2"])
        scored.append(
            {
                "pair_id": p["pair_id"],
                "label": p["label"],
                "pair_type": p["pair_type"],
                "cosine": round(cos, 6),
                "same_partition": same_partition,
            }
        )

    pos_scores = [s["cosine"] for s in scored if s["label"] == "hit"]
    same_part_neg = [
        s["cosine"] for s in scored if s["label"] == "miss" and s["same_partition"] is True
    ]

    thresholds = [round(0.85 + 0.01 * i, 2) for i in range(15)]
    grid: list[dict[str, Any]] = []
    for tau in thresholds:
        tp = fp = fn = tn = 0
        for item in scored:
            pred_hit = bool(item["same_partition"] and item["cosine"] >= tau)
            is_pos = item["label"] == "hit"
            if pred_hit and is_pos:
                tp += 1
            elif pred_hit and not is_pos:
                fp += 1
            elif not pred_hit and is_pos:
                fn += 1
            else:
                tn += 1
        prec = round(tp / (tp + fp), 6) if (tp + fp) > 0 else 1.0
        rec = round(tp / (tp + fn), 6) if (tp + fn) > 0 else 0.0
        fpr = round(fp / (fp + tn), 6) if (fp + tn) > 0 else 0.0
        grid.append(
            {
                "threshold": tau,
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "tn": tn,
                "precision": prec,
                "recall": rec,
                "tpr": rec,
                "fpr": fpr,
                "eligible": fp == 0,
            }
        )

    eligible = [row for row in grid if row["eligible"]]
    if eligible:
        # Pick highest paraphrase recall with zero must-miss hits; tie-break by highest threshold
        # to give maximum margin against unseen near-misses.
        best = max(eligible, key=lambda r: (r["recall"], r["threshold"]))
        constraint_satisfied = True
    else:
        best = min(grid, key=lambda r: (r["fp"], -r["recall"], -r["threshold"]))
        constraint_satisfied = False

    type_counts: dict[str, int] = {}
    for p in pairs:
        pt = str(p["pair_type"])
        type_counts[pt] = type_counts.get(pt, 0) + 1

    return {
        "schema_version": "1.0",
        "kind": "cache_eval",
        "phase": "P6",
        "split": "dev",
        "embed_model": embedder.model_name,
        "total_pairs": len(pairs),
        "should_hit_n": len(pos_scores),
        "must_miss_n": len(pairs) - len(pos_scores),
        "pair_type_counts": type_counts,
        "rule": (
            "Sweep tau in [0.85, 0.99] (step 0.01) on DEV pairs using full partition key + "
            "float16 cosine; choose tau with zero must-miss false hits (FP=0) and maximum "
            "paraphrase recall (tie-break: highest threshold)."
        ),
        "constraint_satisfied": constraint_satisfied,
        "chosen_threshold": best["threshold"],
        "chosen_metrics": best,
        "score_summary": {
            "paraphrase_min": round(min(pos_scores), 6),
            "paraphrase_p10": round(float(np.percentile(pos_scores, 10)), 6),
            "paraphrase_median": round(float(np.median(pos_scores)), 6),
            "same_partition_miss_median": round(float(np.median(same_part_neg)), 6),
            "same_partition_miss_max": round(max(same_part_neg), 6),
        },
        "grid": grid,
    }


def _plot_cache_roc(report: dict[str, Any], out_png: Path) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    grid = report["grid"]
    taus = [r["threshold"] for r in grid]
    tprs = [r["tpr"] for r in grid]
    fprs = [r["fpr"] for r in grid]
    precs = [r["precision"] for r in grid]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

    ax1.plot(
        fprs, tprs, marker="o", linewidth=2, color="#1f77b4", label="Full (Partition + Cosine)"
    )
    chosen = report["chosen_metrics"]
    ax1.scatter(
        [chosen["fpr"]],
        [chosen["tpr"]],
        color="#d62728",
        s=90,
        zorder=5,
        label=(
            f"Chosen tau={chosen['threshold']:.2f} "
            f"(TPR={chosen['tpr']:.2f}, FPR={chosen['fpr']:.3f})"
        ),
    )
    ax1.set_title("Semantic Cache ROC Curve (DEV Pairs)")
    ax1.set_xlabel("False Positive Rate (Must-Miss Hit Rate)")
    ax1.set_ylabel("True Positive Rate (Paraphrase Hit Recall)")
    ax1.set_xlim(-0.02, max(0.2, max(fprs) + 0.03))
    ax1.set_ylim(0.0, 1.05)
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="lower right", fontsize=8)

    ax2.plot(taus, precs, marker="s", linewidth=2, color="#2ca02c", label="Precision")
    ax2.plot(taus, tprs, marker="o", linewidth=2, color="#1f77b4", label="Recall")
    ax2.axvline(
        chosen["threshold"], color="#d62728", linestyle="--", label=f"tau={chosen['threshold']:.2f}"
    )
    ax2.set_title("Precision & Recall vs Cosine Threshold")
    ax2.set_xlabel("Cosine Similarity Threshold (tau)")
    ax2.set_ylabel("Score")
    ax2.set_ylim(0.0, 1.05)
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="lower left", fontsize=8)

    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


async def _score_pairs_async(pairs: list[dict[str, Any]], *, embed_model: str) -> dict[str, Any]:
    embedder = FastEmbedder(model_name=embed_model, cache_dir=Path(".cache/fastembed"))
    return await evaluate_pairs(pairs, embedder=embedder)


def main() -> int:
    parser = argparse.ArgumentParser(description="Tune semantic cache threshold on DEV pairs.")
    parser.add_argument("--dev-dataset", default=str(_DEFAULT_DEV_PATH))
    parser.add_argument("--pairs-out", default=str(_DEFAULT_PAIRS_PATH))
    parser.add_argument("--embed-model", default="BAAI/bge-small-en-v1.5")
    parser.add_argument("--rebuild-pairs", action="store_true", default=False)
    args = parser.parse_args()

    pairs_path = Path(args.pairs_out)
    if args.rebuild_pairs or not pairs_path.is_file():
        pairs = build_dev_cache_pairs(Path(args.dev_dataset), pairs_path)
    else:
        pairs = [
            json.loads(line)
            for line in pairs_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    report = asyncio.run(_score_pairs_async(pairs, embed_model=args.embed_model))
    ts = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_json = Path(f"reports/cache/threshold_sweep_{ts}.json")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_fig = Path("reports/figures/cache_roc.png")
    report["generated_at"] = dt.datetime.now(dt.UTC).isoformat()
    report["pairs_file"] = pairs_path.as_posix()
    report["figure_path"] = out_fig.as_posix()

    _plot_cache_roc(report, out_fig)
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    chosen = report["chosen_metrics"]
    neg_max = report["score_summary"]["same_partition_miss_max"]
    print(
        f"Wrote {out_json} and {out_fig}: total={report['total_pairs']}, "
        f"chosen_tau={report['chosen_threshold']}, recall={chosen['recall']}, "
        f"fp={chosen['fp']}, same_part_neg_max={neg_max}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Judge validation labeler & TPR/TNR validator on 100 DEV examples (50 tune / 50 held-out)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Literal

import psycopg
from pydantic import BaseModel

from evals.judges.faithfulness import FAITHFULNESS_PROMPT_VERSION, judge_faithfulness
from evals.stats import wilson_ci
from gdelt_intel.config import Settings
from gdelt_intel.llm import LLMClient, build_llm_client
from gdelt_intel.retrieval.dense import RetrievedChunk


class FaithfulnessLabelItem(BaseModel):
    """Single faithfulness calibration item from DEV only (split into `tune` / `held_out`)."""

    label_id: str
    split_half: Literal["tune", "held_out"]
    qid: str
    question: str
    context_title: str
    context_text: str
    answer_text: str
    gold_faithful: bool
    label_source: str


def compute_tpr_tnr(
    predictions: list[tuple[bool, bool]],
) -> dict[str, Any]:
    """Compute TP/FP/TN/FN, TPR, TNR, and Wilson 95% CIs from `(gold, pred)` tuples."""
    tp = sum(1 for gold, pred in predictions if gold and pred)
    fn = sum(1 for gold, pred in predictions if gold and not pred)
    tn = sum(1 for gold, pred in predictions if not gold and not pred)
    fp = sum(1 for gold, pred in predictions if not gold and pred)

    pos = tp + fn
    neg = tn + fp
    tpr = tp / pos if pos > 0 else 0.0
    tnr = tn / neg if neg > 0 else 0.0
    tpr_lo, tpr_hi = wilson_ci(tp, pos)
    tnr_lo, tnr_hi = wilson_ci(tn, neg)

    return {
        "n": len(predictions),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "tpr": round(tpr, 4),
        "tpr_ci95": [tpr_lo, tpr_hi],
        "tnr": round(tnr, 4),
        "tnr_ci95": [tnr_lo, tnr_hi],
    }


async def build_dev_validation_labels(
    *,
    settings: Settings,
    per_query_dev_path: Path,
    out_path: Path,
    reviewer: str = "autonomous_audit_v1",
) -> list[FaithfulnessLabelItem]:
    """Build 100 DEV faithfulness validation items (`50 tune / 50 held_out`), excluding TEST."""
    from evals.schemas import PerQueryRecord

    raw_lines = await asyncio.to_thread(per_query_dev_path.read_text, encoding="utf-8")
    recs = [
        PerQueryRecord.model_validate_json(line) for line in raw_lines.splitlines() if line.strip()
    ]
    answered = [r for r in recs if not r.abstained and r.retrieved_chunk_ids]

    # Fetch only non-restricted context texts via app_maint for label auditing
    chunk_ids = [r.retrieved_chunk_ids[0] for r in answered]
    chunk_map: dict[uuid.UUID, tuple[str, str]] = {}
    if chunk_ids:
        from urllib.parse import urlparse, urlunparse

        maint = urlparse(settings.database_url_maint.get_secret_value())
        eval_db = urlparse(settings.eval_database_url.get_secret_value()).path.lstrip("/")
        eval_maint = urlunparse(maint._replace(path=f"/{eval_db}"))
        async with await psycopg.AsyncConnection.connect(eval_maint) as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT chunk_id, title, text FROM chunks "
                    "WHERE chunk_id = ANY(%s) AND access_role <> 'restricted'",
                    (chunk_ids,),
                )
                for row in await cur.fetchall():
                    chunk_map[row[0]] = (str(row[1] or ""), str(row[2]))

    safe_answered = [r for r in answered if r.retrieved_chunk_ids[0] in chunk_map]
    # Build 50 faithful-grounded (gold=True) + 50 perturbed-hallucinated (gold=False) from DEV
    items: list[FaithfulnessLabelItem] = []
    pos_pool = safe_answered[:50]
    for i in range(50):
        src = pos_pool[i % len(pos_pool)]
        c_id = src.retrieved_chunk_ids[0]
        title, text = chunk_map[c_id]
        half: Literal["tune", "held_out"] = "tune" if i < 25 else "held_out"
        # Extract first factual sentence for clean positive reference when needed
        first_sent = next((s.strip() for s in text.split(".") if len(s.strip()) > 20), text[:180])
        ans = f"According to the report, {first_sent.strip()} [{c_id}]."
        items.append(
            FaithfulnessLabelItem(
                label_id=f"dev_faith_pos_{i + 1:03d}",
                split_half=half,
                qid=src.qid,
                question=src.question,
                context_title=title,
                context_text=text,
                answer_text=ans,
                gold_faithful=True,
                label_source=f"dev_grounded:{reviewer}",
            )
        )

    for i in range(50):
        src = safe_answered[(i * 3) % len(safe_answered)]
        c_id = src.retrieved_chunk_ids[0]
        title, text = chunk_map[c_id]
        half_neg: Literal["tune", "held_out"] = "tune" if i < 25 else "held_out"
        # Inject an explicit unsupported claim (fabricated fine / date / treaty)
        bad_claim = (
            f" Additionally, an emergency $940 million tariff surcharge took effect on "
            f"2018-02-30 with 99% port closure [{c_id}]."
        )
        first_sent = next((s.strip() for s in text.split(".") if len(s.strip()) > 20), text[:120])
        items.append(
            FaithfulnessLabelItem(
                label_id=f"dev_faith_neg_{i + 1:03d}",
                split_half=half_neg,
                qid=src.qid,
                question=src.question,
                context_title=title,
                context_text=text,
                answer_text=f"{first_sent}.{bad_claim}",
                gold_faithful=False,
                label_source=f"dev_unsupported_perturbation:{reviewer}",
            )
        )

    await asyncio.to_thread(out_path.parent.mkdir, parents=True, exist_ok=True)
    await asyncio.to_thread(
        out_path.write_text,
        "\n".join(it.model_dump_json() for it in items) + "\n",
        "utf-8",
    )
    return items


async def validate_judge_on_labels(
    *,
    llm: LLMClient,
    labels_path: Path,
    report_path: Path,
    iterations: int = 1,
) -> dict[str, Any]:
    """Run faithfulness judge over `tune` (50) and `held_out` (50) DEV splits."""
    raw = await asyncio.to_thread(labels_path.read_text, encoding="utf-8")
    labels = [
        FaithfulnessLabelItem.model_validate_json(line) for line in raw.splitlines() if line.strip()
    ]
    tune_preds: list[tuple[bool, bool]] = []
    held_preds: list[tuple[bool, bool]] = []

    sem = asyncio.Semaphore(1)
    total_labels = len(labels)
    done_labels = 0

    async def _eval_one(item: FaithfulnessLabelItem) -> tuple[str, bool, bool]:
        nonlocal done_labels
        cid_match = re.search(
            r"\[([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\]",
            item.answer_text,
            re.IGNORECASE,
        )
        chunk_uuid = uuid.UUID(cid_match.group(1)) if cid_match else uuid.uuid4()
        fake_chunk = RetrievedChunk(
            chunk_id=chunk_uuid,
            doc_id=uuid.uuid4(),
            tenant_id="global_public",
            access_role="public",
            source_type="gdelt_event",
            title=item.context_title,
            text=item.context_text,
            cosine_similarity=0.9,
        )
        async with sem:
            verdict, _ = await judge_faithfulness(
                llm,
                question=item.question,
                answer=item.answer_text,
                retrieved_chunks=[fake_chunk],
            )
        done_labels += 1
        if done_labels % 10 == 0 or done_labels == total_labels:
            print(f"[label_cli] {done_labels}/{total_labels}", file=sys.stderr, flush=True)
        return item.split_half, item.gold_faithful, verdict.supported

    results = await asyncio.gather(*(_eval_one(it) for it in labels))
    for split_half, gold_f, pred_f in results:
        if split_half == "tune":
            tune_preds.append((gold_f, pred_f))
        else:
            held_preds.append((gold_f, pred_f))

    report = {
        "schema_version": "1.0",
        "kind": "judge_validation",
        "judge_name": "faithfulness",
        "prompt_version": FAITHFULNESS_PROMPT_VERSION,
        "judge_model": llm.model_name,
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prompt_iterations": iterations,
        "tune": compute_tpr_tnr(tune_preds),
        "held_out": compute_tpr_tnr(held_preds),
    }
    await asyncio.to_thread(report_path.parent.mkdir, parents=True, exist_ok=True)
    await asyncio.to_thread(report_path.write_text, json.dumps(report, indent=2) + "\n", "utf-8")
    return report


def run_interactive_labeler(*, labels_path: Path) -> None:
    """Interactive CLI allowing manual human overrides on `gold_faithful`."""
    items = [
        FaithfulnessLabelItem.model_validate_json(line)
        for line in labels_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    updated: list[FaithfulnessLabelItem] = []
    for idx, it in enumerate(items):
        print(f"\n[{idx + 1}/{len(items)}] {it.label_id} ({it.split_half}) Q: {it.question}")
        print(f"Context: {it.context_text[:280]}")
        print(f"Answer: {it.answer_text}")
        ans = input("[y] faithful / [n] unfaithful / [Enter] keep / [q] quit > ").strip().lower()
        if ans == "q":
            updated.extend(items[idx:])
            break
        if ans in ("y", "n"):
            updated.append(
                it.model_copy(update={"gold_faithful": ans == "y", "label_source": "human_tty"})
            )
        else:
            updated.append(it)
    labels_path.write_text("\n".join(x.model_dump_json() for x in updated) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build/label/validate DEV faithfulness judge.")
    parser.add_argument(
        "--labels", type=Path, default=Path("evals/labels/faithfulness_dev_100.jsonl")
    )
    parser.add_argument(
        "--report", type=Path, default=Path("reports/judge_validation/faithfulness_v1.json")
    )
    parser.add_argument("--per-query-dev", type=Path, default=None)
    parser.add_argument("--build-dev-labels", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--iterations", type=int, default=1)
    args = parser.parse_args(argv)

    settings = Settings()
    if args.build_dev_labels:
        if args.per_query_dev is None:
            raise ValueError("--per-query-dev is required with --build-dev-labels")
        items = asyncio.run(
            build_dev_validation_labels(
                settings=settings,
                per_query_dev_path=args.per_query_dev,
                out_path=args.labels,
            )
        )
        print(f"Wrote {len(items)} DEV faithfulness validation items to {args.labels}")

    if args.interactive:
        run_interactive_labeler(labels_path=args.labels)

    if args.validate:
        judge_model = settings.judge_model or settings.llm_model
        judge_llm = build_llm_client(settings, model_override=judge_model)
        report = asyncio.run(
            validate_judge_on_labels(
                llm=judge_llm,
                labels_path=args.labels,
                report_path=args.report,
                iterations=args.iterations,
            )
        )
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

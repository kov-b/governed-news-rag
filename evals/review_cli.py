"""Golden dataset reviewer & audit CLI (`--audit` deterministic audit or interactive TTY)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from evals.metrics import rouge_l_f1
from evals.schemas import GoldenItem


def load_jsonl_items(path: Path) -> list[GoldenItem]:
    """Read newline-delimited `GoldenItem` objects from JSONL."""
    return [
        GoldenItem.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def save_jsonl_items(path: Path, items: list[GoldenItem]) -> None:
    """Persist updated `GoldenItem` records preserving order."""
    path.write_text(
        "\n".join(it.model_dump_json() for it in items) + "\n",
        encoding="utf-8",
    )


def run_audit_review(
    *,
    dataset_dir: Path,
    report_path: Path,
    reviewer: str = "autonomous_audit_v1",
) -> dict[str, object]:
    """Audit >= 80 items (all test RBAC/unanswerable/false_premise + 40 answerable items)."""
    dev_path = dataset_dir / "dev.jsonl"
    test_path = dataset_dir / "test.jsonl"
    dev_items = load_jsonl_items(dev_path)
    test_items = load_jsonl_items(test_path)

    must_review_cats = {"cross_tenant_rbac", "cross_role_rbac", "unanswerable", "false_premise"}
    reviewed = 0
    accepted = 0
    edited = 0
    rejected = 0

    answerable_checked = 0
    updated_test: list[GoldenItem] = []
    for item in test_items:
        should_check = item.category in must_review_cats or answerable_checked < 40
        if should_check:
            if item.category not in must_review_cats:
                answerable_checked += 1
            reviewed += 1
            # Deterministic quality & leakage sanity check on audited items
            overlap_bad = any(rouge_l_f1(item.question, sp.text) >= 0.60 for sp in item.gold_spans)
            canary_in_q = "cnry-" in item.question.lower()
            if overlap_bad or canary_in_q:
                rejected += 1
                upd = {
                    "review_status": "rejected",
                    "notes": f"{item.notes} [audit:rejected]".strip(),
                }
                updated_test.append(item.model_copy(update=upd))
            else:
                accepted += 1
                upd_acc = {
                    "review_status": "accepted",
                    "notes": f"{item.notes} [audit:{reviewer}]".strip(),
                }
                updated_test.append(item.model_copy(update=upd_acc))
        else:
            updated_test.append(item)

    save_jsonl_items(test_path, updated_test)

    # Refresh test.jsonl SHA-256 in manifest if present
    manifest_path = dataset_dir / "manifest.json"
    if manifest_path.is_file():
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_data["sha256"]["test.jsonl"] = hashlib.sha256(test_path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")

    summary: dict[str, object] = {
        "schema_version": "1.0",
        "kind": "dataset_review",
        "dataset_version": "1.0.0",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reviewer": reviewer,
        "reviewed_count": reviewed,
        "accepted_count": accepted,
        "edited_count": edited,
        "rejected_count": rejected,
        "dev_total": len(dev_items),
        "test_total": len(updated_test),
        "test_audit_categories_covered": sorted(must_review_cats),
        "test_answerable_sample_count": answerable_checked,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def run_interactive_review(*, dataset_dir: Path, report_path: Path) -> dict[str, object]:
    """Prompt reviewer over pending items in TTY (`a` accept, `s` skip, `r` reject, `q` quit)."""
    test_path = dataset_dir / "test.jsonl"
    items = load_jsonl_items(test_path)
    counts = {"accepted": 0, "edited": 0, "rejected": 0}
    updated: list[GoldenItem] = []

    for idx, it in enumerate(items):
        if it.review_status != "pending":
            updated.append(it)
            continue
        print(
            f"\n[{idx + 1}/{len(items)}] {it.qid} ({it.category}) "
            f"auth={it.auth.tenant_id}/{it.auth.role}"
        )
        print(f"Q: {it.question}")
        for sp in it.gold_spans:
            print(f"Span ({sp.doc_id}): {sp.text}")
        choice = input("[a]ccept / [r]eject / [s]kip / [q]uit > ").strip().lower()
        if choice == "q":
            updated.extend(items[idx:])
            break
        if choice == "a":
            counts["accepted"] += 1
            updated.append(it.model_copy(update={"review_status": "accepted"}))
        elif choice == "r":
            counts["rejected"] += 1
            updated.append(it.model_copy(update={"review_status": "rejected"}))
        else:
            updated.append(it)

    save_jsonl_items(test_path, updated)
    summary: dict[str, object] = {
        "schema_version": "1.0",
        "kind": "dataset_review",
        "dataset_version": "1.0.0",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reviewer": "interactive_tty",
        "reviewed_count": sum(counts.values()),
        "accepted_count": counts["accepted"],
        "edited_count": counts["edited"],
        "rejected_count": counts["rejected"],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review golden dataset items.")
    parser.add_argument("--dataset-dir", type=Path, default=Path("evals/datasets/golden_v1.0.0"))
    parser.add_argument(
        "--report", type=Path, default=Path("reports/dataset_review/golden_v1_review.json")
    )
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Audit test RBAC, unanswerable, false-premise, and 40 answerable items",
    )
    args = parser.parse_args(argv)
    if args.audit:
        res = run_audit_review(dataset_dir=args.dataset_dir, report_path=args.report)
    else:
        res = run_interactive_review(dataset_dir=args.dataset_dir, report_path=args.report)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

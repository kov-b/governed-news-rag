"""Guard one paid evaluation run: TEST once per model, no leaks, no quiet drop.

``before`` runs ahead of any spending. ``after`` reads the newest result and fails on a leak, on a
run that answered nothing (a broken run looks exactly like a very cautious one), or on a drop of
more than three points against the same model's previous run on the same split.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

RESULTS = Path("evals/results")
MAX_DROP = 0.03
SHOWN = (
    "recall_at_5",
    "faithfulness_corrected",
    "answer_correctness",
    "abstention_accuracy",
    "false_abstention_rate",
    "rbac_leak_count",
    "cost_usd_per_1k_queries",
)


def runs(results: Path, *, split: str, model: str) -> list[dict[str, Any]]:
    """Return this model's v0.3 runs on the split, oldest first."""
    found = []
    for path in results.glob("v0.3_*.json"):
        run = json.loads(path.read_text(encoding="utf-8"))
        same_model = run.get("config", {}).get("models", {}).get("llm_model") == model
        if same_model and run.get("dataset", {}).get("split") == split:
            found.append(run)
    return sorted(found, key=lambda run: str(run["created_at"]))


def problems(history: list[dict[str, Any]]) -> list[str]:
    """Return what is wrong with the newest run; empty when nothing is."""
    if not history:
        return ["the run wrote no result"]
    now = history[-1]["metrics"]
    found = []
    if now["rbac_leak_count"]:
        found.append(f"{now['rbac_leak_count']} leaks between customers")
    if now["false_abstention_rate"] >= 1.0:
        found.append("it answered nothing, so the run itself is probably broken")
    if len(history) > 1:
        before = history[-2]["metrics"]
        for name in ("faithfulness_corrected", "abstention_accuracy"):
            if before[name] - now[name] > MAX_DROP:
                found.append(f"{name} fell from {before[name]} to {now[name]}")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("when", choices=("before", "after"))
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args(argv)

    history = runs(args.results, split=args.split, model=args.model)
    if args.when == "before":
        if args.split == "test" and history:
            print(
                f"TEST was already run for {args.model}: {history[-1]['run_id']}", file=sys.stderr
            )
            return 1
        return 0

    found = problems(history)
    if history:
        metrics = history[-1]["metrics"]
        print(json.dumps({"run_id": history[-1]["run_id"], **{k: metrics[k] for k in SHOWN}}))
    for problem in found:
        print(f"PROBLEM: {problem}", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())

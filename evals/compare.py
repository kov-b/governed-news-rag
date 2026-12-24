"""Compare two runs on the same questions: before and after a change, or one setup and another.

    uv run python -m evals.compare two_facts__dev__2026-... two_facts__dev__2026-...
    uv run python -m evals.compare test__... test__... --system tools --against tools+skill

Question by question, because two shares can look alike while other questions went wrong.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from evals.run import RESULTS, share
from evals.schemas import Record
from evals.stats import exact_mcnemar_p


def compare(before: Sequence[Record], after: Sequence[Record]) -> dict[str, Any]:
    """What changed for the questions that are in both runs."""
    old = {r.qid: r for r in before}
    new = {r.qid: r for r in after}
    pairs = [(old[q], new[q]) for q in sorted(old.keys() & new.keys())]
    judged = [(a, b) for a, b in pairs if a.supported is not None and b.supported is not None]
    return {
        "questions": len(pairs),
        "right": then_and_now([(bool(a.correct), bool(b.correct)) for a, b in pairs]),
        "answered": then_and_now([(not a.declined, not b.declined) for a, b in pairs]),
        "every_claim_backed": then_and_now(
            [(bool(a.supported), bool(b.supported)) for a, b in judged]
        ),
        "words_per_answer": {
            "before": _words([a for a, _ in pairs]),
            "after": _words([b for _, b in pairs]),
        },
        "cost_usd_per_1000": {
            "before": _cost([a for a, _ in pairs]),
            "after": _cost([b for _, b in pairs]),
        },
    }


def then_and_now(pairs: list[tuple[bool, bool]]) -> dict[str, Any]:
    """Two shares, and how many questions went from wrong to right and from right to wrong."""
    before, after = [a for a, _ in pairs], [b for _, b in pairs]
    return {
        "before": share(before),
        "after": share(after),
        "better": sum(b and not a for a, b in pairs),
        "worse": sum(a and not b for a, b in pairs),
        "mcnemar_p": exact_mcnemar_p(before, after) if pairs else None,
    }


def _words(records: Sequence[Record]) -> float:
    return float(statistics.median(len(r.answer.split()) for r in records if not r.declined))


def _cost(records: Sequence[Record]) -> float:
    return round(1000 * sum(r.cost_usd for r in records) / len(records), 4)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--system", default="agent")
    parser.add_argument("--against", default="", help="another setup, to compare two of one run")
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    runs = [json.loads((args.results / f"{r}.json").read_text()) for r in (args.before, args.after)]
    if runs[0]["questions"]["sha256"] != runs[1]["questions"]["sha256"]:
        parser.error("these runs asked different questions")
    if runs[0]["models"] != runs[1]["models"]:
        parser.error(f"other models: {runs[0]['models']} and {runs[1]['models']}")
    records = []
    systems = (args.system, args.against or args.system)
    for name, system in zip((args.before, args.after), systems, strict=True):
        lines = (args.results / "records" / f"{name}.jsonl").read_text(encoding="utf-8")
        found = [Record.model_validate_json(line) for line in lines.splitlines()]
        records.append([r for r in found if r.system == system])
    now = dt.datetime.now(dt.UTC)
    kind = args.before.split("__")[0] + (f"__{args.system}-{args.against}" if args.against else "")
    result = {
        "schema_version": "1.0",
        "run_id": f"compare__{kind}__{now:%Y-%m-%dT%H-%M-%SZ}",
        "created_at": f"{now:%Y-%m-%dT%H:%M:%SZ}",
        "before": {
            "run": args.before,
            "system": systems[0],
            "switched_off": runs[0]["switched_off"],
        },
        "after": {
            "run": args.after,
            "system": systems[1],
            "switched_off": runs[1]["switched_off"],
        },
        "models": runs[0]["models"],
        **compare(*records),
    }
    text = json.dumps(result, indent=2)
    (args.results / f"{result['run_id']}.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

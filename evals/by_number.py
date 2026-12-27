"""The final test again, with and without a record number in the question. No model, no cost.

    uv run python -m evals.by_number test__2026-12-22T23-26-14Z

166 of its questions name a record or an event by its exact number. Search by meaning can't look one
up, so they flatter whoever can. This counts the saved verdicts of both kinds apart.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from typing import Any

from evals.run import QUESTIONS, RESULTS, share
from evals.schemas import ANSWERABLE, Record, load_items
from gdelt_intel.config_hash import get_git_sha

_NUMBER = re.compile(r"\b[A-Z]{3}-\d{4}\b|\bcls_[0-9a-f]+\b")


def count(records: list[Record], named: dict[str, bool]) -> dict[str, Any]:
    """Right answers of each setup, for questions with a number and for those without."""
    out: dict[str, Any] = {}
    for record in records:
        if record.category not in ANSWERABLE:
            continue
        kind = "with_a_number" if named[record.qid] else "without"
        out.setdefault(record.system, {}).setdefault(kind, []).append(bool(record.correct))
    return {s: {k: share(v) for k, v in kinds.items()} for s, kinds in out.items()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("run", help="such as test__2026-12-22T23-26-14Z")
    run = parser.parse_args(argv).run
    lines = (RESULTS / "records" / f"{run}.jsonl").read_text(encoding="utf-8").splitlines()
    items = load_items(QUESTIONS / f"{run.split('__')[0]}.jsonl")
    named = {item.qid: bool(_NUMBER.search(item.question)) for item in items}
    now = dt.datetime.now(dt.UTC)
    result = {
        "schema_version": "1.0",
        "run_id": f"by_number__{run.split('__')[0]}__{now:%Y-%m-%dT%H-%M-%SZ}",
        "created_at": f"{now:%Y-%m-%dT%H:%M:%SZ}",
        "git_sha": get_git_sha(),
        "of_run": run,
        "systems": count([Record.model_validate_json(line) for line in lines], named),
    }
    text = json.dumps(result, indent=2)
    (RESULTS / f"{result['run_id']}.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

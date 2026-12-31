"""What went into this project, counted from its own files: ``uv run python -m evals.count_work``.

The README says these numbers, and scripts/claims.py holds it to the file that this writes.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from evals.saving import ROOT, save_result

DATASETS = ROOT / "evals" / "datasets"
RESULTS = ROOT / "evals" / "results"
#: Files of questions, and what each was written for.
QUESTIONS = {
    "to practise with": "questions/dev.jsonl",
    "of the final test": "questions/test.jsonl",
    "that need two facts": "two_facts/dev.jsonl",
    "for a detail that a record lacks": "missing_detail/dev.jsonl",
    "in people's own words, to practise with": "natural/dev.jsonl",
    "in people's own words, to test with": "natural/test.jsonl",
    "as people type them": "as_typed/questions.jsonl",
}


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def said_by(*command: str) -> str:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout


def number(pattern: str, text: str) -> int:
    found = re.findall(pattern, text, re.M)
    if not found:
        raise ValueError(f"nothing like {pattern} in: {text[-200:]}")
    return int(found[-1])


def asked_of_claude() -> dict[str, int]:
    """Replies kept from the runs. A run that only searched asked no model, and cost nothing."""
    runs = {
        p.stem: sum(1 for r in lines(p) if (r.get("cost_usd") or 0) > 0 and "query" not in r)
        for p in sorted((RESULTS / "records").glob("*.jsonl"))
        if not p.stem.startswith(("search__", "support__"))
    }
    asked = {name: count for name, count in runs.items() if count}
    return {"runs": len(asked), "replies": sum(asked.values())}


def history() -> dict[str, int]:
    """What git and GitHub know: the changes that mend something, and the pull requests that went in. ``gh`` has to be signed in."""
    subjects = said_by("git", "log", "--format=%s", "origin/main").splitlines()
    merged = said_by(
        *("gh", "api", "repos/kov-b/governed-news-rag/pulls?state=closed&per_page=100"),
        *("--jq", "[.[]|select(.merged_at)]|length"),
    )
    return {
        "changes": len(subjects),
        "repairs": sum(1 for s in subjects if re.match(r"fix(\(.*\))?:", s)),
        "pull_requests_merged": int(merged),
    }


def main() -> None:
    questions = {what: len(lines(DATASETS / file)) for what, file in QUESTIONS.items()}
    with (DATASETS / "people" / "questions.csv").open(encoding="utf-8") as file:
        questions["that a person wrote"] = sum(1 for _ in csv.DictReader(file))
    snapshot = json.loads(
        (ROOT / "data" / "snapshots" / "snap_v2.manifest.json").read_text("utf-8")
    )
    with gzip.open(ROOT / "data" / "demo" / "stories.jsonl.gz", "rt", encoding="utf-8") as file:
        stories = sum(1 for _ in file)
    collected = said_by(sys.executable, "-m", "pytest", "--collect-only", "-q")
    result: dict[str, Any] = {
        "kind": "count_of_the_work",
        "data": {
            "reports_read_from_gdelt": snapshot["gdelt_fetch"]["significant_events_parsed"],
            "days": snapshot["gdelt_fetch"]["days"],
            "news_events": snapshot["by_source"]["gdelt_event"],
            "company_documents": snapshot["by_source"]["tenant_doc"],
            "passages_to_search": snapshot["table_counts"]["chunks"],
            "stories_in_the_demo": stories,
        },
        "tests": {
            "python": number(r"^(\d+) tests? collected", collected),
            "in_a_browser": number(
                r"^Total: (\d+) tests", said_by("npx", "playwright", "test", "--list")
            ),
        },
        "questions": {**questions, "all": sum(questions.values())},
        "notes_with_and_without_a_hidden_order": len(lines(DATASETS / "attacks" / "attacks.jsonl")),
        "results_files": sum(1 for _ in RESULTS.glob("*.json")),
        "kept_from_claude": asked_of_claude(),
        "history": history(),
        "decisions": len(re.findall(r"^## \d+\. ", (ROOT / "docs/DECISIONS.md").read_text(), re.M)),
        "security_rules_with_a_test": len(
            re.findall(r"^\| S\d+ \|", (ROOT / "SECURITY.md").read_text("utf-8"), re.M)
        ),
    }
    save_result("work", result)


if __name__ == "__main__":
    main()

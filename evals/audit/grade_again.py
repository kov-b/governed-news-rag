"""Grades the saved answers of the final test again, with the grader as it is now.

    uv run python -m evals.audit.grade_again

No model is asked. Where code isn't sure and a second model decided at the time, that verdict stays.
Where code was sure and now isn't, there is no verdict yet: such answers are listed.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from evals.audit.to_exam import QUESTIONS, RUN
from evals.grading import grade_exactly
from evals.saving import save_result
from evals.schemas import Record, load_items


def again() -> dict[str, Any]:
    items = {i.qid: i for i in load_items(QUESTIONS / "test.jsonl")}
    file = RUN.parent / "records" / Path(json.loads(RUN.read_text())["records_file"]).name
    setups: dict[str, Counter[str]] = {}
    changed: list[dict[str, Any]] = []
    for line in file.read_text(encoding="utf-8").splitlines():
        record = Record.model_validate_json(line)
        item = items[record.qid]
        if item.expected_behavior != "answer":
            continue
        count = setups.setdefault(record.system, Counter())
        count["questions"] += 1
        count["right_before"] += record.correct is True
        now = record.correct
        # Lists of events are graded by the passages they cite. The records name these only.
        if record.graded_by == "code" and not record.declined and record.category != "timeline":
            now = grade_exactly(item, record.answer)
        count["right_now"] += now is True
        count["for_the_judge"] += now is None and record.correct is not None
        if now is not record.correct:
            changed.append(
                {"system": record.system, "qid": record.qid, "before": record.correct, "now": now}
            )
    return {
        "kind": "graded_again",
        "run": RUN.stem,
        "setups": {name: dict(count) for name, count in setups.items()},
        "changed": changed,
    }


if __name__ == "__main__":
    save_result("graded_again", again())

"""The saved final test, in the form that the exam auditor of graha-gati reads.

    uv run python -m evals.audit.to_exam FOLDER

Nothing is asked or graded again here: questions, answers and verdicts are taken as they were saved. The `grader.py` it writes calls `evals/grading.py` as it is, faults included.
Where code isn't sure, a second model decided at the time; the grader of the folder says so.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

from evals.schemas import Record, load_items

ROOT = Path(__file__).parents[2]
QUESTIONS = ROOT / "evals/datasets/questions"
RUN = ROOT / "evals/results/test__2026-12-22T23-26-14Z.json"

GRADER = '''"""Calls the grader of governed-news-rag as it is."""
import json, sys
sys.path[:0] = [{root!r}, {root!r} + "/src"]
from pathlib import Path
from evals.grading import grade_exactly
from evals.schemas import load_items

asked = json.loads(sys.stdin.read())
item = next(i for i in load_items(Path({questions!r})) if i.qid == asked["id"])
verdict = grade_exactly(item, asked["answer"])
print(json.dumps({{"passed": bool(verdict), "why": {{
    True: "code: it says the expected value",
    False: "code: it doesn't say the expected value",
    None: "code isn't sure, a second model decides",
}}[verdict]}}))
'''


def answers() -> list[tuple[Record, dict[str, Any]]]:
    """The 212 replies of the app to questions that have an answer, with what was expected."""
    items = {i.qid: i for i in load_items(QUESTIONS / "test.jsonl")}
    records = (
        RUN.parent
        / json.loads(RUN.read_text(encoding="utf-8"))["records_file"].split("results/")[-1]
    )
    out = []
    for line in records.read_text(encoding="utf-8").splitlines():
        record = Record.model_validate_json(line)
        item = items[record.qid]
        if record.system != "agent" or item.expected_behavior != "answer":
            continue
        out.append(
            (
                record,
                {
                    "id": record.qid,
                    "question": item.question,
                    "answer": record.answer or f"(declined) {record.decline_reason}",
                    "expected": "; ".join(item.expected_claims),
                    "passed": record.correct,
                    "why": f"graded by {record.graded_by}",
                    "kind": record.category,
                    "system": "the app",
                },
            )
        )
    return out


def main(folder: Path) -> None:
    folder.mkdir(parents=True)
    rows = [row for _, row in answers()]
    passed = sum(row["passed"] is True for row in rows)
    about = {
        "name": "Final test of governed-news-rag, 22 December 2026",
        "claims": [
            {
                "text": f"The app got {passed} of {len(rows)} questions right.",
                "passed": passed,
                "of": len(rows),
                "system": "the app",
            }
        ],
        "answers": "answers.jsonl",
        "practice": "practice.jsonl",
        "grader": "grader.py",
        "notes": (
            "The questions were made by code from the records, and most name an exact record. "
            "Nobody read them before the run. The two companies are invented. "
            "Questions that should be declined are counted apart."
        ),
    }
    (folder / "exam.yaml").write_text(yaml.safe_dump(about, sort_keys=False), encoding="utf-8")
    practice = [{"id": i.qid, "question": i.question} for i in load_items(QUESTIONS / "dev.jsonl")]
    for name, lines in (("answers", rows), ("practice", practice)):
        text = "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        (folder / f"{name}.jsonl").write_text(text, encoding="utf-8")
    grader = GRADER.format(root=str(ROOT), questions=str(QUESTIONS / "test.jsonl"))
    (folder / "grader.py").write_text(grader, encoding="utf-8")
    print(f"{passed} of {len(rows)} in {folder}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

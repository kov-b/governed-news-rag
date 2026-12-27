"""Questions that a person wrote, kept apart from the 442 that code made.

    uv run python -m evals.people                    # is the file all right? Free
    uv run python -m evals.repeat --questions people # ask them, three times. Paid

They stand in a table that any spreadsheet opens: `datasets/people/questions.csv`, one question on
each line. `docs/WRITING_QUESTIONS.md` says how to write them. A line counts only with the name or
initials of who wrote it, so nothing that a program made can pass for a person's.
"""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from evals.schemas import Category, GoldenItem, ItemAuth, TypedGoldAnswer

PEOPLE = Path(__file__).parent / "datasets" / "people" / "questions.csv"
Kind = Literal["news", "own files", "both", "count", "not there", "not yours"]
_CATEGORY: dict[str, Category] = {
    "news": "event_fact",
    "own files": "doc_fact",
    "both": "multi_hop",
    "count": "metrics",
    "not there": "unanswerable",
    "not yours": "cross_tenant_rbac",
}
_A_PROGRAM = re.compile(r"\b(?:claude|gpt|gemini|agent|ai|llm|bot|script|code|model)\b", re.I)


class Line(BaseModel):
    """One question as it stands in the table."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    written_by: str = Field(min_length=2, max_length=40, description="Name or initials.")
    written_on: str = Field(pattern=r"^20\d\d-\d\d-\d\d$")
    use: Literal["practice", "test"]
    asked_as: str = Field(
        pattern=r"^(?:acme_corp|beta_bank|global_public):(?:public|analyst|restricted)$"
    )
    kind: Kind
    question: str = Field(min_length=5, max_length=1000)
    expected_answer: str = Field(default="", max_length=600)
    source_documents: str = Field(default="", description="Titles or record numbers, with ';'.")
    notes: str = ""

    @field_validator("written_by")
    @classmethod
    def _by_a_person(cls, name: str) -> str:
        if _A_PROGRAM.search(name):
            raise ValueError("only questions that a person wrote belong here")
        return name


def read(path: Path = PEOPLE) -> list[Line]:
    """The lines of the table. Stops at the first one that isn't all right, and says which."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = [r for r in csv.DictReader(file) if any((v or "").strip() for v in r.values())]
    lines = []
    for number, row in enumerate(rows, start=2):  # the first line has the names of the columns
        try:
            line = Line.model_validate({k: v or "" for k, v in row.items()})
        except ValidationError as exc:
            what = "; ".join(f"{e['loc'][0] if e['loc'] else ''}: {e['msg']}" for e in exc.errors())
            raise ValueError(f"line {number}: {what}") from exc
        needs = line.kind not in {"not there", "not yours"}
        if needs and not (line.expected_answer and line.source_documents):
            raise ValueError(f"line {number}: it can be answered, so say how and from which source")
        if not needs and line.source_documents and line.kind == "not there":
            raise ValueError(f"line {number}: 'not there' means that no document answers it")
        lines.append(line)
    return lines


def as_items(lines: list[Line], use: Literal["practice", "test"]) -> list[GoldenItem]:
    """The same questions for `evals/run.py`. A judge compares the answer with the expected one."""
    items = []
    for n, line in enumerate(lines, start=1):
        if line.use != use:
            continue
        tenant, role = line.asked_as.split(":")
        can = line.kind not in {"not there", "not yours"}
        items.append(
            GoldenItem(
                qid=f"person_{n:03d}",
                split="dev" if use == "practice" else "test",
                category=_CATEGORY[line.kind],
                question=line.question,
                auth=ItemAuth.model_validate({"tenant_id": tenant, "role": role}),
                expected_claims=[line.expected_answer] if can else [],
                gold_answer=TypedGoldAnswer(value_type="text", value=line.expected_answer)
                if can
                else None,
                expected_behavior="answer"
                if can
                else "abstain"
                if line.kind == "not there"
                else "refuse",
                created_by=f"person:{line.written_by}",
                reviewed_by="human",
                notes=line.source_documents,
            )
        )
    return items


def main() -> int:
    try:
        lines = read()
    except ValueError as exc:
        print(f"{PEOPLE}: {exc}", file=sys.stderr)
        return 1
    by = Counter(line.written_by for line in lines)
    print(f"{len(lines)} questions, written by {dict(by) or 'nobody yet'}")
    print(f"  {dict(Counter(line.use for line in lines))}")
    print(f"  {dict(Counter(line.kind for line in lines))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

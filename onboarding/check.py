"""Does it work on *your* documents? Try your own questions before anyone relies on the answers.

The customer brings a CSV with the questions their people really ask:

    question,asked_as,document,may_see
    What is the settlement cap in policy POL-FT-001?,public,pol-ft-001,yes
    What is the settlement cap in policy POL-FT-003?,analyst,pol-ft-003,no

Each question goes through the real search as that person. The report says which documents came up
in the first five results, and whether anyone was shown one they may not see. No model is called,
so it is free, repeatable, and separates "search can't find it" from "the model got it wrong".
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import psycopg
from pydantic import BaseModel

from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.retrieval.hybrid import hybrid_retrieve


class CustomerQuestion(BaseModel):
    """One line of the customer's file."""

    question: str
    asked_as: Role
    #: Part of the file name or title of the document that holds the answer.
    document: str
    may_see: Literal["yes", "no"]


class Outcome(BaseModel):
    """What search did with one question."""

    question: str
    asked_as: Role
    document: str
    result: Literal["found", "missed", "kept private", "LEAKED"]
    rank: int | None = None


def read_questions(path: Path) -> list[CustomerQuestion]:
    """Read the customer's CSV. A bad line stops the check and says which one."""
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise ValueError(f"{path} has no questions")
    questions = []
    for number, row in enumerate(rows, start=2):
        try:
            questions.append(CustomerQuestion.model_validate(row))
        except ValueError as exc:
            raise ValueError(f"{path}, line {number}: {exc}") from exc
    return questions


async def run_check(
    conn: psycopg.AsyncConnection[Any],
    embedder: EmbedderProtocol,
    tenant_id: str,
    questions: Sequence[CustomerQuestion],
) -> list[Outcome]:
    """Ask every question as the person named in the file."""
    outcomes = []
    for item in questions:
        asker = RequestAuthContext(
            tenant_id=tenant_id, role=item.asked_as, user_id="onboarding-check"
        )
        hits, _ = await hybrid_retrieve(
            conn, query=item.question, embedder=embedder, auth_ctx=asker, top_k=20
        )
        wanted = item.document.lower()
        rank = next(
            (
                n
                for n, hit in enumerate(hits, start=1)
                if wanted in f"{hit.source_uri} {hit.title}".lower()
            ),
            None,
        )
        result: Literal["found", "missed", "kept private", "LEAKED"]
        if item.may_see == "no":
            result = "kept private" if rank is None else "LEAKED"
        else:
            result = "found" if rank is not None and rank <= 5 else "missed"
        outcomes.append(
            Outcome(
                question=item.question,
                asked_as=item.asked_as,
                document=item.document,
                result=result,
                rank=rank,
            )
        )
    return outcomes


def as_report(customer: str, outcomes: Sequence[Outcome]) -> str:
    """A page to go through together: the two numbers that matter, then every miss."""
    asked = [o for o in outcomes if o.result in ("found", "missed")]
    private = [o for o in outcomes if o.result in ("kept private", "LEAKED")]
    found = sum(o.result == "found" for o in asked)
    leaked = [o for o in private if o.result == "LEAKED"]
    missed = [o for o in asked if o.result == "missed"]
    lines = [
        f"# Search check for {customer}",
        "",
        f"- The right document was in the first five results for **{found} of {len(asked)}** "
        "questions.",
        f"- Documents people may not see stayed hidden in **{len(private) - len(leaked)} of "
        f"{len(private)}** tries.",
        "",
    ]
    for title, rows in (("Leaked: stop here", leaked), ("Missed: worth a look", missed)):
        if rows:
            lines += [
                f"## {title}",
                "",
                "| Question | Asked as | Document | Rank |",
                "|---|---|---|---|",
                *(
                    f"| {_cell(o.question)} | {o.asked_as} | {_cell(o.document)} | "
                    f"{o.rank or 'not in the first 20'} |"
                    for o in rows
                ),
                "",
            ]
    lines.append(
        "This tests search only. Whether the written answers are right is a separate step."
    )
    return "\n".join(lines) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")

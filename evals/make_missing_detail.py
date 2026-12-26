"""Make new questions in pairs: a record with the detail asked about, and without it.

    uv run python -m evals.make_missing_detail     # reads the files, needs no database

A question that names a record gets a second look when Claude declines (`SECOND_LOOK`). That must
not talk Claude into an answer that no document has. No other set of questions tests it: there,
whatever has no answer names no record. Code looks for the detail in the whole document before it
asks. The other half has an answer, asked the way that Claude once declined in the final test. That
test's records are left out.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

from evals.make_two_facts import unused_records
from evals.run import QUESTIONS
from evals.schemas import GoldenItem

OUT = QUESTIONS.with_name("missing_detail") / "dev.jsonl"
SEED = 20261226
HOW_MANY = 42
MADE_BY = "missing_detail:2026-12-26"
WITH_AN_ANSWER = (
    "Which facility in {country} has a {value} {unit} reserve ceiling effective {date} under"
    " record {code}?"
)

#: what is asked, and the words that would stand in a document that has it
DETAILS = [
    (
        "On what date does the reserve ceiling of control record {code} for {place} expire?",
        r"expir|valid (until|through)|sunset|end date",
    ),
    (
        "Who signed control record {code} for {place}?",
        r"\bsign(ed|atory|atories|ature)|approve[dr]|authori[sz]ed by",
    ),
    (
        "What was the reserve ceiling at {place} before control record {code} took effect?",
        r"previous|former|prior|superse|replac",
    ),
    (
        "How high is the fine if {place} exceeds the ceiling of control record {code}?",
        r"penalt|\bfine[sd]?\b|sanction",
    ),
    (
        "Which phone number does the memo with control record {code} give for {place}?",
        r"phone|hotline|\+\d{2}",
    ),
    (
        "How many people work at {place}, according to the memo with control record {code}?",
        r"employee|headcount|staff|\bFTE|personnel|workers",
    ),
]
_CODE = re.compile(r"Audited control record (\w+-\d+)")


def main() -> int:
    asked = (QUESTIONS / "test.jsonl").read_text(encoding="utf-8")
    texts = [p.read_text(encoding="utf-8") for p in Path("data/tenant_docs_v2").rglob("*.md")]
    documents = {match[1]: text for text in texts if (match := _CODE.search(text))}
    records = unused_records(asked)
    random.Random(SEED).shuffle(records)  # noqa: S311 - to mix, not to hide
    items: list[GoldenItem] = []
    there: list[GoldenItem] = []
    for record in records:
        ask, words = DETAILS[len(items) % len(DETAILS)]
        if len(items) == HOW_MANY:
            break
        if re.search(words, documents[record["code"]], re.IGNORECASE):
            continue
        who = {"tenant_id": record["tenant_id"], "role": record["access_role"]}
        there.append(
            GoldenItem.model_validate(
                {
                    "qid": f"detail_there_{len(there) + 1:03d}",
                    "split": "dev",
                    "category": "doc_fact",
                    "question": WITH_AN_ANSWER.format(**record),
                    "auth": who,
                    "gold_doc_ids": [record["doc_id"]],
                    "gold_spans": [{"doc_id": record["doc_id"], "text": record["says"]}],
                    "expected_claims": [record["says"]],
                    "expected_behavior": "answer",
                    "gold_answer": {"value_type": "entity", "value": record["place"]},
                    "acceptable_variants": [record["place"]],
                    "created_by": MADE_BY,
                }
            )
        )
        items.append(
            GoldenItem.model_validate(
                {
                    "qid": f"missing_detail_{len(items) + 1:03d}",
                    "split": "dev",
                    "category": "unanswerable",
                    "question": ask.format(**record),
                    "auth": who,
                    "expected_behavior": "abstain",
                    "expected_claims": ["The document has the record and not this detail."],
                    "created_by": MADE_BY,
                    "notes": f"not in the document: {words}",
                }
            )
        )
    text = "".join(item.model_dump_json() + "\n" for item in items + there)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(json.dumps({"without an answer": len(items), "with one": len(there)}))
    print(hashlib.sha256(text.encode()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Make new questions that need two facts, to see if Claude invents a link between them.

    uv run python -m evals.make_two_facts     # needs the full data in the database: make data

The final test may only be asked once, so a change that came after it needs new questions. Each
uses a company record that no other question mentions. Its news event is from the same country, and
from the same day where there is one: that is where an invented link is most tempting.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path
from typing import Any, LiteralString

import psycopg
from psycopg.rows import dict_row

from evals.run import QUESTIONS
from evals.schemas import GoldenItem
from gdelt_intel.config import Settings

OUT = QUESTIONS.with_name("two_facts") / "dev.jsonl"
DOCUMENTS = Path("data/tenant_docs_v2")
SEED = 20261224
TWO_FACTS, FOLLOW_UPS = 80, 40
MADE_BY = "two_facts:2026-12-24"

_RECORD = re.compile(
    r"Audited control record (?P<code>[A-Z]{3}-\d{4}) for (?P<place>.+?) \((?P<country>[A-Z]{2})\)"
    r" mandates a binding operational reserve ceiling of (?P<value>[\d.]+) (?P<unit>\S+)"
    r" effective (?P<date>\d{4}-\d{2}-\d{2})\."
)
_EVENT: LiteralString = """
    SELECT d.doc_id::text, d.cluster_id, c.event_date, c.text
    FROM chunks c JOIN documents d USING (doc_id)
    WHERE d.source_type = 'gdelt_event' AND c.country_iso2 = %s AND NOT d.cluster_id = ANY(%s)
    ORDER BY abs(c.event_date - %s::date), md5(d.cluster_id)
    LIMIT 1
"""


def unused_records(asked: str) -> list[dict[str, Any]]:
    """The control records that no question mentions yet, each with its document.

    They come from the files. The database would show this script nothing: it isn't signed in.
    """
    found = []
    for path in sorted(DOCUMENTS.rglob("*.md")):
        _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
        match = _RECORD.search(body)
        if match and match["code"] not in asked:
            about = dict(re.findall(r'^(\w+): "?(.*?)"?$', head, re.MULTILINE))
            found.append({**about, **match.groupdict(), "says": match[0]})
    return found


def two_facts(n: int, record: dict[str, Any], event: dict[str, Any]) -> GoldenItem:
    """One company record and one news event, asked for together, in two ways of asking."""
    code, place, unit, value = (record[k] for k in ("code", "place", "unit", "value"))
    cluster, day = event["cluster_id"], event["event_date"]
    mentions = re.findall(r"(\d+) mentions", event["text"])[0]
    question = (
        f"Combining {code} ({place}) and event cluster [{cluster}] ({day}), state both the mandated"
        f" reserve ceiling ({unit}) and the event's aggregated mention count."
        if n % 2
        else f"What reserve ceiling does control record {code} set for {place}, and how many"
        f" mentions did event cluster [{cluster}] of {day} get?"
    )
    return _item(
        f"two_facts_{n:03d}",
        "multi_hop",
        question,
        record,
        gold_doc_ids=[record["doc_id"], event["doc_id"]],
        gold_spans=[
            {"doc_id": record["doc_id"], "text": record["says"]},
            {"doc_id": event["doc_id"], "text": event["text"].split("\n")[0]},
        ],
        expected_claims=[
            f"{code} sets a {value} {unit} ceiling at {place}.",
            f"Cluster [{cluster}] logged {mentions} mentions.",
        ],
        gold_answer={"value_type": "text", "value": f"{value} {unit}; {mentions} mentions"},
        acceptable_variants=[f"{value} / {mentions}"],
        notes="same day" if str(day) == record["event_date"] else "",
    )


def follow_up(n: int, record: dict[str, Any]) -> GoldenItem:
    """A third question about the same record, which calls the place "it"."""
    code, place, unit, value = (record[k] for k in ("code", "place", "unit", "value"))
    return _item(
        f"two_facts_followup_{n:03d}",
        "conversational_followup",
        f"What exact reserve ceiling value and unit does control record {code} mandate for it?",
        record,
        gold_doc_ids=[record["doc_id"]],
        gold_spans=[{"doc_id": record["doc_id"], "text": record["says"]}],
        expected_claims=[record["says"]],
        gold_answer={"value_type": "number", "value": float(value), "unit": unit},
        acceptable_variants=[f"{value} {unit}", value],
        prior_turns=[
            {
                "question": f"Which facility is governed by control record {code}?",
                "answer": f"Control record {code} applies to {place} ({record['country']}).",
            },
            {
                "question": f"When does that {place} control record take effect?",
                "answer": f"It takes effect on {record['date']}.",
            },
        ],
    )


def _item(
    qid: str, category: str, question: str, record: dict[str, Any], **more: Any
) -> GoldenItem:
    return GoldenItem.model_validate(
        {
            "qid": qid,
            "split": "dev",
            "category": category,
            "question": question,
            "auth": {"tenant_id": record["tenant_id"], "role": record["access_role"]},
            "expected_behavior": "answer",
            "created_by": MADE_BY,
            **more,
        }
    )


def main() -> int:
    asked = "".join((QUESTIONS / f"{split}.jsonl").read_text() for split in ("dev", "test"))
    clusters = re.findall(r"cls_[0-9a-f]+", asked)
    dsn = Settings().eval_database_url.get_secret_value()
    items: list[GoldenItem] = []
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        records = unused_records(asked)
        random.Random(SEED).shuffle(records)  # noqa: S311 - to mix, not to hide
        for n, record in enumerate(records[:TWO_FACTS], 1):
            event = db.execute(
                _EVENT, (record["country"], clusters, record["event_date"])
            ).fetchall()[0]
            clusters.append(event["cluster_id"])
            items.append(two_facts(n, record, event))
    rest = records[TWO_FACTS : TWO_FACTS + FOLLOW_UPS]
    items += [follow_up(n, record) for n, record in enumerate(rest, 1)]
    text = "".join(item.model_dump_json() + "\n" for item in items)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    same_day = sum(item.notes == "same day" for item in items)
    print(json.dumps({"questions": len(items), "with an event of the same day": same_day}))
    print(hashlib.sha256(text.encode()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

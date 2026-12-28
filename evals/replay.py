"""Put saved answers of this app through today's code. No model, no key, no cost.

    uv run python -m evals.replay test__2026-12-22T23-26-14Z

Another AI that went through saved answers found five faulty ones from this app, all with one cause: the
right document, but the wrong part of it. Code now moves the pointer. And our internal word "hop" no
longer reaches a reader. The final test can't be asked a second time, so this shows on its saved
answers what the new code changes, and that no fact and no verdict is among it.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from evals.grading import grade_exactly
from evals.run import QUESTIONS, RESULTS
from evals.schemas import ANSWERABLE, GoldenItem, Record, load_items
from gdelt_intel.agent.guardrails import (
    facts_held,
    facts_in,
    point_at_the_right_part,
    takes_it_from_the_question,
)
from gdelt_intel.agent.state import plain_words
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import get_git_sha
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.db.rls import tenant_tx

_CITED_SENTENCE = re.compile(r"([^\[\]]*(?:\[(?!\d+\])[^\[\]]*\][^\[\]]*)*)((?:\s*\[\d+\])+)")
_JARGON = re.compile(r"\bhop_\d|\b(?:two|both|these|the|separate|provided) hops\b")


class Replay(BaseModel):
    """What today's code makes of the saved answers, written once and never edited."""

    schema_version: str = "1.0"
    run_id: str
    created_at: str = Field(
        default_factory=lambda: dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    git_sha: str
    of_run: str
    #: Answers that name passages. Counts come from the counting tool and have none.
    answers: int
    #: How many state a record number, a date or a figure that no passage they name has.
    fact_outside_the_named_parts: dict[str, int]
    pointer_moved: list[str]
    still_outside: list[str]
    internal_names: dict[str, int]
    facts_changed: list[str]
    #: Sentences with a figure that only the question names. Today they are taken out.
    sentences: int = 0
    taken_from_the_question: int = 0
    verdicts_checked: int
    verdicts_changed: list[str]


def sentences(record: Record) -> list[tuple[str, list[str]]]:
    """The sentences of a saved answer, each with the passages it names."""
    found = []
    for text, marks in _CITED_SENTENCE.findall(record.answer):
        numbers = [int(n) for n in re.findall(r"\d+", marks)]
        found.append((text, [record.cited[n - 1] for n in numbers if n <= len(record.cited)]))
    return found


async def replay(records: list[Record], items: dict[str, GoldenItem], run: str) -> Replay:
    """Compare what was shown then with what would be shown today."""
    settings = Settings()
    pools = DatabasePools(settings.model_copy(update={"database_url": settings.eval_database_url}))
    await pools.open()
    before: list[str] = []
    after: list[str] = []
    moved: list[str] = []
    jargon = {"before": 0, "after": 0}
    changed: list[str] = []
    verdicts: list[str] = []
    checked = named = said = only_asked = 0
    try:
        for r in records:
            plain = plain_words(r.answer)
            jargon["before"] += bool(_JARGON.search(r.answer))
            jargon["after"] += bool(_JARGON.search(plain))
            if facts_in(plain) != facts_in(r.answer):
                changed.append(r.qid)
            passages, texts = await _passages(pools, r)
            outside = {"before": False, "after": False}
            today = dict.fromkeys(r.cited)
            for text, named_then in sentences(r):
                if passages and "query_event_metrics" not in r.tools:
                    said += 1
                    asked = items[r.qid].question
                    only_asked += takes_it_from_the_question(text, asked, passages, texts)
                ids = [i for i in named_then if i in passages]
                right = point_at_the_right_part(text, ids, passages, texts)
                if right != ids:
                    today |= dict.fromkeys(right)
                    if r.qid not in moved:
                        moved.append(r.qid)
                for when, chosen in (("before", ids), ("after", right)):
                    held = {f for i in chosen for f in facts_held(passages[i], texts[i])}
                    shown = text if when == "before" else plain_words(text)
                    outside[when] |= bool(facts_in(shown) - held)
            if passages and "query_event_metrics" not in r.tools:
                named += 1
                before += [r.qid] * outside["before"]
                after += [r.qid] * outside["after"]
            if r.category in ANSWERABLE:
                # Both by today's grader, which was itself corrected between the runs.
                then = [texts[c] for c in r.cited if c in texts]
                now = [texts[c] for c in today if c in texts]
                verdict = grade_exactly(items[r.qid], r.answer, cited_passages=then)
                if verdict is None:
                    continue  # it was for the judge to say
                checked += 1
                if grade_exactly(items[r.qid], plain, cited_passages=now) != verdict:
                    verdicts.append(r.qid)
    finally:
        await pools.close()
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    return Replay(
        run_id=f"replay__{run.split('__')[0]}__{stamp}",
        git_sha=get_git_sha(),
        of_run=run,
        answers=named,
        fact_outside_the_named_parts={"before": len(before), "after": len(after)},
        pointer_moved=moved,
        still_outside=after,
        internal_names=jargon,
        facts_changed=changed,
        sentences=said,
        taken_from_the_question=only_asked,
        verdicts_checked=checked,
        verdicts_changed=verdicts,
    )


async def _passages(
    pools: DatabasePools, record: Record
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """The passages Claude had in front of it, read again with the asker's own access."""
    asker = RequestAuthContext(tenant_id=record.tenant_id, role=record.role, user_id="replay")
    ids = list(dict.fromkeys([*record.passages, *record.cited]))
    ids = [i for i in ids if re.fullmatch(r"[0-9a-f-]{36}", i)]
    async with pools.reader.connection() as conn, tenant_tx(conn, asker), conn.cursor() as cur:
        await cur.execute(
            "SELECT chunk_id::text, doc_id::text, title, event_date::text, text FROM chunks"
            " WHERE chunk_id = ANY(%s::uuid[])",
            (ids,),
        )
        rows = {str(r[0]): r for r in await cur.fetchall()}
    passages = {
        i: {"doc_id": rows[i][1], "title": rows[i][2], "event_date": rows[i][3]}
        for i in ids
        if i in rows
    }
    return passages, {i: str(rows[i][4]) for i in passages}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("run", help="such as test__2026-12-22T23-26-14Z")
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args(argv)
    lines = (args.results / "records" / f"{args.run}.jsonl").read_text(encoding="utf-8")
    records = [Record.model_validate_json(line) for line in lines.splitlines()]
    mine = [r for r in records if r.system == "agent" and not r.declined and not r.error]
    items = {i.qid: i for s in ("dev", "test") for i in load_items(QUESTIONS / f"{s}.jsonl")}
    result = asyncio.run(replay(mine, items, args.run))
    (args.results / f"{result.run_id}.json").write_text(
        result.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    print(result.model_dump_json(indent=2))
    return 1 if result.facts_changed or result.verdicts_changed else 0


if __name__ == "__main__":
    raise SystemExit(main())

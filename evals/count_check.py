"""How good is the check of counts? Two errors, on the demo's real table. No model, no cost.

    uv run python -m evals.count_check

The check (agent/counts.py) can be wrong in two ways: it takes out a right sentence, or it lets a
wrong figure through. Making one of them small is easy. So both are counted, on tables of 7, 10, 30
and 50 countries and on the table of days, for today's rule and for the one before.

The sentences are ours, in many wordings, and say nothing about how Claude words it. So the answers
with a count that were saved in earlier runs go through the check as well. Their tables were never
saved. They are asked from the database again, which costs nothing and gives the same numbers.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import gzip
import itertools
import json
import random
import re
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import psycopg
from pydantic import ValidationError

from evals.replay import sentences
from evals.run import QUESTIONS, RESULTS, share
from evals.saving import save_result
from evals.schemas import Record, load_items
from gdelt_intel.agent.guardrails import states_what_nobody_says
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.mcp_server.tools import QueryEventMetricsInput, execute_query_event_metrics

STORIES = Path("data/demo/stories.jsonl.gz")
SIZES = (7, 10, 30, 50)
Row = tuple[str, int, int]  # name, events, mentions


def _table(group_by: str, rows: list[Row], total: tuple[int, int], more: bool) -> str:
    return json.dumps(
        {
            "counted": {
                "date_from": "2026-11-14",
                "date_to": "2026-12-13",
                "country": "all countries",
                "event_type": "all types",
                "actor": "all actors",
            },
            "group_by": group_by,
            "buckets": [{"bucket": n, "event_count": e, "total_mentions": m} for n, e, m in rows],
            "total_events": total[0],
            "total_mentions": total[1],
            "more_buckets": more,
        }
    )


def _counted(key: Callable[[dict[str, Any]], str]) -> list[Row]:
    events: Counter[str] = Counter()
    mentions: Counter[str] = Counter()
    with gzip.open(STORIES, "rt", encoding="utf-8") as lines:
        for story in map(json.loads, lines):
            events[key(story)] += 1
            mentions[key(story)] += int(story["num_mentions"] or 0)
    return [(name, n, mentions[name]) for name, n in events.items()]


def the_rule_before(sentence: str, table: str) -> bool:
    """What was let through until 27 December: any sum or difference of two counts."""
    figures = re.findall(r"(?<![\w.-])\d[\d,]*(?![\w.-])", table)
    some = sorted({int(n.replace(",", "")) for n in figures}, reverse=True)[:60]
    known = set(some) | {sum(some)} | {a + b for a in some for b in some}
    known |= {abs(a - b) for a in some for b in some}
    known |= {round(100 * n / whole) for whole in {sum(some), *some[:1]} if whole for n in some}
    known |= {round(some[0] / days) for days in range(2, 32)}
    without_days = re.sub(r"\b20\d\d-\d\d-\d\d\b", " ", sentence)
    said = re.findall(r"\b(?!(?:19|20)\d\d\b)\d[\d,]{2,}\b|\b\d{1,2}(?=%)", without_days)
    return all(int(n.replace(",", "")) in known for n in said)


def the_rule_now(sentence: str, table: str) -> bool:
    source = {"metrics:1": {"source_type": "gdelt_metrics", "title": "Counts"}}
    return not states_what_nobody_says(sentence, "How many?", source, {"metrics:1": table})


def _right(rows: list[Row], total: tuple[int, int], rng: random.Random) -> Iterator[str]:
    """Sentences that are true of the table, in the wordings we could think of."""
    ranked = sorted(rows, key=lambda r: -r[1])
    for _ in range(12):
        a, b, c, d = rng.sample(rows, 4)
        yield f"{a[0]} had {a[1]} events."
        yield f"I found {a[1]:,} events in {a[0]}, with {a[2]:,} mentions."
        yield f"There were {a[1]} events in {a[0]} and {b[1]} in {b[0]}."
        yield f"{a[0]} ({a[1]}), {b[0]} ({b[1]}) and {c[0]} ({c[1]})."
        yield f"{a[0]} and {b[0]} had {a[1] + b[1]:,} events together."
        yield f"{a[0]}, {b[0]} and {c[0]} had {a[1] + b[1] + c[1]:,} events together."
        four = a[1] + b[1] + c[1] + d[1]
        yield f"In all, {a[0]}, {b[0]}, {c[0]} and {d[0]} account for {four:,} events."
        yield f"Of {total[0]:,} events, {a[1]} were in {a[0]}."
        yield f"{a[0]} had {round(100 * a[1] / total[0])}% of all events."
        more, less = (a, b) if a[1] >= b[1] else (b, a)
        yield f"{more[0]} had {more[1] - less[1]} more events than {less[0]}."
        yield f"With {a[1]} events, {a[0]} is ahead of some and behind others."
        yield f"{a[0]}: {a[1]} events, {a[2]:,} mentions"
        yield f"The number for {a[0]} is {a[1]}, out of {total[0]:,} in total."
    yield f"I found {total[0]:,} events in total."
    yield f"The total is {total[0]:,} events with {total[1]:,} mentions."
    first, second = ranked[:2]
    yield f"{first[0]} had the most with {first[1]}, followed by {second[0]} with {second[1]}."
    yield f"The top three together had {sum(r[1] for r in ranked[:3]):,} events."
    yield f"The highest count was {ranked[0][1]}."


def _wrong_for_one(rows: list[Row]) -> Iterator[str]:
    """Every figure from 100 to 999 that isn't the row's own, for every row."""
    for name, events, _ in rows:
        for figure in range(100, 1000):
            if figure != events:
                yield f"{name} had {figure} events."


def _wrong_otherwise(rows: list[Row], total: tuple[int, int], rng: random.Random) -> Iterator[str]:
    """Figures that stand in the table or can be worked out from it, given to the wrong ones."""
    for _ in range(60):
        a, b, c, d = rng.sample(rows, 4)
        if a[1] != b[1]:
            yield f"{a[0]} had {b[1]} events and {b[0]} had {a[1]}."
        if c[1]:
            yield f"{a[0]} and {b[0]} had {a[1] + b[1] + c[1]:,} events together."
        if a[1] + b[1] + c[1] != total[0]:
            yield f"I found {a[1] + b[1] + c[1]:,} events in total."
        if d[1] != c[1]:
            yield f"{a[0]}, {b[0]} and {c[0]} had {a[1] + b[1] + d[1]:,} events together."


def _errors(rows: list[Row], total: tuple[int, int], group_by: str, more: bool) -> dict[str, Any]:
    table = _table(group_by, rows, total, more)
    rng = random.Random(27)  # noqa: S311 - the same sentences every time
    right = list(dict.fromkeys(_right(rows, total, rng)))
    # figures under 100 without a unit are not looked at (docs/AUDIT.md), so they prove nothing
    looked_at = re.compile(r"\b(?!(?:19|20)\d\d\b)\d[\d,]{2,}\b")
    otherwise = [s for s in _wrong_otherwise(rows, total, rng) if looked_at.search(s)]
    out: dict[str, Any] = {"rows": len(rows)}
    for name, rule in (("before", the_rule_before), ("now", the_rule_now)):
        removed = [s for s in right if not rule(s, table)]
        out[name] = {
            "right_sentences_removed": share([s in removed for s in right]),
            "wrong_figures_for_one_shown": share(
                [rule(s, table) for s in itertools.islice(_wrong_for_one(rows), 0, None, 7)]
            ),
            "other_wrong_figures_shown": share([rule(s, table) for s in otherwise]),
            "examples_removed": removed[:8],
            "examples_shown": [s for s in otherwise if rule(s, table)][:8],
        }
    return out


async def _asked_again(
    pools: DatabasePools, params: QueryEventMetricsInput, who: RequestAuthContext
) -> str:
    for attempt in range(4):
        try:
            async with pools.reader.connection() as conn:
                said = await execute_query_event_metrics(conn, params=params, auth_ctx=who)
            break
        except psycopg.errors.QueryCanceled:  # a cold database is slow at first
            if attempt == 3:
                raise
    return json.dumps({k: v for k, v in said.items() if k not in ("events", "most_reported")})


async def saved_answers() -> dict[str, Any]:
    """The answers that `evals/figures.py` had to leave out, with their tables asked for again."""
    items = {i.qid: i for s in ("dev", "test") for i in load_items(QUESTIONS / f"{s}.jsonl")}
    settings = Settings()
    pools = DatabasePools(settings.model_copy(update={"database_url": settings.eval_database_url}))
    await pools.open()
    who = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="count-check")
    answers = 0
    tables: dict[str, str] = {}
    kept: list[bool] = []
    out: list[dict[str, str]] = []
    try:
        for path in sorted((RESULTS / "records").glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    r = Record.model_validate_json(line)
                except ValidationError:
                    continue
                if r.system != "agent" or r.category != "metrics" or r.declined or not r.answer:
                    continue
                asked = items[r.qid].question
                days = re.findall(r"20\d\d-\d\d-\d\d", asked)
                where = re.search(r"\bin ([A-Z]{2}) under CAMEO root code (\d\d)", asked)
                if len(days) != 2 or not where:
                    continue
                params = QueryEventMetricsInput(
                    date_from=dt.date.fromisoformat(days[0]),
                    date_to=dt.date.fromisoformat(days[1]),
                    country=where[1],
                    root_code=where[2],
                    group_by="day",
                    limit=50,
                )
                if asked not in tables:
                    tables[asked] = await _asked_again(pools, params, who)
                answers += 1
                source = {"metrics:1": {"source_type": "gdelt_metrics", "title": "Counts"}}
                for text, _ in sentences(r):
                    bad = states_what_nobody_says(text, asked, source, {"metrics:1": tables[asked]})
                    kept.append(not bad)
                    if bad:
                        out.append({"run": path.stem, "question": r.qid, "sentence": text})
    finally:
        await pools.close()
    return {"answers": answers, "sentences": len(kept), "taken_out": len(out), "which": out}


def main() -> int:
    names = load_reference_tables().iso2_to_name
    countries = sorted(
        _counted(lambda s: str(s["action_country_iso2"] or "XX")), key=lambda r: (-r[1], r[0])
    )
    total = sum(r[1] for r in countries), sum(r[2] for r in countries)
    named = [(f"{names[c]} ({c})" if c in names else c, e, m) for c, e, m in countries]
    days = sorted(_counted(lambda s: str(s["event_date"])))
    result = {
        "countries": {str(n): _errors(named[:n], total, "country", len(named) > n) for n in SIZES},
        "days": _errors(days, total, "day", False),
        "saved_answers": asyncio.run(saved_answers()),
    }
    save_result("count_check", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""A part of a question that names a long time. The planner test of 31 December 2026 ran into it: an
invented visitor asked three questions in a row and read three times that something is broken."""

from __future__ import annotations

import datetime as dt

import pytest

from gdelt_intel.agent.steps.plan import _filters_of_part

TODAY = dt.date(2026, 12, 13)


@pytest.mark.parametrize(
    "part",
    [
        "How many articles about attacks in Sudan since mid-November 2026?",
        "attacks in Ukraine since November",
        "protests in France in November and December 2026",
    ],
)
def test_a_part_never_asks_for_more_days_than_the_tool_server_allows(part: str) -> None:
    found = _filters_of_part(part, today=TODAY, since=(None, None), max_days=31)
    first, last = (dt.date.fromisoformat(found[k]) for k in ("date_from", "date_to"))
    assert last == TODAY  # the latest days are the ones that stay
    assert (last - first).days == 31


def test_a_short_time_stays_as_it_is() -> None:
    found = _filters_of_part(
        "strikes in Chile from 2026-12-01 to 2026-12-05",
        today=TODAY,
        since=(None, None),
        max_days=31,
    )
    assert (found["date_from"], found["date_to"]) == ("2026-12-01", "2026-12-05")

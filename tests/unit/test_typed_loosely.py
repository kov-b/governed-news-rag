"""Questions the way people type them: small letters, "the day before yesterday", "how many memos".

Each of the first ones got a wrong answer on the live demo on 29 December 2026.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from gdelt_intel.agent.replies import wants_more_than_a_search
from gdelt_intel.agent.state import AgentDeps
from gdelt_intel.agent.steps.intent import deterministic_intent, parse_intent_node
from gdelt_intel.api.models import QueryRequest
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.clock import FixedClock
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.retrieval.exact import extract_identifiers
from gdelt_intel.retrieval.query_parser import parse_query_filters

pytestmark = pytest.mark.unit
SUNDAY = dt.date(2026, 12, 13)


@pytest.mark.parametrize(
    ("question", "records"),
    [
        ("what limit does acm-2066 set for busan?", ["ACM-2066"]),
        ("whats the limit in acm 2138", ["ACM-2138"]),
        ("ACM–2066 please", ["ACM-2066"]),  # noqa: RUF001 - a phone types this dash by itself
        ("btb2002 limit?", ["BTB-2002"]),
        ("compare acm-2048 and Acm 2066", ["ACM-2048", "ACM-2066"]),
        ("Acm-2048?", ["ACM-2048"]),
        ("record acm2048 pls", ["ACM-2048"]),
        ("ACM - 2048 limit", ["ACM-2048"]),
        ("(btb-2024)", ["BTB-2024"]),
        ("acm_2048", ["ACM-2048"]),
        ("ACM‑2066", ["ACM-2066"]),  # noqa: RUF001
        ("Btb 2024 vs btb 2034", ["BTB-2024", "BTB-2034"]),
        ("ACM−2066 and acm–2048", ["ACM-2066", "ACM-2048"]),  # noqa: RUF001
        ("acm#2066", ["ACM-2066"]),
        ("AcM-2066's limit", ["ACM-2066"]),
        ("by end-2026", []),
        ("the non-2026 files", []),
        ("dez-2026", []),
        ("okt-2026 news", []),
        ("a one-2024 thing", []),
        ("our 2026 plan", []),
        ("acm 20660 tonnes", []),
        ("acme-2066", []),
        ("acm in 2026?", []),
        ("sun-2026", []),
        ("from mai-2026 on", []),
        ("news from mid-2026", []),
        ("what happened in may-2026", []),
        ("the pre-2020 rules", []),
        ("acme 2066 tonnes", []),
        ("we moved 2066 tonnes", []),
    ],
)
def test_a_record_number_counts_however_it_is_typed(question: str, records: list[str]) -> None:
    asked = QueryRequest(question=question, earlier_questions=[question])
    assert extract_identifiers(asked.question) == records
    assert extract_identifiers(asked.earlier_questions[0]) == records


@pytest.mark.parametrize(
    ("question", "first", "last"),
    [
        ("What happened in Israel the day before yesterday?", "2026-12-11", "2026-12-11"),
        ("What happened in Israel two days ago?", "2026-12-11", "2026-12-11"),
        ("What was in the news from Iran a week ago?", "2026-12-06", "2026-12-06"),
        ("What was in the news from Nigeria before 18 November?", "2026-10-19", "2026-11-17"),
        ("What was in the news from Nigeria before November 18?", "2026-10-19", "2026-11-17"),
        ("What happened in Kenya the day before 18 November?", "2026-11-17", "2026-11-17"),
        ("What happened in Kenya two days before 5 December?", "2026-12-03", "2026-12-04"),
        ("What was the news from Iran in the week before 5 December?", "2026-11-28", "2026-12-04"),
        ("What happened in Kenya before December?", "2026-11-01", "2026-11-30"),
        ("News from India after 20 November and before 1 December?", "2026-11-20", "2026-11-30"),
        ("What happened in Iran three days ago?", "2026-12-10", "2026-12-10"),
        ("What happened in Iran 2 weeks ago?", "2026-11-29", "2026-11-29"),
        ("What changed in Iran since a week ago?", "2026-12-06", "2026-12-13"),
        ("What happened in Peru before the 8th of December?", "2026-11-08", "2026-12-07"),
        ("What happened in Peru before 2026-12-08?", "2026-11-08", "2026-12-07"),
        ("Day before yesterday in Israel?", "2026-12-11", "2026-12-11"),
        ("What happened in Peru on December 8?", "2026-12-08", "2026-12-08"),
        ("What happened in Peru between 7 and 9 December?", "2026-12-07", "2026-12-09"),
        ("What happened in the last 3 days in Peru?", "2026-12-10", "2026-12-13"),
        ("What happened in Kenya in November?", "2026-11-01", "2026-11-30"),
        ("news from Kenya today", "2026-12-13", "2026-12-13"),
        ("What has never happened before in Kenya?", "None", "None"),
        ("Which rule was there before the audit?", "None", "None"),
        ("What did he say before he left on 5 December?", "2026-12-05", "2026-12-05"),
        ("What happened yesterday before noon in Iran?", "2026-12-12", "2026-12-12"),
        ("Ten years ago in Kenya?", "None", "None"),
        ("What was reported from Japan prior to 1 December?", "2026-11-01", "2026-11-30"),
        ("earlier than 20 November in Nigeria?", "2026-10-21", "2026-11-19"),
        ("Iran since three days ago", "2026-12-10", "2026-12-13"),
        ("Kenya, one week before 13 December", "2026-12-06", "2026-12-12"),
        # and these stay as they were
        ("What happened in Israel yesterday?", "2026-12-12", "2026-12-12"),
        ("What was in the news from Iran on 18 November?", "2026-11-18", "2026-11-18"),
        ("What was in the news from Iran since 10 December?", "2026-12-10", "2026-12-13"),
    ],
)
def test_a_day_is_the_day_that_was_meant(question: str, first: str, last: str) -> None:
    read = parse_query_filters(question, reference_date=SUNDAY)
    assert (str(read.date_from), str(read.date_to)) == (first, last)


@pytest.mark.parametrize(
    ("question", "all_files"),
    [
        ("What is the highest ceiling at Antwerp?", True),
        ("What's the lowest limit for Busan?", True),
        ("What is the average of our limits?", True),
        ("What is the strictest limit at Gdansk?", True),
        ("What's the maximum reserve in Rotterdam?", True),
        ("Average limit across our sites?", True),
        ("What is the top ceiling for Hamburg?", True),
        ("What is the average of all ceilings?", True),
        ("What are the lowest reserves in Pune?", True),
        ("What's our average reserve limit?", True),
        ("What is the longest reserve period at Monterrey?", True),
        ("Highest limit in Busan?", True),
        ("Give me the average limit for Busan", True),
        ("What is the average age of our suppliers?", False),
        ("What is the maximum speed at the port of Busan?", False),
        ("What is the highest mountain near our offices?", False),
        ("What is the average wait at the ports of Kenya?", False),
        ("What is the maximum temperature for the vaccines?", False),
        ("What is the most important limit to know in ACM-2066?", False),
        ("What is the longest strike in France?", False),
        ("What is the average salary in Peru?", False),
        ("What is the largest port in the world?", False),
        ("What was the biggest protest in Kenya?", False),
        ("tell me the lowest limit in Pune", True),
        ("mean of the limits at Gdansk?", True),
        ("What is the maximum stay for a container in Rotterdam?", False),
        ("What is the largest city in Brazil?", False),
        ("What is the maximum reserve limit in ACM-2066?", False),
        ("What is the average rainfall in Peru?", False),
    ],
)
def test_a_question_that_needs_every_file_says_so(question: str, all_files: bool) -> None:
    assert bool(wants_more_than_a_search(question)) is all_files


class _CallsItACount:
    """What Claude says of every "how many"."""

    model_name = "stand-in"

    async def generate_structured(self, *, schema: Any, **_: Any) -> Any:
        return schema(task="metrics"), LLMUsage(model="stand-in")


@pytest.mark.parametrize(
    ("question", "task"),
    [
        ("How many memos do we have about Suez North Staging?", "lookup"),
        ("How many of our records name Busan?", "lookup"),
        ("How many files mention Busan?", "lookup"),
        ("How many internal documents are about gifts?", "lookup"),
        ("Number of memos on Jurong?", "lookup"),
        ("How many of the policies cover travel?", "lookup"),
        ("How many records do we have?", "lookup"),
        ("How many storage limits are there for Hamburg?", "lookup"),
        ("How many limits did we set in November?", "lookup"),
        ("how many of our files are from December", "lookup"),
        ("How many different memos name Santos?", "lookup"),
        ("how many acme records are there", "lookup"),
        ("How many protests broke records in India?", "metrics"),
        ("How many countries set limits on exports?", "metrics"),
        ("How many people hold documents in Kenya?", "metrics"),
        ("How many attacks were there in Iraq?", "metrics"),
        ("How many countries changed policies last week?", "metrics"),
        ("How many times did France strike?", "metrics"),
        ("How many ministers signed documents in Peru?", "metrics"),
        ("How many stories are about Kenya?", "metrics"),
        ("How many events in Japan in December?", "metrics"),
        ("How many arrests over leaked files in France?", "metrics"),
        ("count our documents on Santos", "lookup"),
        ("how many soldiers crossed limits in Sudan?", "metrics"),
        ("How many stories are there from Kenya?", "metrics"),
        ("How many protests were there in India?", "metrics"),
        ("Which had more news in the last seven days, Pakistan or Iran?", "metrics"),
        ("What more is there from Kenya?", "lookup"),
        ("Which site is more at risk?", "lookup"),
    ],
)
async def test_files_are_not_counted_as_news(question: str, task: str) -> None:
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u"),
        mcp_client=object(),  # type: ignore[arg-type]
        settings=Settings(),
        llm_client=_CallsItACount(),  # type: ignore[arg-type]
        clock=FixedClock(SUNDAY),
    )
    asked: Any = {"question": question, "budgets": {}, "flags": {}}
    read = await parse_intent_node(asked, {"configurable": {"deps": deps}})
    assert read["intent"]["task"] == task


def test_the_day_before_a_date_is_that_day_also_in_a_follow_up() -> None:
    """The window of the last question counted, whatever date stood in the new one."""
    earlier = [
        {"role": "user", "content": "What was in the news from Israel on December 5?"},
        {"role": "user", "content": "now"},
    ]
    for question, day in (
        ("and the day before yesterday?", "2026-12-11"),
        ("and the day before 18 November?", "2026-11-17"),
        ("and the day before?", "2026-12-04"),
    ):
        read = deterministic_intent(question, recent_turns=earlier, reference_date=SUNDAY)
        assert (read.date_from, read.date_to, read.countries) == (day, day, ["IL"]), question

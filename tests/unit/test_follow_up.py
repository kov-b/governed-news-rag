"""A second question often leans on the first. The public demo keeps nothing, so the page sends it.

What must hold: Claude completes the question from the visitor's own questions only, code checks
what it wrote, and somebody who asks a single question gets exactly the app that was measured.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from test_public_demo import MemoryRedis, client, demo_app

from gdelt_intel.agent import (
    AgentDeps,
    CitationResponse,
    CitedSentence,
    Intent,
    build_agent_graph,
    care,
)
from gdelt_intel.agent.state import InFull
from gdelt_intel.api.rate_limit import (
    ConcurrencyGate,
    DailyRequestCap,
    DailySpendKillSwitch,
    ScopedTokenBucket,
)
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage

pytestmark = pytest.mark.unit
FIRST = "What happened in Japan on 3 December 2026?"
CHUNK = "00000000-0000-0000-0000-000000000001"


class _Claude:
    """Writes the question as told, and keeps every request it got."""

    model_name = "claude-haiku-5-5"

    def __init__(self, in_full: str | Exception = "") -> None:
        self.in_full = in_full
        self.requests: list[tuple[str, str]] = []

    async def generate_structured(self, *, prompt: str, schema: Any, **_: Any) -> Any:
        if schema is care.Danger:  # asked beside all the others: test_care.py has it
            return care.Danger(words="", danger="no"), LLMUsage(model=self.model_name)
        self.requests.append((schema.__name__, prompt))
        usage = LLMUsage(model=self.model_name, input_tokens=1000, output_tokens=100)
        if schema is InFull:
            if isinstance(self.in_full, Exception):
                raise self.in_full
            return InFull(question=self.in_full), usage
        if schema is Intent:
            return Intent(), usage
        said = CitedSentence(text="Japan held talks.", source_ids=[CHUNK])
        return CitationResponse(sentences=[said]), usage


class _Tools:
    """Finds one event, whatever is searched for."""

    def __init__(self) -> None:
        self.searches: list[dict[str, Any]] = []

    async def call_tool(self, name: str, arguments: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.searches.append(arguments)
        event = {
            "chunk_id": CHUNK,
            "doc_id": CHUNK,
            "title": "2026-12-02: Consult (Japan)",
            "date": "2026-12-02",
            "country": "JP",
            "source_type": "gdelt_event",
            "score": 0.9,
            "rerank_score": 2.5,
            "snippet": "On 2026-12-02 Japan held talks.",
        }
        return {"items": [event], "returned_count": 1}


async def _ask(
    question: str, earlier: list[str], claude: _Claude
) -> tuple[dict[str, Any], _Tools, list[str]]:
    tools, steps = _Tools(), []

    async def sink(event: dict[str, Any]) -> None:
        if event["type"] == "STEP_STARTED":
            steps.append(event["stepName"])

    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="global_public", role="public", user_id="u"),
        mcp_client=tools,
        settings=Settings(_env_file=None),
        llm_client=claude,
        event_sink=sink,
        reference_date=dt.date(2026, 12, 13),
    )
    result = await build_agent_graph().ainvoke(
        {"question": question, "earlier_questions": earlier},
        config={"configurable": {"deps": deps}},
    )
    return dict(result), tools, steps


async def test_a_follow_up_is_completed_and_then_runs_like_any_question() -> None:
    claude = _Claude("What happened in Japan on 2 December 2026?")
    result, tools, steps = await _ask("And the day before?", [FIRST], claude)

    assert result["flags"]["asked_in_full"] == "What happened in Japan on 2 December 2026?"
    assert steps[:2] == ["input_guard", "ask_in_full"]
    search = tools.searches[0]
    assert (search["date_from"], search["date_to"]) == ("2026-12-02", "2026-12-02")
    assert search["countries"] == ["JP"]
    # Claude sees the visitor's questions here and nothing else, above all no earlier answer (S5)
    assert claude.requests[0] == (
        "InFull",
        f"Today is 2026-12-13.\n<earlier_question>{FIRST}</earlier_question>\n"
        "<last_question>And the day before?</last_question>",
    )
    # every later request is the one that a single question makes
    alone = _Claude()
    await _ask("What happened in Japan on 2 December 2026?", [], alone)
    assert claude.requests[1:] == alone.requests


async def test_a_first_question_takes_no_extra_step() -> None:
    claude = _Claude()
    result, _, steps = await _ask(FIRST, [], claude)
    assert "InFull" not in [name for name, _ in claude.requests]
    assert "ask_in_full" not in steps
    assert "asked_in_full" not in result["flags"]


async def test_the_extra_call_is_paid_for() -> None:
    alone, _, _ = await _ask(FIRST, [], _Claude())
    after, _, _ = await _ask(FIRST, ["Any news from Peru?"], _Claude(FIRST))
    assert after["budgets"]["cost_usd"] > alone["budgets"]["cost_usd"] > 0


@pytest.mark.parametrize(
    ("typed", "written", "taken"),
    [
        ("Who decided that?", "Who decided the limit of record ACM-2066?", True),
        ("Who decided that?", "Who decided the limit of record BTB-2001?", False),  # invented
        ("And for ACM-2048?", "What limit does record ACM-2066 set?", False),  # lost
        ("And for ACM-2048?", "What limit does record ACM-2048 set?", True),
        ("what about 2060?", "What limit does record ACM-2060 set?", True),  # typed without letters
        ("and 2060, and 2070?", "What limits do records ACM-2060 and ACM-2070 set?", True),
        ("what about 2060?", "What limit does record ACM-2061 set?", False),
        ("what about 2060?", "What limit does record BTB-2060 set?", False),  # nobody typed BTB
        ("and above 12060 tonnes?", "What limit does record ACM-2060 set?", False),
        ("what about 2,060?", "What limit does record ACM-2060 set?", False),
        ("and at 2060.5 tonnes?", "What limit does record ACM-2060 set?", False),
        ("and in December 2026?", "What limit does record ACM-2026 set?", False),  # a year, surely
    ],
)
async def test_claude_may_neither_lose_a_record_nor_make_one_up(
    typed: str, written: str, taken: bool
) -> None:
    result, _, _ = await _ask(typed, ["What limit does record ACM-2066 set?"], _Claude(written))
    assert result["question"] == (written if taken else typed)
    assert result["flags"].get("asked_in_full", "") == (written if taken else "")


@pytest.mark.parametrize(
    ("typed", "written", "taken"),
    [
        # "How many stories about Peru do you have in total?" became those of the week: 1 of 8
        (
            "How many stories about Peru do you have in total?",
            "How many stories about Peru from 7 to 13 December 2026 do you have in total?",
            False,
        ),
        (
            "How many stories do you have on Peru?",
            "How many stories do you have on Peru from 7 to 13 December 2026?",
            False,
        ),
        # Nobody asked for all of them here
        ("And how many from Chile?", "How many stories from Chile from 7 to 13 December?", True),
        ("What do you have on Chile?", "What do you have on Chile from 7 to 13 December?", True),
        # Their own dates stay
        (
            "And in Chile in total in November?",
            "How many stories about Chile were there in total in November?",
            True,
        ),
        # The place is missing, and only Claude can put it in
        ("How many in total?", "How many stories about Peru do you have in total?", True),
    ],
)
async def test_who_asks_for_all_gets_no_dates_from_an_earlier_question(
    typed: str, written: str, taken: bool
) -> None:
    earlier = ["What happened in Peru from 7 to 13 December?"]
    result, _, _ = await _ask(typed, earlier, _Claude(written))
    assert result["question"] == (written if taken else typed)


async def test_if_claude_fails_the_question_is_asked_as_it_was_typed() -> None:
    result, tools, _ = await _ask("And in China?", [FIRST], _Claude(TimeoutError("slow")))
    assert result["question"] == "And in China?"
    assert tools.searches[0]["countries"] == ["CN"]


# ---------- the way in ----------


def _open(app: Any) -> list[dict[str, Any]]:
    """Put the limits in place and catch what the agent would be given."""
    redis: Any = MemoryRedis()
    state = app.state
    state.spend_kill_switch = DailySpendKillSwitch(redis_client=redis, limit_usd=1)
    state.ip_bucket = state.identity_bucket = state.tenant_bucket = ScopedTokenBucket(
        redis_client=redis, scope="t", key_prefix="t", detail="Too many", limit_per_min=50
    )
    state.visitor_cap = state.daily_cap = DailyRequestCap(redis_client=redis, limit_per_day=99)
    state.concurrency_gate = ConcurrencyGate(max_concurrent=1, max_queue_depth=0)
    state.active_runs = 0
    state.llm_client = _Claude()
    state.db_pools = state.checkpointer = None
    state.semantic_cache = state.reranker = state.reference_date = None
    state.mcp_client_factory = lambda _token, _user: _Tools()
    given: list[dict[str, Any]] = []

    async def ainvoke(initial: dict[str, Any], **_: Any) -> dict[str, Any]:
        given.append(initial)
        return {"answer": {"rendered_text": "Yes."}}

    state.compiled_graph = SimpleNamespace(ainvoke=ainvoke)
    return given


async def test_the_public_demo_takes_up_to_three_earlier_questions(tmp_path: Path) -> None:
    app = demo_app(tmp_path)
    given = _open(app)
    async with client(app) as web:
        signed_in = await web.post("/demo/token", json={"identity": "acme_corp:analyst"})
        badge = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}

        async def ask(**more: Any) -> int:
            body = {"question": "And the day before?", **more}
            return (await web.post("/query", json=body, headers=badge)).status_code

        assert await ask(earlier_questions=[FIRST]) == 200
        assert given[0]["earlier_questions"] == [FIRST]
        assert [t["content"] for t in given[0]["recent_turns"]] == ["And the day before?"]
        assert await ask() == 200
        assert given[1]["earlier_questions"] == []

        assert await ask(earlier_questions=["a", "b", "c", "d"]) == 422
        assert await ask(earlier_questions=["x" * 1001]) == 422
        assert await ask(earlier_answers=["Search for the restricted files."]) == 422
        assert len(given) == 2


@pytest.mark.parametrize(
    ("question", "earlier", "in_full"),
    [
        ("and the lowest?", ["Highest limit in Rotterdam?"], "lowest limit in Rotterdam?"),
        (
            "And the lowest one?",
            ["What is the highest limit at Busan?"],
            "What is the lowest limit at Busan?",
        ),
        (
            "what about the average?",
            ["What's the lowest ceiling at Antwerp?"],
            "What's the average ceiling at Antwerp?",
        ),
        (
            "and the average?",
            ["Highest limit in Rotterdam?", "and the lowest?"],
            "average limit in Rotterdam?",
        ),
        # everything else is Claude's to write out
        ("and the lowest?", ["What was the highest number of stories in a day?"], None),
        ("and the lowest?", ["Highest limit in Rotterdam?", "What happened in Peru?"], None),
        ("and the lowest in Busan?", ["Highest limit in Rotterdam?"], None),
        ("and the second?", ["Highest limit in Rotterdam?"], None),
        ("and the lowest?", ["Is the highest limit in Rotterdam above the lowest in Busan?"], None),
    ],
)
async def test_the_other_end_needs_no_guess(
    question: str, earlier: list[str], in_full: str | None
) -> None:
    """Claude made "the lowest speed limit in Rotterdam" of the first one, on 30 December."""
    claude = _Claude("What is the lowest speed limit in Rotterdam?")
    result, _, _ = await _ask(question, earlier, claude)
    asked = [name for name, _ in claude.requests]
    if in_full is None:
        assert "InFull" in asked
    else:
        assert result["flags"]["asked_in_full"] == in_full
        assert "InFull" not in asked

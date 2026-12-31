"""The lane in which Claude searches itself (`agent/steps/freely.py`). No model is called: a
stand-in plays Claude's side of the conversation, line by line."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from gdelt_intel.agent import AgentDeps, build_agent_graph, care
from gdelt_intel.agent.state import CitedSentence
from gdelt_intel.agent.steps.freely import FreeReply, asks_freely, skill_text
from gdelt_intel.api.models import QueryRequest
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage, ToolCall, Turn
from gdelt_intel.llm.resilience import ProviderUnavailableError
from gdelt_intel.mcp_client.client import MCPError, MCPValidationError
from gdelt_intel.own_document import OwnDocument

pytestmark = pytest.mark.unit
TODAY = dt.date(2026, 12, 13)
WINDOW = (dt.date(2026, 11, 14), TODAY)
ONE, TWO = (f"00000000-0000-0000-0000-00000000000{n}" for n in (1, 2))
SEARCH = "hybrid_search"
TOOLS = [
    {"name": n, "description": n, "inputSchema": {"type": "object"}}
    for n in (SEARCH, "query_event_metrics", "delete_everything")
]


def search(query: str, name: str = SEARCH) -> ToolCall:
    return ToolCall(id=f"call_{query}", name=name, arguments={"query": query})


def reply(*sentences: tuple[str, str], **more: str) -> FreeReply:
    return FreeReply(
        sentences=[CitedSentence(text=t, source_ids=[sid]) for t, sid in sentences], **more
    )


class Claude:
    """Says one line of the script after the other, and notes what it was given."""

    model_name = "claude-haiku-5-5"
    can_use_tools = True

    def __init__(self, *script: list[ToolCall] | FreeReply | Exception, danger: str = "no") -> None:
        self.script, self.danger = list(script), danger
        self.given: list[dict[str, Any]] = []
        self.forms: list[str] = []

    async def converse(self, *, messages: list[dict[str, Any]], **rest: Any) -> Any:
        self.given.append({"messages": list(messages), **rest})
        line = self.script.pop(0)
        if isinstance(line, Exception):
            raise line
        usage = LLMUsage(model=self.model_name, input_tokens=1000, output_tokens=100)
        if isinstance(line, FreeReply):
            return Turn(content=[{"type": "text", "text": "..."}], calls=[], said=line), usage
        return Turn(content=[{"type": "tool_use"}], calls=line, said=None), usage

    async def generate_structured(self, *, schema: type[BaseModel], **_: Any) -> Any:
        self.forms.append(schema.__name__)
        assert schema is care.Danger, "the fixed steps were asked"
        return care.Danger(words="", danger=self.danger), LLMUsage(model=self.model_name)  # type: ignore[arg-type]

    def read(self, n: int = -1) -> str:
        """What stood in the last message of a request."""
        return str(self.given[n]["messages"][-1]["content"])


class Tools:
    def __init__(self, answers: dict[str, Any] | None = None) -> None:
        self.answers, self.calls = answers or {}, []  # type: ignore[var-annotated]

    async def list_tools(self, **_: Any) -> dict[str, Any]:
        return {"tools": TOOLS}

    async def call_tool(self, name: str, arguments: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.calls.append((name, arguments))
        found = self.answers.get(str(arguments.get("query")), [])
        if isinstance(found, Exception):
            raise found
        return {"items": found, "returned_count": len(found)}


def passage(cid: str, text: str, **changes: Any) -> dict[str, Any]:
    return {
        "source_id": cid,
        "doc_id": cid,
        "tenant_id": "acme_corp",
        "access_role": "public",
        "title": "Port rules (ACM-2048)",
        "event_date": "2026-11-20",
        "country": "BE",
        "source_type": "tenant_doc",
        "score": 0.9,
        "snippet": text,
        **changes,
    }


def deps_for(claude: Any, tools: Tools | None = None, **settings: Any) -> AgentDeps:
    return AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u"),
        mcp_client=tools or Tools(),
        settings=Settings(_env_file=None, **{"free_lane_enabled": True, **settings}),
        llm_client=claude,
        reference_date=TODAY,
        news_from_to=WINDOW,
    )


async def ask(
    question: str,
    claude: Claude,
    tools: Tools | None = None,
    *,
    say: dict[str, Any] | None = None,
    **s: Any,
) -> dict[str, Any]:
    deps = deps_for(claude, tools, **s)
    begin = {"question": question, **(say or {})}
    return dict(await build_agent_graph().ainvoke(begin, config={"configurable": {"deps": deps}}))


def said(result: dict[str, Any]) -> str:
    return str(result["answer"]["rendered_text"])


async def test_it_reads_and_searches_again_before_it_answers() -> None:
    tools = Tools(
        {"wait": [passage(ONE, "See the annex.")], "annex": [passage(TWO, "We wait 187 hours.")]}
    )
    claude = Claude([search("wait")], [search("annex")], reply(("You wait 187 hours.", TWO)))
    result = await ask("how long do we wait at the port?", claude, tools)
    assert said(result) == "You wait 187 hours. [1]"
    assert result["answer"]["citations"][0]["chunk_id"] == TWO
    assert [c[1]["query"] for c in tools.calls] == ["wait", "annex"]
    assert result["flags"]["planned_tools"] == [SEARCH, SEARCH]
    assert "We wait 187 hours." in claude.read()  # the whole passage, with its source
    assert TWO in claude.read()
    assert claude.forms == ["Danger"]  # one request less than the fixed steps need, and the look


async def test_a_sentence_without_a_source_goes_back_once_and_says_why() -> None:
    tools = Tools({"wait": [passage(ONE, "We wait 187 hours.")]})
    claude = Claude(
        [search("wait")], reply(("You wait 200 hours.", ONE)), reply(("You wait 187 hours.", ONE))
    )
    result = await ask("how long do we wait at the port?", claude, tools)
    assert said(result) == "You wait 187 hours. [1]"
    assert "You wait 200 hours." in claude.read()
    assert "none of the sources named: 200" in claude.read()
    assert result["flags"]["sent_back"] == 1


async def test_what_is_still_wrong_the_second_time_is_never_shown() -> None:
    tools = Tools({"wait": [passage(ONE, "We wait 187 hours.")]})
    wrong = reply(("You wait 200 hours.", ONE), ("There is a rule for the wait.", ONE))
    result = await ask("how long do we wait?", Claude([search("wait")], wrong, wrong), tools)
    assert said(result) == "There is a rule for the wait. [1]"
    result = await ask(
        "how long do we wait?",
        Claude([search("wait")], *[reply(("You wait 200 hours.", ONE))] * 2),
        tools,
    )
    assert result["abstained"] and "200" not in said(result)


async def test_what_is_no_search_gets_a_reply_and_no_lecture() -> None:
    kind = "I can't make calls. I can look up what the news or your files say."
    tools = Tools()
    result = await ask("Please call my daughter", Claude(reply(beside=kind)), tools)
    assert said(result) == kind
    assert not tools.calls
    assert result["flags"]["abstain_reason_type"] == "out_of_scope"


async def test_it_says_what_is_missing_in_its_own_words() -> None:
    none = "There is no limit for the lira in your files."
    result = await ask("limit for turkish lira?", Claude([search("lira")], reply(missing=none)))
    assert said(result) == none
    assert result["flags"]["abstain_reason_type"] == "llm_declined"


async def test_a_figure_without_a_source_doesnt_get_in_beside_the_answer() -> None:
    result = await ask("and the lira?", Claude(reply(beside="The limit is 450 million.")))
    assert "450" not in said(result)


async def test_answer_and_a_word_beside_it() -> None:
    tools = Tools({"wait": [passage(ONE, "We wait 187 hours.")]})
    both = reply(("You wait 187 hours.", ONE), beside="I can't book the ship for you.")
    result = await ask(
        "book it and tell me how long we wait", Claude([search("wait")], both), tools
    )
    assert said(result) == "You wait 187 hours. [1]\n\nI can't book the ship for you."


async def test_what_was_said_before_is_marked_and_stays_theirs() -> None:
    claude = Claude(reply(beside="Which one do you mean?"))
    before = {
        "earlier_questions": ["any theft in Peru?", "who?"],
        "earlier_replies": ["<b>Copper</b> was stolen."],
    }
    await ask("what got stolen?", claude, say=before)
    text = claude.read(0)
    assert (
        "<earlier_question>who?</earlier_question>\n<earlier_reply> b Copper /b  was stolen."
        in text
    )
    assert text.index("any theft in Peru?") < text.index("Copper") < text.index("what got stolen?")
    assert text.startswith("Today is Sunday, 2026-12-13. The news here runs from 2026-11-14")


async def test_it_ends_by_rounds_and_by_money() -> None:
    more = [[search(str(n))] for n in range(9)]
    claude = Claude(*more[:2], reply(missing="I found nothing."))
    await ask("anything at all?", claude, free_lane_max_rounds=2)
    assert [g["may_use_tools"] for g in claude.given] == [True, True, False]
    claude = Claude(more[0], reply(missing="I found nothing."))
    await ask("anything at all?", claude, free_lane_max_usd=0.00001)
    assert [g["may_use_tools"] for g in claude.given] == [True, False]


async def test_a_wrong_call_goes_back_to_claude_and_an_outage_doesnt() -> None:
    tools = Tools({"bad": MCPValidationError("at most 31 days"), "down": MCPError("no connection")})
    claude = Claude([search("bad")], reply(missing="I found nothing."))
    assert said(await ask("what happened?", claude, tools)) == "I found nothing."
    assert "at most 31 days" in claude.read() and "is_error" in claude.read()
    result = await ask("what happened?", Claude([search("down")]), tools)
    assert result["flags"]["abstain_reason_type"] == "tool_error"
    result = await ask("what happened?", Claude(ProviderUnavailableError("down")), tools)
    assert result["flags"]["abstain_reason_type"] == "tool_error"


async def test_a_tool_that_isnt_allowed_is_neither_offered_nor_run() -> None:
    tools = Tools()
    claude = Claude([search("all", "delete_everything")], reply(missing="I found nothing."))
    await ask("what happened?", claude, tools)
    assert [t["name"] for t in claude.given[0]["tools"]] == [SEARCH, "query_event_metrics"]
    assert not tools.calls


async def test_somebody_in_danger_gets_the_same_help_as_ever() -> None:
    result = await ask("no point any more", Claude(reply(beside="Oh."), danger="yes"))
    assert said(result) == care.SOMEONE_TO_CALL
    result = await ask("nothing will by monday", Claude(reply(beside="Sorry."), danger="perhaps"))
    assert said(result) == f"{care.BESIDE_THE_ANSWER}\n\nSorry."


@pytest.mark.parametrize(
    ("question", "freely"),
    [
        ("What limit does ACM-2048 set?", False),  # a record finds itself
        ("How many protests were there in France last week?", False),  # code counts
        ("List all protests in France last week", False),  # a complete list
        ("What was the biggest story last week?", False),  # code compares
        ("anything about the port strike?", True),
        ("who pays you?", True),
        ("¿Qué pasó en Caracas?", True),
    ],
)
def test_which_question_goes_where(question: str, freely: bool) -> None:
    assert asks_freely(question, [], deps_for(Claude())) is freely


def test_the_strict_mode_is_what_you_get_without_asking_for_it() -> None:
    assert Settings(_env_file=None).free_lane_enabled is False
    question = "anything about the port strike?"
    assert not asks_freely(question, [], deps_for(Claude(), free_lane_enabled=False))
    without = Claude()
    without.can_use_tools = False
    assert not asks_freely(question, [], deps_for(without))
    mine = deps_for(Claude())
    mine.own_document = OwnDocument.model_construct(title="Mine")
    assert not asks_freely(question, [], mine)


def test_the_page_may_send_three_replies_along() -> None:
    assert QueryRequest(question="why?", earlier_replies=["a"] * 3).earlier_replies == ["a"] * 3
    with pytest.raises(ValueError):
        QueryRequest(question="why?", earlier_replies=["a"] * 4)


def test_the_app_uses_the_skill_that_customers_get() -> None:
    text = skill_text(Path("skills"))
    assert text.startswith("# Researching events") and "query_event_metrics" in text
    assert skill_text(Path("nowhere")) == ""

"""The lane in which Claude searches itself (`agent/steps/freely.py`). No model is called: a
stand-in plays Claude's side of the conversation, line by line."""

from __future__ import annotations

import contextlib
import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from gdelt_intel.agent import AgentDeps, build_agent_graph, care
from gdelt_intel.agent.steps import freely
from gdelt_intel.agent.steps.freely import (
    FreeReply,
    Proof,
    Sentence,
    asks_freely,
    quote_is_there,
    skill_text,
)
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
    for n in (SEARCH, "query_event_metrics", "list_limits", "delete_everything")
]


def search(query: str, name: str = SEARCH) -> ToolCall:
    return ToolCall(id=f"call_{query}", name=name, arguments={"query": query})


def reply(*sentences: tuple[str, str, str] | str) -> FreeReply:
    """Each sentence with its source and the words there that prove it, or a sentence alone."""
    return FreeReply(
        sentences=[
            Sentence(text=s)
            if isinstance(s, str)
            else Sentence(text=s[0], proofs=[Proof(source_id=s[1], quote=s[2])])
            for s in sentences
        ]
    )


RIGHT = ("You wait 187 hours.", ONE, "We wait 187 hours")
WRONG = ("You wait 200 hours.", ONE, "We wait 187 hours")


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
    claude = Claude(
        [search("wait")],
        [search("annex")],
        reply(("You wait 187 hours.", TWO, "we wait 187 hours.")),
    )
    result = await ask("how long do we wait at the port?", claude, tools)
    assert said(result) == "You wait 187 hours. [1]"
    assert result["answer"]["citations"][0]["chunk_id"] == TWO
    assert [c[1]["query"] for c in tools.calls] == ["wait", "annex"]
    assert result["flags"]["planned_tools"] == [SEARCH, SEARCH]
    assert "We wait 187 hours." in claude.read()  # the whole passage, with its source
    assert TWO in claude.read()
    assert claude.forms == ["Danger"]  # one request less than the fixed steps need, and the look


async def test_a_sentence_that_its_source_doesnt_prove_goes_back_once_with_the_reason() -> None:
    tools = Tools({"wait": [passage(ONE, "We wait 187 hours.")]})
    invented = ("The port is closed.", ONE, "the port is closed")
    bare = "The port was closed on Monday."
    claude = Claude([search("wait")], reply(WRONG, invented, bare), reply(RIGHT))
    result = await ask("how long do we wait at the port?", claude, tools)
    assert said(result) == "You wait 187 hours. [1]"
    back = claude.read()
    assert "You wait 200 hours. (these stand in none of its sources: 200)" in back
    assert "The port is closed. (the quoted words don't stand in the source named)" in back
    assert "on Monday. (it states a fact and names no source)" in back
    assert result["flags"]["sent_back"] == 3


async def test_what_is_still_wrong_the_second_time_is_never_shown() -> None:
    tools = Tools({"wait": [passage(ONE, "We wait 187 hours.")]})
    both = reply(WRONG, ("There is a rule for the wait.", ONE, "We wait 187 hours"))
    result = await ask("how long do we wait?", Claude([search("wait")], both, both), tools)
    assert said(result) == "There is a rule for the wait. [1]"
    assert result["flags"]["dropped_sentences"] == 1
    result = await ask(
        "how long do we wait?", Claude([search("wait")], reply(WRONG), reply(WRONG)), tools
    )
    assert result["abstained"] and "200" not in said(result)


async def test_an_english_answer_to_a_spanish_question_goes_back_once() -> None:
    asked = "cuantas personas fueron mas o menos, y hubo detenidos"
    english = reply("I didn't find any protest in Argentina, so I can't tell you how many came.")
    spanish = "No encontré ninguna protesta en Argentina, así que no puedo decirte cuántas fueron."
    claude = Claude([search("protesta")], english, reply(spanish))
    result = await ask(asked, claude)
    assert said(result) == spanish
    assert asked in claude.read() and "in the language of that message" in claude.read()
    stubborn = Claude([search("protesta")], english, english)  # better in English than not at all
    assert said(await ask(asked, stubborn)).startswith("I didn't find")
    assert len(stubborn.given) == 3
    fine = Claude([search("strike")], reply("I found no strike at Lyon airport."))
    await ask("is there strikes in France now?", fine)
    assert len(fine.given) == 2


async def test_no_stands_first_and_what_was_found_comes_after_it() -> None:
    tools = Tools({"strike": [passage(ONE, "Headteachers walked out in Rennes.")]})
    order = reply(
        "I found no strike at Lyon airport.",
        ("Headteachers walked out in Rennes.", ONE, "Headteachers walked out in Rennes"),
        "I can't check your flight for you.",
    )
    result = await ask("is there strikes in France?", Claude([search("strike")], order), tools)
    assert said(result) == (
        "I found no strike at Lyon airport. Headteachers walked out in Rennes. [1] "
        "I can't check your flight for you."
    )
    assert not result["abstained"] and len(result["answer"]["citations"]) == 1


async def test_what_is_no_search_gets_a_reply_and_no_lecture() -> None:
    kind = "I can't make calls. I can look up what the news or your files say."
    tools = Tools()
    result = await ask("Please call my daughter", Claude(reply(kind)), tools)
    assert said(result) == kind
    assert not tools.calls
    assert result["flags"]["abstain_reason_type"] == "out_of_scope"


async def test_it_says_what_is_missing_in_its_own_words() -> None:
    none = "I didn't find a limit for the lira in your files."
    result = await ask("limit for turkish lira?", Claude([search("lira")], reply(none)))
    assert said(result) == none
    assert result["flags"]["abstain_reason_type"] == "llm_declined"


async def test_a_figure_that_nothing_has_needs_a_source_whatever_the_sentence_is_about() -> None:
    wrong = reply("I can tell you that the limit is 450 million.")
    result = await ask("and the lira?", Claude(wrong, wrong))
    assert "450" not in said(result) and result["abstained"]


@pytest.mark.parametrize(
    ("quote", "there"),
    [
        ("we wait 187 hours", True),
        ("We wait \u201c187 hours\u201d", True),
        ("We wait ... at the port", True),
        ("We wait 178 hours", False),
        ("port at the wait", False),
        ("187", False),  # too little to prove anything
        ("", False),
    ],
)
def test_a_quote_is_looked_for_word_by_word(quote: str, there: bool) -> None:
    assert quote_is_there(quote, "**We wait** 187 hours, and not less,\nat the port.") is there


class Pages:
    """In place of the database: every page of the files that are asked for, in the order asked."""

    def __init__(self, *rows: tuple[Any, ...]) -> None:
        self.rows, self.asked = rows, []  # type: ignore[var-annotated]
        self.reader = self

    @contextlib.asynccontextmanager
    async def _open(self, *_: Any, **__: Any) -> Any:
        yield self

    connection = cursor = transaction = _open

    async def execute(self, sql: str, given: Any = ()) -> Any:
        if "array_position" in sql:
            self.asked.append(given)
        return self

    async def fetchall(self) -> list[tuple[Any, ...]]:
        files = [str(f) for f in self.asked[-1][0]]
        return [row for row in self.rows if row[1] in files]


async def test_a_page_is_shown_to_its_end_and_an_excerpt_comes_again_in_full(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In the test about similar files Claude had the right one five times and said that the row was
    cut off. Pages ended at 2,400 characters, and what had been an excerpt stayed one."""
    files = [f"00000000-0000-0000-0000-0000000000a{n}" for n in range(3)]
    ids = [f"00000000-0000-0000-0000-0000000000b{n}" for n in range(3)]
    texts = [f"File {n}. " + "word " * 570 + f"| the last row says {n}87 |" for n in range(3)]
    hits = [passage(i, t, doc_id=f) for i, t, f in zip(ids, texts, files, strict=True)]
    rows = [
        (i, f, "acme_corp", "public", "Port rules", t, None, "BE", "", 0)
        for i, t, f in zip(ids, texts, files, strict=True)
    ]
    claude = Claude([search("rules")], [search("rules again")], reply("I found nothing."))
    deps = deps_for(claude, Tools({"rules": hits, "rules again": hits[::-1]}))
    deps.pools = Pages(*rows)  # type: ignore[assignment]
    deps.text_cache.update(zip(ids, texts, strict=True))
    monkeypatch.setattr(freely, "tenant_tx", lambda conn, _: conn._open())
    begin = {"question": "what do the rules say?"}
    await build_agent_graph().ainvoke(begin, config={"configurable": {"deps": deps}})
    first, second = claude.read(1), claude.read(2)
    assert max(map(len, texts)) > 2400
    assert "says 087" in first and "says 187" in first  # the two that fit best, to the end
    assert "File 2." in first and "says 287" not in first  # the third is an excerpt
    assert "says 287" in second  # and in full when it is found again
    assert "says 087" not in second  # nothing twice


async def test_a_table_may_be_quoted_with_a_colon() -> None:
    row = "| **Data Window** | T-24 hours | < T-8 hours triggers manual queue |"
    assert quote_is_there("Data Window: T-24 hours", row)
    assert not quote_is_there("Data Window: T-8 hours", row)


async def test_the_neighbouring_passage_of_the_same_file_proves_a_sentence_too() -> None:
    """Claude copied the right words and named the passage beside it. The sentence was lost."""
    beside = passage(ONE, "What to do in a strike.", doc_id="file")
    right = passage(TWO, "We wait 187 hours.", doc_id="file")
    claude = Claude([search("wait")], reply(RIGHT))
    result = await ask("how long do we wait?", claude, Tools({"wait": [beside, right]}))
    assert "You wait 187 hours." in said(result)
    assert [c["chunk_id"] for c in result["answer"]["citations"]] == [TWO]
    # another file is no proof of it, whatever stands there
    other = passage(TWO, "We wait 187 hours.", doc_id="another file")
    claude = Claude([search("wait")], reply(RIGHT), reply(RIGHT))
    result = await ask("how long do we wait?", claude, Tools({"wait": [beside, other]}))
    assert result["abstained"]


async def test_somebody_elses_file_proves_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the database ever let one through, the check in front of the reader still wouldn't."""
    theirs = passage(ONE, "We wait 187 hours.", tenant_id="beta_bank")
    claude = Claude([search("wait")], reply(RIGHT), reply(RIGHT))
    result = await ask("how long do we wait?", claude, Tools({"wait": [theirs]}))
    assert result["abstained"] and "187" not in said(result)


async def test_what_was_said_before_is_marked_and_stays_theirs() -> None:
    claude = Claude(reply("Which one do you mean?"))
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
    claude = Claude(*more[:2], reply("I found nothing."))
    await ask("anything at all?", claude, free_lane_max_rounds=2)
    assert [g["may_use_tools"] for g in claude.given] == [True, True, False]
    claude = Claude(more[0], reply("I found nothing."))
    await ask("anything at all?", claude, free_lane_max_usd=0.00001)
    assert [g["may_use_tools"] for g in claude.given] == [True, False]


async def test_a_wrong_call_goes_back_to_claude_and_an_outage_doesnt() -> None:
    tools = Tools({"bad": MCPValidationError("at most 31 days"), "down": MCPError("no connection")})
    claude = Claude([search("bad")], reply("I found nothing."))
    assert said(await ask("what happened?", claude, tools)) == "I found nothing."
    assert "at most 31 days" in claude.read() and "is_error" in claude.read()
    result = await ask("what happened?", Claude([search("down")]), tools)
    assert result["flags"]["abstain_reason_type"] == "tool_error"
    result = await ask("what happened?", Claude(ProviderUnavailableError("down")), tools)
    assert result["flags"]["abstain_reason_type"] == "tool_error"


async def test_a_tool_that_isnt_allowed_is_neither_offered_nor_run() -> None:
    tools = Tools()
    claude = Claude([search("all", "delete_everything")], reply("I found nothing."))
    await ask("what happened?", claude, tools)
    offered = [t["name"] for t in claude.given[0]["tools"]]
    assert offered == [SEARCH, "query_event_metrics", "list_limits"]
    assert not tools.calls


async def test_somebody_in_danger_gets_the_same_help_as_ever() -> None:
    result = await ask("no point any more", Claude(reply("I hear you."), danger="yes"))
    assert said(result) == care.SOMEONE_TO_CALL
    result = await ask("nothing will by monday", Claude(reply("I am sorry."), danger="perhaps"))
    assert said(result) == f"{care.BESIDE_THE_ANSWER}\n\nI am sorry."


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


# --- what a search can't know: every limit, and the count of each country ---

THREE = "00000000-0000-0000-0000-000000000003"


def limit_row(cid: str, record: str, place: str, limit: float) -> dict[str, Any]:
    return {
        "source_id": cid,
        "doc_id": cid,
        "tenant_id": "acme_corp",
        "access_role": "public",
        "title": f"Port rules ({record})",
        "event_date": "2026-11-20",
        "country": "NL",
        "record": record,
        "place": place,
        "limit": limit,
        "unit": "tonnes",
    }


ROWS = [
    limit_row(ONE, "ACM-2000", "Rotterdam Europort Hub", 904.0),
    limit_row(TWO, "ACM-2050", "Rotterdam Europort Hub", 960.0),
    limit_row(THREE, "ACM-2066", "Busan Transshipment Pier", 970.0),
]


class Lists(Tools):
    """The tool that returns all limits, or none and the places that have some."""

    def __init__(self, rows: list[dict[str, Any]], answers: dict[str, Any] | None = None) -> None:
        super().__init__(answers)
        self.rows = rows

    async def call_tool(self, name: str, arguments: dict[str, Any], **rest: Any) -> dict[str, Any]:
        if name != "list_limits":
            return await super().call_tool(name, arguments, **rest)
        self.calls.append((name, arguments))
        places = [] if self.rows else ["Busan Transshipment Pier"]
        return {"items": self.rows, "returned_count": len(self.rows), "places": places}


def all_limits(**arguments: Any) -> ToolCall:
    return ToolCall(id="call_limits", name="list_limits", arguments=arguments)


async def test_every_place_over_a_limit_is_named_and_each_row_proves_its_figure() -> None:
    """Found on the live page on 31 December: "The only place I found is Rotterdam, with 904", and
    there were six. A search brings the files that fit best, and never all of them."""
    whole = FreeReply(
        sentences=[
            Sentence(
                text="Three limits are higher: Busan with 970 tonnes (ACM-2066), and Rotterdam "
                "with 960 (ACM-2050) and 904 (ACM-2000).",
                proofs=[Proof(source_id=cid) for cid in (THREE, TWO, ONE)],
            )
        ]
    )
    tools = Lists(ROWS)
    claude = Claude([all_limits(above=800)], whole)
    result = await ask("which places may hold more than 800 tonnes?", claude, tools)
    assert said(result).endswith("(ACM-2000). [1][2][3]")
    assert tools.calls == [("list_limits", {"above": 800})]
    assert result["flags"]["dropped_sentences"] == 0
    assert '"every_record": true' in claude.read(1)
    assert "Port rules" not in claude.read(1)  # the rows, and not the pages they stand on


@pytest.mark.parametrize(
    "sentence",
    [
        ("Rotterdam may hold 970 tonnes under ACM-2050.", TWO, ""),  # Busan's
        ("Rotterdam may hold 999 tonnes under ACM-2050.", TWO, ""),  # nobody's
        ("Rotterdam has a strike.", TWO, ""),  # the row says nothing of the kind
    ],
)
async def test_a_row_proves_its_own_figure_and_nothing_else(sentence: tuple[str, str, str]) -> None:
    claude = Claude([all_limits()], reply(sentence), reply(sentence))
    result = await ask("what may Rotterdam hold?", claude, Lists(ROWS))
    assert result["abstained"] and sentence[0] not in said(result)


async def test_a_limit_given_to_another_place_goes_back_and_comes_right() -> None:
    wrong, right = (f"{place} may hold 970 tonnes (ACM-2066)." for place in ("Rotterdam", "Busan"))
    claude = Claude([all_limits()], reply((wrong, THREE, "")), reply((right, THREE, "")))
    result = await ask("which place may hold most?", claude, Lists(ROWS))
    assert said(result) == f"{right} [1]"
    assert "its own place and record number" in claude.read(2)


async def test_a_whole_figure_is_told_as_the_file_has_it() -> None:
    """The tool said 500.0 and the file says 500. Claude copied the first, and a right list of the
    six limits for Zurich was refused."""
    claude = Claude([all_limits()], reply(("Rotterdam may hold 960 (ACM-2050).", TWO, "")))
    await ask("what may Rotterdam hold?", claude, Lists([*ROWS, limit_row(ONE, "A", "B", 118.8)]))
    assert '"limit": 960,' in claude.read(1) and '"limit": 118.8,' in claude.read(1)


async def test_a_place_without_a_limit_is_told_which_places_have_one() -> None:
    claude = Claude([all_limits(place="Atlantis")], reply("I found no limit for Atlantis."))
    result = await ask("what may Atlantis hold?", claude, Lists([]))
    assert "I found no limit for Atlantis." in said(result)
    assert "Busan Transshipment Pier" in claude.read(1)


async def test_claude_hears_that_a_file_may_set_other_limits_than_the_list_has() -> None:
    """The first draft called the list complete. "The yard may hold 310 pallets" stands in a file
    and in no list, and five of 42 answers that had been right became "I found none"."""
    page = passage(ONE, "The Antwerp yard may hold 310 pallets at a time.", title="Yard note")
    right = "The Antwerp yard may hold 310 pallets."
    claude = Claude(
        [all_limits(place="Antwerp")],
        [search("Antwerp yard pallets")],
        reply((right, ONE, "yard may hold 310 pallets at a time")),
    )
    tools = Lists([], {"Antwerp yard pallets": [page]})
    assert said(await ask("how many pallets fit in Antwerp?", claude, tools)) == f"{right} [1]"
    assert "limits that a file sets in its text or tables: search for them" in claude.read(1)
    assert "search before you say that you found none" in freely.SYSTEM_FREELY


async def test_a_limit_keeps_its_proof_when_a_search_finds_its_page_as_well() -> None:
    page = passage(TWO, "ACM-2050 sets a ceiling of 960.0 tonnes effective now.", title="ACM-2050")
    claude = Claude(
        [all_limits()],
        [search("rotterdam")],
        reply(("Rotterdam may hold 960 tonnes (ACM-2050).", TWO, "")),
    )
    result = await ask("what may it hold?", claude, Lists(ROWS, {"rotterdam": [page]}))
    assert said(result) == "Rotterdam may hold 960 tonnes (ACM-2050). [1]"


class Counts(Tools):
    async def call_tool(self, name: str, arguments: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.calls.append((name, arguments))
        rows = [("United States (US)", 1012), ("Israel (IL)", 149)]
        return {
            "group_by": "country",
            "buckets": [
                {"bucket": b, "event_count": n, "total_articles": n, "total_mentions": n}
                for b, n in rows
            ],
            "total_events": 1500,
            "total_mentions": 1500,
            "events": [],
            "most_reported": [],
        }


@pytest.mark.parametrize(("figure", "stays"), [("149", True), ("194", False)])
async def test_the_count_of_one_country_can_be_proven_and_a_wrong_one_cant(
    figure: str, stays: bool
) -> None:
    """ "Which country had the most news after the US?" was refused on 31 December: Claude had read
    the count of each country, and the text that the check looks into had only the total."""
    text = f"After the United States with 1,012 events, Israel had the most, {figure} events."
    count = ToolCall(id="c", name="query_event_metrics", arguments={"group_by": "country"})
    answer = reply((text, "metrics:1", ""))
    result = await ask(
        "which country had most news after the US?", Claude([count], answer, answer), Counts()
    )
    assert (said(result) == f"{text} [1]") is stays

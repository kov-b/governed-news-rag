"""Record numbers are looked up as written, counts use the event type, money is counted."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from gdelt_intel.agent.state import AgentDeps, CitationResponse
from gdelt_intel.agent.steps.answer import generate_cited_answer_node
from gdelt_intel.agent.steps.cache import build_deterministic_cache_intent
from gdelt_intel.agent.steps.common import update_budget_tokens
from gdelt_intel.agent.steps.plan import plan_tools_node
from gdelt_intel.agent.steps.rank import rerank_and_compact_node
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.cache.semantic_cache import build_partition_key
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.exact import extract_identifiers
from gdelt_intel.retrieval.excerpt import best_excerpt
from gdelt_intel.retrieval.query_parser import parse_query_filters
from gdelt_intel.retrieval.reranker import CrossEncoderReranker

pytestmark = pytest.mark.unit
TODAY = dt.date(2026, 12, 13)


def test_identifiers_are_found_and_ordinary_words_are_not() -> None:
    cluster = "cls_7fb128f2c18ea86f"
    question = f"Combining ACM-2014 (Yard) and event cluster [{cluster}], and ACM-2014 again?"
    assert extract_identifiers(question) == ["ACM-2014", cluster]
    assert extract_identifiers("COVID-19 talks at the G-20 on 2026-12-01, F-35 sales") == []


async def test_an_exact_match_stays_ahead_of_a_better_topic_match() -> None:
    class Model:
        def rerank(self, query: str, documents: Any, batch_size: int = 64, **_: Any) -> list[float]:
            return [9.0 if "similar" in d else 0.1 for d in documents]

    def chunk(text: str, *, exact: bool) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=uuid.uuid4(),
            doc_id=uuid.uuid4(),
            tenant_id="acme_corp",
            access_role="public",
            source_type="tenant_doc",
            text=text,
            exact_match=exact,
        )

    chunks = [chunk("a similar record", exact=False), chunk("ACM-2048", exact=True)]
    ranked, _ = await CrossEncoderReranker(model=Model()).rerank(query="ACM-2048?", chunks=chunks)
    assert [c.exact_match for c in ranked] == [True, False]


@pytest.mark.parametrize(
    ("question", "code"),
    [
        ("How many events in US under CAMEO root code 11?", "11"),
        ("How many protests were there in France?", "14"),
        ("How many events were there in France?", None),
        ("Were there threats or protests?", None),
    ],
)
def test_the_event_type_is_read_from_the_question(question: str, code: str | None) -> None:
    assert parse_query_filters(question, reference_date=TODAY).root_code == code


async def test_the_event_type_reaches_the_counting_tool() -> None:
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u"),
        mcp_client=object(),
        settings=Settings(),
        reference_date=TODAY,
    )
    intent = {
        "task": "metrics",
        "countries": ["FR"],
        "root_code": "14",
        "date_from": "2026-11-14",
        "date_to": "2026-12-13",
    }
    state: Any = {"question": "How many protests?", "intent": intent}
    out = await plan_tools_node(state, {"configurable": {"deps": deps}})
    arguments = out["plan"][0]["arguments"]
    assert arguments["root_code"] == "14" and arguments["country"] == "FR"
    assert arguments["limit"] >= 30, "every day of the window has to fit"


def test_questions_that_differ_in_a_number_never_share_a_cached_answer() -> None:
    def key(question: str) -> str:
        intent = build_deterministic_cache_intent(question, reference_date=TODAY)
        return build_partition_key(
            tenant_id="acme_corp",
            role="public",
            date_from=intent["date_from"],
            date_to=intent["date_to"],
            countries=intent["countries"],
            entities=intent["entities"],
            source_types=[],
            task=intent["task"],
            tenant_epoch=1,
        )

    ask = "What ceiling does control record {} set for the yard?"
    assert key(ask.format("ACM-2048")) != key(ask.format("ACM-2046"))
    assert key("Which 3 yards closed?") != key("Which 5 yards closed?")
    assert key(ask.format("ACM-2048")) == key(ask.format("ACM-2048"))
    five = "Compare ACM-2001, ACM-2025, ACM-2048, ACM-2066 and ACM-{}"
    assert key(five.format(2086)) != key(five.format(2087)), "the reply names the fifth"


def test_every_model_call_adds_its_real_cost() -> None:
    """The daily spending limit once never tripped, because no call reported a cost to it."""
    haiku = LLMUsage(model="claude-haiku-5-5", input_tokens=1_000_000, output_tokens=1_000_000)
    budget = update_budget_tokens({}, haiku)
    assert budget["cost_usd"] == pytest.approx(0.60)
    assert budget["input_tokens"] == 1_000_000 and budget["tokens_used"] == 2_000_000
    unknown = update_budget_tokens(budget, haiku.model_copy(update={"model": "new-model"}))
    assert unknown["cost_usd"] > 20, "a model without a price counts at the highest one"


def test_an_excerpt_shows_the_sentence_that_was_asked_for() -> None:
    filler = "The yard keeps a daily log of arrivals and departures. " * 40
    proof = "Control record ACM-2048 sets a ceiling of 187 hours."
    page = f"{filler}{proof} {filler}"
    excerpt = best_excerpt(page, "What ceiling does ACM-2048 set?", limit=400)
    assert proof in excerpt
    assert len(excerpt) <= 400 and excerpt.startswith("…") and excerpt.endswith("…")
    assert best_excerpt("Short page.", "Anything?", limit=400) == "Short page."
    assert len(best_excerpt("x" * 5000, "Anything?", limit=400)) <= 400


def test_no_page_of_a_named_record_gets_lost() -> None:
    """The limit stood in the last line of the third page. That page was dropped, and then it came
    so late that it was cut off."""
    from gdelt_intel.agent.steps.rank import _with_every_page_named

    page = [{"chunk_id": str(n), "exact_match": n < 3} for n in range(6)]
    kept = [page[4], page[0], page[1], page[5]]
    assert _with_every_page_named(kept, page) == [page[0], page[1], page[2], page[4], page[5]]
    assert _with_every_page_named(page[3:], page[3:]) == page[3:]


# ---------- several records in one question ----------
# "What reserve limits do records ACM-2048 and ACM-2066 set?" got the first one, and "I found
# nothing" for the second (live demo, 29 December 2026). No question of the exams names two.

NUMBERS = ["ACM-2001", "ACM-2025", "ACM-2048", "ACM-2066"]
#: about as long as a page of a real file: 380 words, 512 tokens
_PAGE = "The yard keeps a daily log of arrivals, departures and open permits. " * 32


class _LikesTheFirstPages:
    """The limit stands at the end of the last page, under text about other things."""

    def rerank(self, query: str, documents: list[str], batch_size: int = 4) -> list[float]:
        return [0.0 if "page 3" in d else 1.0 for d in documents]


class _Reads:
    model_name = "claude-haiku-5-5"

    def __init__(self) -> None:
        self.prompt = ""

    async def generate_structured(self, *, prompt: str, schema: Any, **_: Any) -> Any:
        self.prompt = prompt
        usage = LLMUsage(model=self.model_name, input_tokens=1, output_tokens=1)
        return CitationResponse(abstained=True, abstain_reason="Only here to read."), usage


def _limit(number: str) -> str:
    return f"Record {number} mandates a ceiling of {number[-3:]} tonnes."


async def _what_claude_reads(
    named: list[str], *, searches: int = 1, ranked: bool = True, others: int = 4
) -> str:
    """From what the search brings, three pages for each record in turns, to Claude's prompt."""
    items, texts = [], {}
    for page in range(3):
        for r, number in enumerate(named):
            cid = str(uuid.UUID(int=1000 * (r + 1) + page))
            texts[cid] = f"{number}, page {page + 1}. {_PAGE}{_limit(number) if page == 2 else ''}"
            hop = f"part {r % searches + 1}" if searches > 1 else None
            items.append(
                {"chunk_id": cid, "doc_id": str(uuid.UUID(int=r + 1)), "title": f"Memo ({number})"}
                | {"exact_match": True, "hop_ids": [hop] if hop else [], "score": 0.9 - page / 10}
            )
    for n in range(others):
        cid = str(uuid.UUID(int=90_000 + n))
        texts[cid] = f"Another memo. {_PAGE}"
        items.append({"chunk_id": cid, "doc_id": cid, "title": "Other", "score": 0.1})
    common = {"tenant_id": "acme_corp", "access_role": "public", "source_type": "tenant_doc"}
    claude = _Reads()
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u"),
        mcp_client=None,
        settings=Settings(_env_file=None),
        llm_client=claude,  # type: ignore[arg-type]
        reranker=CrossEncoderReranker(model=_LikesTheFirstPages()) if ranked else None,
        text_cache=texts,
    )
    state: Any = {
        "question": f"What limits do records {', '.join(named)} set?",
        "intent": {"task": "lookup"},
        "retrieved": [common | it for it in items],
    }
    config: Any = {"configurable": {"deps": deps}}
    state |= await rerank_and_compact_node(state, config)
    await generate_cited_answer_node(state, config)
    return claude.prompt


@pytest.mark.parametrize("ranked", [True, False], ids=["ranked", "no ranking model"])
@pytest.mark.parametrize("searches", [1, 2])
@pytest.mark.parametrize("records", [1, 2, 3, 4])
async def test_the_limit_of_every_record_that_is_named_reaches_claude(
    records: int, searches: int, ranked: bool
) -> None:
    named = NUMBERS[:records]
    prompt = await _what_claude_reads(named, searches=min(records, searches), ranked=ranked)
    assert [n for n in named if _limit(n) not in prompt] == []


async def test_one_record_gets_no_more_text_than_before() -> None:
    """More room is only for more records. Everything else stays as it was measured."""
    prompt = await _what_claude_reads(NUMBERS[:1])
    assert prompt.count("</untrusted_document>") == 5
    assert ContextBudgetPacker().count_tokens(prompt) < 2500 + 700  # with the instructions


async def test_more_records_than_can_be_looked_up_are_named() -> None:
    from gdelt_intel.retrieval.exact import left_out

    five = [*NUMBERS, "ACM-2086"]
    assert left_out(f"Compare {' and '.join(five)}") == ["ACM-2086"]
    assert left_out(f"Compare {' and '.join(NUMBERS)}, and {NUMBERS[0]} again") == []

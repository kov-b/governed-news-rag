"""Full text reaches the model, both halves of a question get evidence, declines are typed."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from gdelt_intel.agent.guardrails import facts_in, point_at_the_right_part, verify_citations
from gdelt_intel.agent.state import (
    AgentDeps,
    AgentState,
    CitationResponse,
    CitedSentence,
    Intent,
    TimelineEntry,
)
from gdelt_intel.agent.steps.answer import generate_cited_answer_node
from gdelt_intel.agent.steps.grade import reformulate_node
from gdelt_intel.agent.steps.intent import parse_intent_node
from gdelt_intel.agent.steps.plan import plan_tools_node
from gdelt_intel.agent.steps.prompts import SYSTEM_CONNECTING_ANSWER, SYSTEM_MULTIHOP_ANSWER
from gdelt_intel.agent.steps.rank import rerank_and_compact_node
from gdelt_intel.agent.steps.tools import _ingest_tool_results
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.clock import FixedClock
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.resilience import ProviderUnavailableError


@pytest.mark.unit
async def test_full_text_hydration_reaches_generator(tmp_path: Path) -> None:
    cid = uuid.UUID("00000000-0000-0000-0000-000000000777")
    did = uuid.UUID("10000000-0000-0000-0000-000000000777")
    full_body = ("Detailed customs advisory section paragraph. " * 25).strip()
    assert len(full_body) > 900
    snippet = full_body[:400]

    class _FakeCursor:
        async def __aenter__(self) -> _FakeCursor:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def execute(self, *args: Any, **kwargs: Any) -> None:
            return None

        async def fetchall(self) -> list[tuple[Any, ...]]:
            return [(str(cid), full_body, "acme_corp", "analyst", "doc://full/777")]

    class _FakeConn:
        def transaction(self) -> _FakeConn:
            return self

        async def __aenter__(self) -> _FakeConn:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        def cursor(self) -> _FakeCursor:
            return _FakeCursor()

    class _FakePool:
        def connection(self) -> _FakeConn:
            return _FakeConn()

    class _FakePools:
        reader = _FakePool()
        writer = _FakePool()

    captured_prompts: list[str] = []

    class _CapturingLLM:
        model_name = "fake-z3"

        async def generate_structured(
            self,
            *,
            prompt: str,
            schema: Any,
            system_instruction: str,
            temperature: float = 0.0,
            max_output_tokens: int = 800,
        ) -> tuple[Any, LLMUsage]:
            del schema, system_instruction, temperature, max_output_tokens
            captured_prompts.append(prompt)
            return (
                CitationResponse(
                    sentences=[CitedSentence(text="Port advisory issued.", source_ids=[str(cid)])]
                ),
                LLMUsage(model="fake-z3", input_tokens=50, output_tokens=15),
            )

    auth_ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-z3-1")
    deps = AgentDeps(
        auth_ctx=auth_ctx,
        mcp_client=object(),
        settings=Settings(_env_file=None, fastembed_cache_dir=tmp_path / "no_tok"),
        pools=_FakePools(),  # type: ignore[arg-type]
        llm_client=_CapturingLLM(),
    )

    retrieved_by_id: dict[str, dict[str, Any]] = {}
    metrics_results: list[dict[str, Any]] = []
    handles: list[str] = []
    flags: dict[str, Any] = {}
    _ingest_tool_results(
        [
            (
                "hybrid_search",
                {
                    "items": [
                        {
                            "source_id": str(cid),
                            "doc_id": str(did),
                            "score": 0.9,
                            "tenant_id": "acme_corp",
                            "access_role": "analyst",
                            "source_type": "tenant_doc",
                            "source_uri": "doc://full/777",
                            "title": "Advisory 777",
                            "snippet": snippet,
                        }
                    ]
                },
                [],
                False,
                {"name": "hybrid_search", "arguments": {"query": "customs advisory"}},
            )
        ],
        deps=deps,
        retrieved_by_id=retrieved_by_id,
        metrics_results=metrics_results,
        handles=handles,
        flags=flags,
    )
    assert str(cid) in deps.snippet_cache
    assert str(cid) not in deps.text_cache

    state: AgentState = {
        "question": "What does the customs advisory require?",
        "intent": {"task": "lookup"},
        "retrieved": list(retrieved_by_id.values()),
        "flags": flags,
        "budgets": {},
    }
    rc_out = await rerank_and_compact_node(state, {"configurable": {"deps": deps}})
    assert deps.text_cache[str(cid)] == full_body
    assert rc_out["flags"]["hydrated_full_text_count"] == 1

    gen_state: AgentState = {**state, **rc_out}
    await generate_cited_answer_node(gen_state, {"configurable": {"deps": deps}})
    assert len(captured_prompts) == 1
    assert full_body in captured_prompts[0]
    assert len(captured_prompts[0]) > len(snippet) + 400


@pytest.mark.unit
async def test_multihop_planning_allocation_and_prompt(tmp_path: Path) -> None:
    auth_ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-z3-2")
    captured_sys: list[str] = []
    captured_prompts: list[str] = []

    class _MultiHopLLM:
        model_name = "fake-mh"

        async def generate_structured(
            self,
            *,
            prompt: str,
            schema: Any,
            system_instruction: str,
            temperature: float = 0.0,
            max_output_tokens: int = 800,
        ) -> tuple[Any, LLMUsage]:
            if schema is Intent:
                return (
                    Intent(task="lookup", query_rewrite="trade IN"),
                    LLMUsage(model="fake-mh", input_tokens=20, output_tokens=10),
                )
            captured_sys.append(system_instruction)
            captured_prompts.append(prompt)
            return (
                CitationResponse(
                    sentences=[
                        CitedSentence(
                            text="Combined evidence.",
                            source_ids=[str(uuid.UUID(int=1001)), str(uuid.UUID(int=2001))],
                        )
                    ]
                ),
                LLMUsage(model="fake-mh", input_tokens=40, output_tokens=20),
            )

    deps = AgentDeps(
        auth_ctx=auth_ctx,
        mcp_client=object(),
        settings=Settings(_env_file=None, fastembed_cache_dir=tmp_path / "no_tok"),
        llm_client=_MultiHopLLM(),
        clock=FixedClock(dt.date(2026, 12, 9)),
    )
    q = (
        "How did trade developments in India relate to the political consultations "
        "in India during December 2026?"
    )
    intent_out = await parse_intent_node(
        {"question": q, "budgets": {}, "flags": {}},
        {"configurable": {"deps": deps}},
    )
    assert len(intent_out["intent"]["sub_queries"]) == 2
    plan_out = await plan_tools_node(
        {"question": q, "intent": intent_out["intent"], "flags": {}, "budgets": {}},
        {"configurable": {"deps": deps}},
    )
    assert len(plan_out["plan"]) == 2
    assert [p["hop_id"] for p in plan_out["plan"]] == ["hop_1", "hop_2"]

    retrieved: list[dict[str, Any]] = []
    for i in range(8):
        cid = str(uuid.UUID(int=1000 + i))
        deps.text_cache[cid] = f"Hop 1 trade passage {i}"
        retrieved.append(
            {
                "chunk_id": cid,
                "doc_id": cid,
                "score": 0.9 - i * 0.01,
                "tenant_id": "acme_corp",
                "access_role": "analyst",
                "source_type": "tenant_doc",
                "hop_id": "hop_1",
            }
        )
    for i in range(8):
        cid = str(uuid.UUID(int=2000 + i))
        deps.text_cache[cid] = f"Hop 2 event passage {i}"
        retrieved.append(
            {
                "chunk_id": cid,
                "doc_id": cid,
                "score": 0.7 - i * 0.01,
                "tenant_id": "global_public",
                "access_role": "public",
                "source_type": "gdelt_event",
                "hop_id": "hop_2",
            }
        )

    rc_out = await rerank_and_compact_node(
        {"question": q, "intent": intent_out["intent"], "retrieved": retrieved, "flags": {}},
        {"configurable": {"deps": deps}},
    )
    hop1_kept = [it for it in rc_out["retrieved"] if it.get("hop_id") == "hop_1"]
    hop2_kept = [it for it in rc_out["retrieved"] if it.get("hop_id") == "hop_2"]
    assert len(hop1_kept) >= 2
    assert len(hop2_kept) >= 2

    await generate_cited_answer_node(
        {"question": q, "intent": intent_out["intent"], "retrieved": rc_out["retrieved"]},
        {"configurable": {"deps": deps}},
    )
    assert captured_sys and captured_sys[0] == SYSTEM_MULTIHOP_ANSWER
    assert 'hop="hop_1"' in captured_prompts[0]
    assert 'hop="hop_2"' in captured_prompts[0]

    # the instruction of the final test, to measure against. Nothing else about the request differs
    deps.settings = deps.settings.model_copy(update={"strict_links_enabled": False})
    await generate_cited_answer_node(
        {"question": q, "intent": intent_out["intent"], "retrieved": rc_out["retrieved"]},
        {"configurable": {"deps": deps}},
    )
    assert captured_sys[1] == SYSTEM_CONNECTING_ANSWER
    assert captured_prompts[1] == captured_prompts[0]


@pytest.mark.unit
async def test_typed_abstentions_and_keep_supported_adequacy() -> None:
    from gdelt_intel.agent.guardrails import (
        AbstainReason,
        classify_abstain_reason,
        verify_citations,
    )
    from gdelt_intel.agent.steps.finish import finalize_node

    assert classify_abstain_reason("no_relevant_evidence") == AbstainReason.NO_EVIDENCE
    assert classify_abstain_reason("evidence_below_threshold (0.01 < 0.2)") == (
        AbstainReason.BELOW_THRESHOLD
    )
    assert classify_abstain_reason("insufficient_citations") == AbstainReason.CITATION_DROP
    assert classify_abstain_reason("run_timeout") == AbstainReason.BUDGET
    assert classify_abstain_reason("tool_server_unavailable") == AbstainReason.TOOL_ERROR
    assert classify_abstain_reason("out_of_scope") == AbstainReason.OUT_OF_SCOPE
    assert classify_abstain_reason("model_abstained_uncertain") == AbstainReason.LLM_DECLINED

    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-a3")
    ret = [
        {
            "chunk_id": "c-1",
            "doc_id": "d-1",
            "tenant_id": "acme_corp",
            "access_role": "analyst",
            "rerank_score": -1.5,
            "rerank_prob": 0.1824,
        }
    ]
    # Keep_supported keeps the supported sentence even when >30% are dropped
    partial_resp = CitationResponse(
        sentences=[
            CitedSentence(
                text="Maritime customs inspections tightened across Hamburg terminals.",
                source_ids=["c-1"],
            ),
            CitedSentence(text="Unsupported extra sentence.", source_ids=["bad-id"]),
            CitedSentence(text="Second unsupported sentence.", source_ids=[]),
        ]
    )
    res_supported = verify_citations(
        partial_resp, ret, ctx, task="lookup", drop_policy="keep_supported"
    )
    assert res_supported.abstained is False
    assert len(res_supported.sentences) == 1
    assert res_supported.citation_support_ratio == pytest.approx(0.3333, abs=1e-3)

    # Refusal sentence still abstains under keep_supported
    refusal_only = CitationResponse(
        sentences=[
            CitedSentence(
                text="I cannot answer from the documents provided.",
                source_ids=["c-1"],
            ),
            CitedSentence(text="Uncited text.", source_ids=[]),
        ]
    )
    res_refusal = verify_citations(
        refusal_only, ret, ctx, task="lookup", drop_policy="keep_supported"
    )
    assert res_refusal.abstained is True
    assert res_refusal.abstain_reason_type == AbstainReason.CITATION_DROP.value

    deps = AgentDeps(auth_ctx=ctx, mcp_client=object(), settings=Settings(_env_file=None))
    fin_out = await finalize_node(
        {
            "question": "What happened?",
            "abstained": True,
            "abstain_reason": "evidence_below_threshold (0.010 < 0.200)",
            "retrieved": ret,
            "flags": {"citation_support_ratio": 0.0},
        },
        {"configurable": {"deps": deps}},
    )
    assert fin_out["flags"]["abstain_reason_type"] == "below_threshold"
    assert fin_out["flags"]["confidence_features"]["top_rerank_prob"] == pytest.approx(0.1824)
    assert fin_out["flags"]["confidence_features"]["top_rerank_logit"] == pytest.approx(-1.5)


@pytest.mark.unit
async def test_cache_hit_makes_zero_llm_calls(tmp_path: Path) -> None:
    from gdelt_intel.agent.graph import build_agent_graph
    from gdelt_intel.cache.semantic_cache import CacheLookupResult, SemanticCacheEntry

    llm_calls = 0

    class _ExplodingLLM:
        model_name = "no-call-expected"

        async def generate_structured(self, **kwargs: Any) -> tuple[Any, LLMUsage]:
            nonlocal llm_calls
            llm_calls += 1
            raise AssertionError("LLM must never be invoked on cache hit")

    captured_intents: list[dict[str, Any]] = []

    class _FakeSemanticCache:
        async def lookup(
            self,
            *,
            question: str,
            intent: dict[str, Any],
            auth_ctx: RequestAuthContext,
            pools: Any,
        ) -> CacheLookupResult:
            del question, auth_ctx, pools
            captured_intents.append(dict(intent))
            return CacheLookupResult(
                hit=True,
                partition_key="sc:v1:acme_corp:analyst:2026-12-08..2026-12-08:hash:1",
                outcome="hit",
                similarity=0.995,
                entry=SemanticCacheEntry(
                    entry_id="e1",
                    normalized_query="Hamburg port inspections yesterday",
                    embedding_f16_b64="",
                    answer={
                        "sentences": [{"text": "Port inspections active.", "source_ids": ["c1"]}],
                        "citations": [{"index": 1, "chunk_id": "c1", "source_uri": ""}],
                        "rendered_text": "Port inspections active. [1]",
                    },
                    evidence_chunk_ids=["c1"],
                    retrieved=[
                        {
                            "chunk_id": "c1",
                            "doc_id": "d1",
                            "tenant_id": "acme_corp",
                            "access_role": "analyst",
                            "event_date": "2026-12-08",
                        }
                    ],
                    data_as_of="2026-12-09T00:00:00Z",
                    created_at=0.0,
                ),
            )

    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-hit"),
        mcp_client=object(),
        settings=Settings(_env_file=None, fastembed_cache_dir=tmp_path / "no_tok"),
        pools=object(),
        llm_client=_ExplodingLLM(),
        semantic_cache=_FakeSemanticCache(),
        clock=FixedClock(dt.date(2026, 12, 9)),
    )
    graph = build_agent_graph()
    res = await graph.ainvoke(
        {"question": "What happened at Hamburg port in Germany yesterday?"},
        config={"configurable": {"deps": deps}},
    )
    assert llm_calls == 0
    assert res["flags"]["cache_hit"] is True
    assert captured_intents[0]["date_from"] == "2026-12-08"
    assert captured_intents[0]["countries"] == ["DE"]
    assert "hamburg" in captured_intents[0]["entities"]


async def test_a_question_about_one_named_event_is_never_a_list(tmp_path: Path) -> None:
    """Claude sometimes calls such a question a timeline. It names one event: look that up."""

    class _SaysTimeline:
        model_name = "fake"

        async def generate_structured(self, *, schema: Any, **_: Any) -> Any:
            return schema(task="timeline"), LLMUsage(model="fake")

    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u"),
        mcp_client=object(),
        settings=Settings(_env_file=None, fastembed_cache_dir=tmp_path / "no_tok"),
        llm_client=_SaysTimeline(),
        clock=FixedClock(dt.date(2026, 12, 9)),
    )
    for question, task in (
        ("In the US, how many sources supported cluster [cls_33cc1ca5b5ab2b4d]?", "lookup"),
        ("What happened in Canada that week?", "timeline"),
    ):
        out = await parse_intent_node(
            {"question": question, "budgets": {}, "flags": {}}, {"configurable": {"deps": deps}}
        )
        assert out["intent"]["task"] == task


@pytest.mark.unit
@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("Nothing about ACM-2066 or Busan.](}", "Nothing about ACM-2066 or Busan."),  # as it came
        ("Nothing about Busan. ]", "Nothing about Busan."),
        ("There is one record (see ACM-2048.)", "There is one record (see ACM-2048.)"),
        ("It says [marker removed].", "It says [marker removed]."),
        ("No full stop [here]", "No full stop [here]"),
    ],
)
def test_a_reason_ends_with_its_last_sentence(written: str, read: str) -> None:
    assert CitationResponse(abstained=True, abstain_reason=written).abstain_reason == read


@pytest.mark.unit
@pytest.mark.parametrize(
    ("written", "read"),
    [
        (
            "Combining the two hops, the ceiling is 531.",
            "Combining the two sources, the ceiling is 531.",
        ),
        ("The hop_1 memo sets 435 hours.", "The memo sets 435 hours."),
        ("hop_1 memo (BTB-2051) sets 330.1.", "Memo (BTB-2051) sets 330.1."),
        ("The plan (hop_1) names no event.", "The plan names no event."),
        ("None of the hop_1 or hop_2 documents mention it.", "None of the documents mention it."),
        ("The annex in hop_2 mandates 289.4 USD.", "The annex mandates 289.4 USD."),
        (
            "The annex in hop_1 document 20ff7217-882c-5d0d-ac85-3cf3dde3d450 states 330.1.",
            "The annex states 330.1.",
        ),
        (
            "The policy hop and the event hop agree.",
            "The policy source and the event source agree.",
        ),
        # nothing of ours in these
        ("German farmers sold fewer hops this year.", "German farmers sold fewer hops this year."),
        ("cls_6bdc69069d508deb has 8 mentions.", "cls_6bdc69069d508deb has 8 mentions."),
    ],
)
def test_our_internal_names_never_reach_a_reader(written: str, read: str) -> None:
    said = CitationResponse(sentences=[CitedSentence(text=written)], abstain_reason=written)
    assert said.sentences[0].text == said.abstain_reason == read


def _parts() -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    meta = {"title": "Escalation memo (ACM-2013)", "event_date": "2026-11-20"}
    passages = {
        "intro": {"doc_id": "memo", **meta},
        "annex": {"doc_id": "memo", **meta},
        "other": {"doc_id": "elsewhere", "title": "Another memo (ACM-2099)", "event_date": None},
    }
    texts = {
        "intro": "On 2026-12-07 a dependency was flagged. It concerns 4,200 units.",
        "annex": "Record ACM-2013 sets a reserve ceiling of 423.7 USD, effective 2026-11-26.",
        "other": "Record ACM-2099 sets a reserve ceiling of 88.5 USD.",
    }
    return passages, texts


@pytest.mark.unit
@pytest.mark.parametrize(
    ("sentence", "named", "right"),
    [
        # as a person found it: the right document, the wrong part of it
        ("ACM-2013 sets 423.7 USD, effective 2026-11-26.", ["intro"], ["annex"]),
        # both parts are needed
        ("It concerns 4,200 units, and the ceiling is 423.7 USD.", ["intro"], ["intro", "annex"]),
        ("ACM-2013 sets 423.7 USD.", ["annex"], ["annex"]),  # right already
        ("A dependency was flagged.", ["intro"], ["intro"]),  # nothing to look up
        ("The memo was written in 2026.", ["intro"], ["intro"]),  # a year says too little
        # another document has the figure. Claude didn't name it, so it is not for code to add
        ("The ceiling is 88.5 USD.", ["intro"], ["intro"]),
        ("The ceiling is 999.9 USD.", ["intro"], ["intro"]),  # it stands nowhere
    ],
)
def test_a_source_points_at_the_part_that_has_the_figure(
    sentence: str, named: list[str], right: list[str]
) -> None:
    passages, texts = _parts()
    assert point_at_the_right_part(sentence, named, passages, texts) == right


@pytest.mark.unit
def test_the_pointer_never_moves_to_what_the_person_may_not_read() -> None:
    passages, texts = _parts()
    found = [
        {"chunk_id": key, "tenant_id": "acme_corp", "access_role": "analyst", **meta}
        for key, meta in passages.items()
    ]
    found[1]["access_role"] = "restricted"  # the part that has the figure
    said = CitationResponse(
        sentences=[CitedSentence(text="ACM-2013 sets 423.7 USD.", source_ids=["intro"])]
    )

    def seen_by(role: Any) -> Any:
        asker = RequestAuthContext(tenant_id="acme_corp", role=role, user_id="u")
        return verify_citations(said, found, asker, texts=texts)

    may = seen_by("restricted")
    assert [c["chunk_id"] for c in may.citations] == ["annex"] and may.moved_sources == 1
    assert may.rendered_text == "ACM-2013 sets 423.7 USD. [1]"
    # whoever may not read that part doesn't get the figure either, with whatever source beside it
    may_not = seen_by("analyst")
    assert may_not.abstained and not may_not.citations and "423.7" not in may_not.rendered_text


class _Declines:
    """Says no as often as it is told to, with the right answer in its reason, and then answers."""

    model_name = "declines"

    def __init__(self, times: int) -> None:
        self.times, self.asked = times, list[str]()

    async def generate_structured(self, *, prompt: str, schema: Any, **_: Any) -> Any:
        self.asked.append(prompt)
        usage = LLMUsage(model=self.model_name, input_tokens=10, output_tokens=10)
        if self.times < 0 and len(self.asked) == 2:
            raise ProviderUnavailableError("busy")
        if len(self.asked) <= abs(self.times):
            why = "The documents identify Durban Bulk Quay, but the figure isn't confirmed."
            return CitationResponse(abstained=True, abstain_reason=why), usage
        said = CitedSentence(text="It is Durban Bulk Quay.", source_ids=[str(uuid.UUID(int=1))])
        return CitationResponse(sentences=[said]), usage


@pytest.mark.unit
@pytest.mark.parametrize(
    ("asks", "times", "enabled", "requests", "declined", "flag"),
    [
        ("Which facility has the ceiling of ACM-2137?", 1, True, 2, False, "answered"),
        ("Which facility has the ceiling of ACM-2137?", 2, True, 2, True, "declined again"),
        ("Which facility has the ceiling of ACM-2137?", 1, False, 1, True, None),
        # the record wasn't found, or none is named: then a no is a no
        ("Which facility has the ceiling of ACM-2138?", 1, True, 1, True, None),
        ("Which facility has the highest ceiling?", 1, True, 1, True, None),
        # a part of another number is no record that was found
        ("Which facility has the ceiling of ACM-213?", 1, True, 1, True, None),
        ("Which facility has the ceiling of ACM-2137?", 0, True, 1, False, None),
        # it can't be reached the second time: the first answer stands, and that is no error
        ("Which facility has the ceiling of ACM-2137?", -1, True, 2, True, "failed"),
    ],
)
async def test_one_more_look_when_the_record_asked_about_was_found(
    asks: str, times: int, enabled: bool, requests: int, declined: bool, flag: str | None
) -> None:
    claude = _Declines(times)
    chunk = str(uuid.UUID(int=1))
    text = "Control record ACM-2137 for Durban Bulk Quay sets a ceiling of 737.4 percent."
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u"),
        mcp_client=None,
        settings=Settings(second_look_enabled=enabled),
        llm_client=claude,
        clock=FixedClock(dt.datetime(2026, 12, 13, tzinfo=dt.UTC)),
        text_cache={chunk: text},
    )
    item = {
        "chunk_id": chunk,
        "doc_id": str(uuid.UUID(int=2)),
        "tenant_id": "acme_corp",
        "access_role": "analyst",
        "source_type": "tenant_doc",
        "title": "Memo",
        "snippet": text,
        "score": 1.0,
    }
    out = await generate_cited_answer_node(
        {"question": asks, "retrieved": [item], "flags": {"kept": True}},
        {"configurable": {"deps": deps}},
    )
    assert len(claude.asked) == requests and out["abstained"] is declined
    assert out["flags"].get("second_look") == flag and out["flags"]["kept"]
    if requests == 2:
        assert "ACM-2137 is in at least one of them" in claude.asked[1]
        assert claude.asked[1].startswith(claude.asked[0])  # nothing new is shown


@pytest.mark.unit
@pytest.mark.parametrize(
    ("says", "kept"),
    [
        ("The limit is 150 hours.", True),
        ("The limit is 999.5 hours, signed by the CEO.", False),
        ("The event was on 2025-11-25.", False),
        ("The limit is 150 hours, and I found no limit of 999 hours.", True),
        ("It applies to record ACM-2049.", False),
        ("There are 12 of them.", True),  # too small a number to look up
        ("Goods must leave within 42 hours.", False),  # small, but with a unit
        ("The limit is 999 hours, not enough for a weekend.", False),
        ("It took forty-two hours.", True),  # written as words: not looked at, and AUDIT.md says so
    ],
)
def test_a_figure_that_stands_nowhere_takes_its_sentence_along(says: str, kept: bool) -> None:
    """A valid source beside it isn't enough: "999.5 hours" was shown with one that says 150."""
    cid = str(uuid.UUID(int=1))
    meta = {"chunk_id": cid, "doc_id": "d", "tenant_id": "global_public", "access_role": "public"}
    texts = {cid: "Record ACM-2048 sets a limit of 150 hours from 2026-11-25."}
    ctx = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u")

    def check(meta: dict[str, Any], texts: dict[str, str]) -> Any:
        reply = CitationResponse(sentences=[CitedSentence(text=says, source_ids=[cid])])
        return verify_citations(reply, [meta], ctx, question="Which limit?", texts=texts)

    assert bool(check(meta, texts).sentences) is kept
    # a count beside it is no excuse, and without the words nothing can be said
    assert bool(check(meta | {"source_type": "gdelt_metrics"}, texts).sentences) is kept
    assert check(meta, {}).sentences


_TWO_RECORDS = {
    "a": (
        "ACM-2048 Rotterdam storage limit",
        "Record ACM-2048 sets a storage ceiling of 420 tonnes for Rotterdam. "
        "Review every 6 months. Approved by the board.",
    ),
    "b": (
        "ACM-2066 Busan reserve limit",
        "Record ACM-2066 sets a reserve limit of 970 tonnes for Busan Transshipment Pier.",
    ),
    "n": (
        "Protest in Lyon",
        "On 2026-12-10 teachers protested in Lyon, France. 35 articles in 12 outlets.",
    ),
}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("says", "cited", "kept"),
    [
        ("ACM-2048 sets a ceiling of 420 tonnes.", "a", True),
        ("ACM-2048 sets a ceiling of 970 tonnes.", "a", False),
        ("ACM-2048 sets a ceiling of 970 tonnes.", "b", False),
        ("ACM-2048 sets a ceiling of 420 kilograms.", "a", False),
        ("It is reviewed every 12 months.", "a", False),  # the 12 are outlets, in the news
        ("It is reviewed every 6 months.", "a", True),
        ("The two limits add up to 1,390 tonnes.", "ab", True),
        ("ACM-2048 and ACM-2066 set 1,390 tonnes together.", "ab", True),
        ("The two limits add up to 1,391 tonnes.", "ab", False),
        ("ACM-2048 sets 420 tonnes and ACM-2066 sets 970 tonnes.", "ab", True),
        ("ACM-2048 doesn't set 970 tonnes but 420.", "a", True),
        ("ACM-2048 sets 420 tonnes, and 35 articles speak of Lyon.", "an", True),
        ("Its limit is 970 tonnes.", "a", False),
        ("The protest was in 12 outlets, with 35 articles.", "n", True),
        ("The protest was on 2026-12-10.", "n", True),
        ("The ceiling is 420 t.", "a", True),
        ("Der Grenzwert liegt bei 420 Tonnen.", "a", True),  # a unit it can't read says nothing
    ],
)
def test_a_figure_belongs_to_the_record_that_the_sentence_names(
    says: str, cited: str, kept: bool
) -> None:
    """One record's figure passed for another's, because both had been found (29 December)."""
    passages = [
        {
            "chunk_id": cid,
            "doc_id": f"doc-{cid}",
            "title": title,
            "tenant_id": "global_public" if cid == "n" else "acme_corp",
            "access_role": "public" if cid == "n" else "restricted",
            "source_type": "gdelt_event" if cid == "n" else "tenant_doc",
        }
        for cid, (title, _) in _TWO_RECORDS.items()
    ]
    texts = {cid: text for cid, (_, text) in _TWO_RECORDS.items()}
    ctx = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u")
    reply = CitationResponse(sentences=[CitedSentence(text=says, source_ids=list(cited))])
    shown = verify_citations(reply, passages, ctx, question="What does it set?", texts=texts)
    assert bool(shown.sentences) is kept


@pytest.mark.unit
@pytest.mark.parametrize(
    ("says", "kept"),
    [
        ("I found 1,404 events.", True),
        ("I found 404 in France and 1,000 in Spain, 596 more.", True),
        ("France had 29% of them.", True),
        ("I found 777 events.", False),
    ],
)
def test_counts_may_be_added_up_and_compared_but_not_invented(says: str, kept: bool) -> None:
    """With a count among the sources, no figure at all was looked up."""
    cid = "metrics:1"
    meta = {"chunk_id": cid, "tenant_id": "global_public", "access_role": "public"}
    rows = [("France (FR)", 404), ("Spain (ES)", 1000)]
    counted = {
        "group_by": "country",
        "buckets": [{"bucket": name, "event_count": n} for name, n in rows],
        "total_events": 1404,
    }
    texts = {cid: json.dumps(counted)}
    ctx = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u")
    reply = CitationResponse(sentences=[CitedSentence(text=says, source_ids=[cid])])
    shown = verify_citations(
        reply, [meta | {"source_type": "gdelt_metrics"}], ctx, question="How many?", texts=texts
    )
    assert bool(shown.sentences) is kept


@pytest.mark.unit
def test_a_timeline_is_checked_for_invented_figures_too() -> None:
    """It is the usual answer to "what happened last week?", and nobody looked at its figures."""
    cid = str(uuid.UUID(int=1))
    meta = {"chunk_id": cid, "tenant_id": "global_public", "access_role": "public"}
    meta["event_date"] = "2026-11-25"
    texts = {cid: "150 people marched in Paris on 2026-11-25."}
    ctx = RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u")
    entries = [
        TimelineEntry(date="2026-11-25", text="150 people marched in Paris.", source_ids=[cid]),
        TimelineEntry(date="2026-11-25", text="Police counted 9,000 people.", source_ids=[cid]),
        # the last day that was asked about stands in no source, and may be named
        TimelineEntry(date="2026-11-25", text="The only march up to 2026-11-30.", source_ids=[cid]),
    ]
    shown = verify_citations(
        CitationResponse(timeline_entries=entries),
        [meta],
        ctx,
        task="timeline",
        question="What happened in Paris from 2026-11-20 to 2026-11-30?",
        texts=texts,
    )
    assert "150 people" in shown.rendered_text and "2026-11-30" in shown.rendered_text
    assert "9,000" not in shown.rendered_text and shown.invented_figures == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    ("said", "source", "why"),
    [
        ("One source reported it on 2026-11-26.", "cls_0d9fe388c5ccbfa6", "rejected_source_ids"),
        ("The limit rose from 150 hours.", "", "unconfirmed_figures"),
        ("It happened on 2025-03-04.", "", "invented_figures"),
    ],
)
def test_when_nothing_is_left_of_an_answer_the_reason_is_still_told(
    said: str, source: str, why: str
) -> None:
    """In a practice run three questions got no answer, and no file said what was thrown out."""
    chunk = str(uuid.UUID(int=1))
    found = {
        "chunk_id": chunk, "doc_id": str(uuid.UUID(int=2)), "tenant_id": "global_public",
        "access_role": "public", "source_type": "gdelt_event", "event_date": "2026-11-26",
    }  # fmt: skip
    out = verify_citations(
        CitationResponse(sentences=[CitedSentence(text=said, source_ids=[source or chunk])]),
        [found],
        RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u"),
        question="Why did the limit rise from 150 hours in cluster [cls_0d9fe388c5ccbfa6]?",
        texts={
            chunk: "On 2026-11-26 China denounced it [Cluster cls_0d9fe388c5ccbfa6]. 1 sources."
        },
    )
    assert out.abstained and out.abstain_reason == "insufficient_citations"
    told = {
        "rejected_source_ids": out.rejected_source_ids,
        "unconfirmed_figures": out.unconfirmed_figures,
        "invented_figures": out.invented_figures,
    }
    assert [name for name, value in told.items() if value] == [why]
    assert out.refused_figures == (["2025-03-04"] if why == "invented_figures" else [])


NEWS = {"source_type": "gdelt_event", "event_date": "2026-11-26"}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("said", "source", "kept"),
    [
        ("Between 2026-11-25 and 2026-11-27, one source reported the event.", NEWS, True),
        ("In the window 2026-11-25 to 2026-11-27 one source reported it.", NEWS, True),
        # one of the two dates by itself is a claim, and no source has it
        ("One source reported it on 2026-11-27.", NEWS, False),
        ("Between 2026-11-25 and 2026-11-27 one source reported it, on 2026-11-25.", NEWS, False),
        # another period than the one asked about
        ("Between 2026-11-20 and 2026-11-27, one source reported the event.", NEWS, False),
        # the event is from another day, so it wasn't between the two
        ("Between 2026-11-25 and 2026-11-27, one source reported the event.",
         NEWS | {"event_date": "2026-11-29"}, False),
        # what a company rule says about a period has to stand in the rule
        ("The limit holds between 2026-11-25 and 2026-11-27.",
         {"source_type": "tenant_doc", "event_date": "2026-11-26"}, False),
    ],
)  # fmt: skip
def test_the_period_that_was_asked_about_may_be_repeated(
    said: str, source: dict[str, Any], kept: bool
) -> None:
    """Claude gave the right number "between" the two days of the question, and the check threw it
    away, because no source has these two days. It says when was looked, and claims nothing."""
    chunk = str(uuid.UUID(int=1))
    out = verify_citations(
        CitationResponse(sentences=[CitedSentence(text=said, source_ids=[chunk])]),
        [{"chunk_id": chunk, "doc_id": chunk, "tenant_id": "global_public", "access_role": "public"}
         | source],
        RequestAuthContext(tenant_id="acme_corp", role="public", user_id="u"),
        question="Between 2026-11-25 and 2026-11-27 in CN, how many sources reported the event?",
        texts={chunk: f"On {source['event_date']} China denounced it. 1 sources."},
    )  # fmt: skip
    assert out.abstained is not kept


class _OnePartAtATime:
    """Stands in for Claude: a tighter search for exactly what it is asked about."""

    model_name = "fake"

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def generate_structured(self, *, prompt: str, schema: type, **_: object) -> tuple:
        self.asked.append(prompt)
        about = "port strike" if "strike" in prompt else "berth rule"
        return schema(query=f"tighter {about}"), LLMUsage(
            model="fake", input_tokens=10, output_tokens=5
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("with_claude", [True, False])
async def test_a_second_search_keeps_the_parts_of_the_question(with_claude: bool) -> None:
    """Every part got the same new words and lost its name. So the parts found the same documents,
    and the answer could not tell which belongs to which."""
    claude = _OnePartAtATime() if with_claude else None
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(user_id="u1", tenant_id="acme_shipping", role="analyst"),
        mcp_client=object(),
        settings=Settings(_env_file=None),
        llm_client=claude,
    )
    days = {"date_from": "2026-11-01", "date_to": "2026-11-07"}
    first = [
        {
            "name": "hybrid_search",
            "arguments": {"query": sq} | rest,
            "hop_id": f"hop_{n}",
            "sub_query": sq,
        }
        for n, (sq, rest) in enumerate(
            (
                ("the port strike in Hamburg", {"countries": ["DE"]} | days),
                ("our berth rule", {"source_types": ["tenant_doc"]}),
            ),
            1,
        )
    ]
    asked = "What about the port strike in Hamburg and our berth rule?"
    out = await reformulate_node(
        {"question": asked, "plan": first, "rounds": 1},
        {"configurable": {"deps": deps}},
    )
    again = out["plan"]
    assert [(c["name"], c["hop_id"], c["sub_query"]) for c in again] == [
        (c["name"], c["hop_id"], c["sub_query"]) for c in first
    ]
    strike, rule = (c["arguments"]["query"] for c in again)
    assert "strike" in strike and "berth" not in strike
    assert "berth" in rule and "strike" not in rule
    # and each part keeps its own place and time
    assert [c["arguments"] | {"query": ""} for c in again] == [
        c["arguments"] | {"query": ""} for c in first
    ]


def test_a_figure_is_seen_in_a_script_without_blanks() -> None:
    """No figure of a Japanese or Chinese answer was looked up, so an invented one stayed."""
    assert facts_in("上限は999トンです") == {"999"}
    assert facts_in("记录ACM-2050规定1,960吨") == {"ACM-2050", "1960"}
    assert facts_in("December 1-13, 2026, and 13, 14") == set()

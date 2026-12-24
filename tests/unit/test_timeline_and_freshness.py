"""Unit tests for timeline specialization, progressive AG-UI entries, and freshness SLO."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from gdelt_intel.agent import (
    AgentDeps,
    CitationResponse,
    Intent,
    build_agent_graph,
    verify_citations,
)
from gdelt_intel.agent.state import CitedSentence, TimelineEntry
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage


class _FakeTimelineLLM:
    def __init__(self, *, empty_entries: bool = False) -> None:
        self.model_name = "fake-timeline-llm"
        self.empty_entries = empty_entries

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        return "Summary", LLMUsage(model=self.model_name, input_tokens=5, output_tokens=5)

    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: type[Any],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[Any, LLMUsage]:
        del prompt, system_instruction, temperature, max_output_tokens
        usage = LLMUsage(model=self.model_name, input_tokens=30, output_tokens=30)
        if schema is Intent:
            return Intent(
                task="timeline",
                query_rewrite="diplomatic meetings Germany",
                date_from="2026-12-07",
                date_to="2026-12-09",
                countries=["DE"],
            ), usage
        if schema is CitationResponse:
            if self.empty_entries:
                return CitationResponse(abstained=True, abstain_reason="empty_window"), usage
            return CitationResponse(
                # Deliberately unsorted to verify deterministic chronological sorting.
                timeline_entries=[
                    TimelineEntry(
                        date="2026-12-09",
                        text="Trade talks concluded in Frankfurt.",
                        source_ids=["00000000-0000-0000-0000-000000000009"],
                    ),
                    TimelineEntry(
                        date="2026-12-07",
                        text="Initial talks began in Berlin.",
                        source_ids=["00000000-0000-0000-0000-000000000007"],
                    ),
                ],
                abstained=False,
            ), usage
        raise AssertionError(f"Unexpected schema: {schema}")


class _TimelineStubMCP:
    def __init__(
        self, *, empty_window: bool = False, items: list[dict[str, Any]] | None = None
    ) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.empty_window = empty_window
        self.items = items or []

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        verify_lock: bool = True,
        resolve_offload: bool = False,
    ) -> dict[str, Any]:
        del verify_lock, resolve_offload
        self.calls.append((name, arguments))
        if name == "query_event_metrics":
            if self.empty_window:
                return {"group_by": "day", "buckets": [], "total_events": 0}
            return {
                "group_by": "day",
                "buckets": [
                    {
                        "bucket": "2026-12-07",
                        "event_count": 4,
                        "total_articles": 12,
                        "mean_goldstein": 2.1,
                        "mean_tone": 0.4,
                    },
                    {
                        "bucket": "2026-12-09",
                        "event_count": 5,
                        "total_articles": 16,
                        "mean_goldstein": 3.0,
                        "mean_tone": 0.8,
                    },
                ],
                "total_events": 9,
            }
        if name == "hybrid_search":
            if self.empty_window:
                return {"items": [], "returned_count": 0}
            first, last = str(arguments["date_from"]), str(arguments["date_to"])
            matched = [it for it in self.items if first <= str(it.get("event_date")) <= last]
            return {"items": matched, "returned_count": len(matched)}
        raise AssertionError(f"Unexpected tool: {name}")

    async def read_resource(self, uri: str) -> dict[str, Any]:
        del uri
        return {"payload": {"items": []}}


def test_verify_citations_timeline_sorts_enforces_lag_and_abstains() -> None:
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-1")
    retrieved = [
        {
            "chunk_id": "cid-d9",
            "doc_id": "did-d9",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Day 9 Dispatch",
            "event_date": "2026-12-09",
            "source_type": "gdelt_event",
            "source_uri": "https://news.example/9",
        },
        {
            "chunk_id": "cid-d7",
            "doc_id": "did-d7",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Day 7 Dispatch",
            "event_date": "2026-12-08",  # Within ±1 day UTC lag of claimed 2026-12-07
            "source_type": "gdelt_event",
            "source_uri": "https://news.example/7",
        },
        {
            "chunk_id": "cid-stale-date",
            "doc_id": "did-stale",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Wrong Window Dispatch",
            "event_date": "2026-12-01",
            "source_type": "gdelt_event",
            "source_uri": "https://news.example/1",
        },
    ]

    resp = CitationResponse(
        timeline_entries=[
            TimelineEntry(date="2026-12-09", text="Summit ended.", source_ids=["cid-d9"]),
            TimelineEntry(date="2026-12-07", text="Summit opened.", source_ids=["cid-d7"]),
            TimelineEntry(date="2026-12-08", text="Off-date claim.", source_ids=["cid-stale-date"]),
        ]
    )
    res_abstain = verify_citations(
        resp, retrieved, ctx, task="timeline", max_date_lag_days=1, drop_policy="legacy_ratio"
    )
    # 1 of 3 dropped (33.3% > 30%) -> forced abstention under legacy_ratio
    assert res_abstain.abstained is True
    assert res_abstain.abstain_reason == "insufficient_timeline_citations"
    assert res_abstain.dropped_timeline_entries == 1

    res_keep = verify_citations(
        resp, retrieved, ctx, task="timeline", max_date_lag_days=1, drop_policy="keep_supported"
    )
    assert res_keep.abstained is False
    assert res_keep.dropped_timeline_entries == 1
    assert [e.date for e in res_keep.timeline_entries] == ["2026-12-07", "2026-12-09"]

    # 2 valid entries within ±1 day lag -> sorted chronologically
    resp_ok = CitationResponse(
        timeline_entries=[
            TimelineEntry(date="2026-12-09", text="Summit ended.", source_ids=["cid-d9"]),
            TimelineEntry(date="2026-12-07", text="Summit opened.", source_ids=["cid-d7"]),
        ]
    )
    res_ok = verify_citations(resp_ok, retrieved, ctx, task="timeline", max_date_lag_days=1)
    assert res_ok.abstained is False
    assert [e.date for e in res_ok.timeline_entries] == ["2026-12-07", "2026-12-09"]
    assert res_ok.citations[0]["chunk_id"] == "cid-d7"
    assert res_ok.citations[1]["chunk_id"] == "cid-d9"
    assert res_ok.rendered_text.startswith("- 2026-12-07:")


async def test_timeline_graph_counts_then_searches_once_and_emits_agui_entries(
    tmp_path: Path,
) -> None:
    now_ref = dt.date(2026, 12, 9)
    cfg = Settings(
        fastembed_cache_dir=tmp_path / "no_tok",
        harness_max_tool_rounds=4,
        freshness_slo_minutes=45,
        timeline_date_lag_days=1,
    )
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-1")
    items = [
        {
            "source_id": "00000000-0000-0000-0000-000000000007",
            "doc_id": "10000000-0000-0000-0000-000000000007",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Berlin Talks Open",
            "event_date": "2026-12-07",
            "date_added": "2026-12-09T23:45:00Z",  # 14m before EOD ref_date -> fresh!
            "country": "DE",
            "source_type": "gdelt_event",
            "score": 0.9,
            "rerank_score": 2.0,
            "snippet": "Initial talks began in Berlin on 2026-12-07.",
        },
        {
            "source_id": "00000000-0000-0000-0000-000000000009",
            "doc_id": "10000000-0000-0000-0000-000000000009",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Frankfurt Agreement",
            "event_date": "2026-12-09",
            "date_added": "2026-12-09T23:45:00Z",
            "country": "DE",
            "source_type": "gdelt_event",
            "score": 0.92,
            "rerank_score": 2.4,
            "snippet": "Trade talks concluded in Frankfurt on 2026-12-09.",
        },
    ]
    mcp = _TimelineStubMCP(items=items)
    events: list[dict[str, Any]] = []

    async def _sink(ev: dict[str, Any]) -> None:
        events.append(ev)

    deps = AgentDeps(
        auth_ctx=ctx,
        mcp_client=mcp,
        settings=cfg,
        llm_client=_FakeTimelineLLM(),
        reference_date=now_ref,
        event_sink=_sink,
    )
    graph = build_agent_graph()
    res = await graph.ainvoke(
        {"question": "Give me a timeline of diplomatic talks in Germany Dec 7 to Dec 9 2026."},
        config={"configurable": {"deps": deps}},
    )

    assert res["abstained"] is False
    # First the count, which names the most reported stories. Then one search in the same place and
    # time. It used to look at three days of the window, and what fell between them was lost.
    (count, counted), (search, searched) = mcp.calls
    assert (count, search) == ("query_event_metrics", "hybrid_search")
    assert counted["group_by"] == "day"
    for calls in (counted, searched):
        assert (calls["date_from"], calls["date_to"]) == ("2026-12-07", "2026-12-09")
    assert res["rounds"] == 2
    assert res["budgets"]["rounds_used"] <= 4
    assert [e["date"] for e in res["answer"]["timeline_entries"]] == ["2026-12-07", "2026-12-09"]
    assert res["answer"]["stale_warning"] is False

    timeline_events = [
        ev for ev in events if ev.get("type") == "CUSTOM" and ev.get("name") == "timeline_entry"
    ]
    assert [ev["value"]["date"] for ev in timeline_events] == ["2026-12-07", "2026-12-09"]
    # Emitted strictly AFTER verify_citations finished
    verify_idx = next(
        i
        for i, ev in enumerate(events)
        if ev.get("type") == "STEP_FINISHED" and ev.get("stepName") == "verify_citations"
    )
    first_entry_idx = next(
        i
        for i, ev in enumerate(events)
        if ev.get("type") == "CUSTOM" and ev.get("name") == "timeline_entry"
    )
    assert first_entry_idx > verify_idx


class _ListingMCP(_TimelineStubMCP):
    """A count tool that also names every event it counted."""

    async def call_tool(self, name: str, arguments: dict[str, Any], **kw: Any) -> dict[str, Any]:
        self.calls.append((name, arguments))
        assert name == "query_event_metrics", "the list is complete, so nothing is searched for"
        events = [
            {
                "source_id": f"00000000-0000-0000-0000-{n:012d}",
                "doc_id": f"10000000-0000-0000-0000-{n:012d}",
                "tenant_id": "global_public",
                "access_role": "public",
                "cluster_id": f"cls_{n:016d}",
                "event_date": f"2026-12-{7 + n // 5:02d}",
                "title": f"Talks number {n}",
            }
            for n in range(12)
        ]
        return {"group_by": "day", "buckets": [], "total_events": 12, "events": events}


async def test_a_complete_list_reaches_the_answer_whole(tmp_path: Path) -> None:
    prompts: list[tuple[str, str]] = []

    class _ListsAll:
        model_name = "fake"

        async def generate_structured(
            self, *, prompt: str, schema: Any, system_instruction: str = "", **kw: Any
        ) -> Any:
            prompts.append((prompt, system_instruction))
            found = re.findall(
                r'id="(0{8}-[^"]+)" source_type="gdelt_event" date="([^"]+)"', prompt
            )
            entries = [
                {"date": d, "text": "Talks took place.", "source_ids": [i]} for i, d in found
            ]
            return schema(timeline_entries=entries), LLMUsage(model="fake")

    mcp = _ListingMCP(items=[])
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-1"),
        mcp_client=mcp,
        settings=Settings(fastembed_cache_dir=tmp_path / "no_tok"),
        llm_client=_ListsAll(),
        reference_date=dt.date(2026, 12, 9),
    )
    for n in range(12):
        deps.text_cache[f"00000000-0000-0000-0000-{n:012d}"] = f"Talks number {n} in Berlin. " * 12
    question = (
        "List in chronological order all events in DE under CAMEO root code 04 Dec 7 to Dec 9 2026"
    )
    res = await build_agent_graph().ainvoke(
        {"question": question}, config={"configurable": {"deps": deps}}
    )
    cited = [e["source_ids"][0][-2:] for e in res["answer"]["timeline_entries"]]
    assert cited == [f"{n:02d}" for n in range(12)]
    assert [c[0] for c in mcp.calls] == ["query_event_metrics"]
    prompt, instruction = prompts[-1]
    assert "EVERY gdelt_event document" in instruction and "at most 6" not in instruction
    assert '"events"' not in prompt  # each event is there once, as its own passage


async def test_freshness_stale_warning_and_empty_timeline_abstention(tmp_path: Path) -> None:
    cfg = Settings(
        fastembed_cache_dir=tmp_path / "no_tok",
        harness_max_tool_rounds=2,
        freshness_slo_minutes=45,
        query_trace_log_path=tmp_path / "traces.jsonl",
    )
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-1")

    # 1. Stale warning fires when newest DATEADDED > 45 minutes before reference_date EOD
    stale_items = [
        {
            "source_id": "00000000-0000-0000-0000-000000000007",
            "doc_id": "10000000-0000-0000-0000-000000000007",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Old Event",
            "event_date": "2026-12-07",
            "date_added": "2026-12-07T10:00:00Z",
            "country": "DE",
            "source_type": "gdelt_event",
            "score": 0.9,
            "rerank_score": 2.0,
            "snippet": "Old event in Berlin on 2026-12-07.",
        },
        {
            "source_id": "00000000-0000-0000-0000-000000000009",
            "doc_id": "10000000-0000-0000-0000-000000000009",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Stale Event",
            "event_date": "2026-12-09",
            "date_added": "2026-12-09T10:00:00Z",  # 13h59m before 23:59:59Z -> stale!
            "country": "DE",
            "source_type": "gdelt_event",
            "score": 0.9,
            "rerank_score": 2.0,
            "snippet": "Another event on 2026-12-09.",
        },
    ]
    mcp_stale = _TimelineStubMCP(items=stale_items)
    deps_stale = AgentDeps(
        auth_ctx=ctx,
        mcp_client=mcp_stale,
        settings=cfg,
        llm_client=_FakeTimelineLLM(),
        reference_date=dt.date(2026, 12, 9),
    )
    graph = build_agent_graph()
    res_stale = await graph.ainvoke(
        {"question": "Timeline of Germany events"},
        config={"configurable": {"deps": deps_stale}},
    )
    assert res_stale["abstained"] is False
    assert res_stale["answer"]["stale_warning"] is True
    assert "freshness SLO" in str(res_stale["answer"]["stale_reason"])
    assert res_stale["data_as_of"]

    # 2. Empty window forces abstention and emits zero timeline_entry events
    empty_events: list[dict[str, Any]] = []

    async def _empty_sink(ev: dict[str, Any]) -> None:
        empty_events.append(ev)

    mcp_empty = _TimelineStubMCP(empty_window=True)
    deps_empty = AgentDeps(
        auth_ctx=ctx,
        mcp_client=mcp_empty,
        settings=cfg,
        llm_client=_FakeTimelineLLM(empty_entries=True),
        reference_date=dt.date(2026, 12, 9),
        event_sink=_empty_sink,
    )
    res_empty = await graph.ainvoke(
        {"question": "Timeline of Germany events in January 2025"},
        config={"configurable": {"deps": deps_empty}},
    )
    assert res_empty["abstained"] is True
    assert not [
        ev
        for ev in empty_events
        if ev.get("type") == "CUSTOM" and ev.get("name") == "timeline_entry"
    ]
    assert json.loads(json.dumps(res_empty["answer"]))["stale_warning"] is False


def test_lookup_task_ignores_stray_timeline_entries_when_sentences_present() -> None:
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-lookup")
    retrieved = [
        {
            "chunk_id": "cid-1",
            "doc_id": "did-1",
            "tenant_id": "global_public",
            "access_role": "public",
            "title": "Trade Briefing",
            "event_date": "2026-12-08",
            "source_type": "gdelt_event",
            "source_uri": "https://news.example/trade",
        }
    ]

    resp = CitationResponse(
        sentences=[CitedSentence(text="Port talks continued cleanly.", source_ids=["cid-1"])],
        timeline_entries=[
            TimelineEntry(
                date="2026-12-08",
                text="Port talks continued cleanly.",
                source_ids=["cid-1"],
            )
        ],
    )
    res = verify_citations(resp, retrieved, ctx, task="lookup")
    assert res.abstained is False
    assert len(res.sentences) == 1
    assert res.timeline_entries == []
    assert "[1]" in res.rendered_text

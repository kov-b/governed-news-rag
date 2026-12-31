"""The biggest story: named by code from the counts, without Claude."""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import biggest, replies
from gdelt_intel.agent.guardrails import is_chunk_authorized
from gdelt_intel.agent.state import AgentState, extract_deps
from gdelt_intel.agent.steps.common import emit
from gdelt_intel.agent.steps.rank import hydrate_missing_texts
from gdelt_intel.ingestion.reference import load_reference_tables


def route_after_tools(state: AgentState) -> Literal["name_the_biggest", "rerank_and_compact"]:
    asked = (state.get("flags") or {}).get("asks_for_the_biggest") and not state.get("abstained")
    there = any(
        c.get("most_reported") or c.get("events") for c in state.get("metrics_results") or []
    )
    return "name_the_biggest" if asked and there else "rerank_and_compact"


def _with_links(counted: dict[str, Any], known: dict[str, dict[str, Any]]) -> dict[str, Any]:
    def linked(story: dict[str, Any]) -> dict[str, Any]:
        return story | {"source_uri": known.get(str(story["source_id"]), {}).get("source_uri")}

    lists = {k: [linked(e) for e in counted.get(k) or []] for k in ("events", "most_reported")}
    most = counted.get("most_articles")
    return counted | lists | {"most_articles": linked(most) if most else None}


async def name_the_biggest_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Every story here was named by the count tool, which counts public news alone."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="name_the_biggest")
    counted = list(state.get("metrics_results") or [])
    names = load_reference_tables().iso2_to_name
    asked = (state.get("intent") or {}).get("countries") or []
    places = [names[c] for c in asked[: len(counted)] if c in names]
    first, last = (
        dt.date.fromisoformat(str(counted[0]["counted"][k])) for k in ("date_from", "date_to")
    )
    known = {str(i["chunk_id"]): dict(i) for i in state.get("retrieved") or []}
    # brings the link of each, by the same access rule as any passage
    await hydrate_missing_texts(deps, list(known.values()))
    where = f" ({' and '.join(places)})" if places else ""
    told = biggest.said(
        [_with_links(c, known) for c in counted],
        when=f"{replies.said_days(first, last)}{where}",
        by_articles="article" in str(state.get("question", "")).lower(),
    )
    items = [known[str(story["source_id"])] for _, story in told]
    items = [i for i in items if is_chunk_authorized(i, deps.auth_ctx)]
    number = {i["chunk_id"]: n for n, i in enumerate(items, start=1)}
    sentences = [
        {"text": text, "source_ids": [str(story["source_id"])]}
        for text, story in told
        if str(story["source_id"]) in number
    ]
    shown = "chunk_id doc_id title event_date country source_type source_uri access_role".split()
    await emit(deps, "STEP_FINISHED", stepName="name_the_biggest")
    return {
        "retrieved": items,
        "answer": {
            "sentences": sentences,
            "timeline_entries": [],
            "citations": [
                {"index": number[i["chunk_id"]], **{k: i[k] for k in shown}} for i in items
            ],
            "rendered_text": " ".join(
                f"{s['text']} [{number[s['source_ids'][0]]}]" for s in sentences
            ),
        },
        "flags": dict(state.get("flags") or {})
        | {"answered_by": "code", "citation_support_ratio": 1.0},
    }

"""Has this person's company and role asked the same before?"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent.compaction import _extract_entities
from gdelt_intel.agent.state import AgentState, extract_deps
from gdelt_intel.agent.steps.common import effective_ref_date, emit
from gdelt_intel.agent.steps.intent import deterministic_intent
from gdelt_intel.retrieval.exact import extract_identifiers

_CACHE_ENTITY_DICT: tuple[str, ...] = (
    "nato",
    "opec",
    "un",
    "eu",
    "imf",
    "wto",
    "ofac",
    "gdelt",
    "parliament",
    "navy",
)


def build_deterministic_cache_intent(
    question: str,
    *,
    history_summary: dict[str, Any] | None = None,
    recent_turns: list[dict[str, str]] | None = None,
    reference_date: dt.date | None = None,
) -> dict[str, Any]:
    """Build deterministic partition key intent BEFORE LLM `parse_intent` (audit N8)."""
    det = deterministic_intent(
        question,
        history_summary=history_summary,
        recent_turns=recent_turns,
        reference_date=reference_date,
    )
    low = f" {question.lower()} "
    entities = [e.lower() for e in _extract_entities(question)]
    for term in _CACHE_ENTITY_DICT:
        if f" {term} " in low and term not in entities:
            entities.append(term)
    # Two questions that differ only in a number ask for different things, yet look almost the same
    # to the similarity check. Every number is therefore part of the key, not of the comparison.
    numbers = [i.lower() for i in extract_identifiers(question)]
    numbers += re.findall(r"(?<![\w-])\d[\d.,-]*\d|(?<![\w-])\d(?![\w-])", question)
    payload = det.model_dump(mode="json")
    payload["entities"] = sorted(set(entities))[:10] + sorted(set(numbers))
    return payload


async def cache_lookup_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Check the partition-isolated semantic cache BEFORE `parse_intent` LLM calls (S7)."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="cache_lookup")
    flags = dict(state.get("flags") or {})

    if state.get("abstained"):
        flags["cache_hit"] = False
        flags["cache_outcome"] = "bypass_abstained"
        await emit(deps, "STEP_FINISHED", stepName="cache_lookup")
        return {"flags": flags}

    if deps.own_document is not None:
        # The answer may rest on it, so nobody else may get this one, nor this person a stored one.
        flags["cache_hit"] = False
        flags["cache_outcome"] = "bypass_own_document"
        await emit(deps, "STEP_FINISHED", stepName="cache_lookup")
        return {"flags": flags}

    if deps.semantic_cache is None or deps.pools is None:
        flags["cache_hit"] = False
        flags["cache_outcome"] = "disabled"
        await emit(deps, "STEP_FINISHED", stepName="cache_lookup")
        return {"flags": flags}

    cache_intent = build_deterministic_cache_intent(
        str(state.get("question", "")),
        history_summary=state.get("history_summary") or {},
        recent_turns=list(state.get("recent_turns") or []),
        reference_date=effective_ref_date(deps),
    )
    deps.cache_key_intent = cache_intent

    lookup_res = await deps.semantic_cache.lookup(
        question=str(state.get("question", "")),
        intent=cache_intent,
        auth_ctx=deps.auth_ctx,
        pools=deps.pools,
    )
    flags["cache_outcome"] = lookup_res.outcome
    if lookup_res.hit and lookup_res.entry is not None:
        flags["cache_hit"] = True
        flags["cache_similarity"] = lookup_res.similarity
        flags["cache_partition"] = lookup_res.partition_key
        await emit(deps, "STEP_FINISHED", stepName="cache_lookup")
        return {
            "intent": cache_intent,
            "answer": dict(lookup_res.entry.answer),
            "retrieved": list(lookup_res.entry.retrieved),
            "abstained": False,
            "abstain_reason": "",
            "data_as_of": lookup_res.entry.data_as_of,
            "flags": flags,
        }

    flags["cache_hit"] = False
    await emit(deps, "STEP_FINISHED", stepName="cache_lookup")
    return {"flags": flags}


def route_after_cache(state: AgentState) -> Literal["refuse", "cache_hit", "cache_miss"]:
    """Route abstained requests to refuse, hits straight to finalize, and misses to parse_intent."""
    if state.get("abstained"):
        return "refuse"
    flags = state.get("flags") or {}
    if flags.get("cache_hit"):
        return "cache_hit"
    return "cache_miss"

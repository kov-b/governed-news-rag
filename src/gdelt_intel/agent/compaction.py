"""Conversation thread compaction preserving explicit filters and last turns."""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from gdelt_intel.agent.checkpoint import highest_evidence_role
from gdelt_intel.clock import Clock, SystemClock
from gdelt_intel.llm.base import LLMClient
from gdelt_intel.retrieval.query_parser import parse_query_filters

_ENTITY_RE = re.compile(r"\b[A-Z][A-Za-z0-9_-]{2,}(?:\s+[A-Z][A-Za-z0-9_-]{2,})*\b")
_STOP_ENTITIES = frozenset(
    {
        "What",
        "Which",
        "When",
        "Where",
        "How",
        "Why",
        "Who",
        "Could",
        "Please",
        "Show",
        "List",
        "Compare",
        "Only",
        "And",
        "The",
        "December",
        "January",
        "February",
    }
)


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimator (`~1.35x` words or `len/4`)."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(len(stripped) // 4, int(len(stripped.split()) * 1.35))


def _extract_entities(text: str) -> list[str]:
    found: list[str] = []
    for match in _ENTITY_RE.findall(text):
        cleaned = match.strip()
        if cleaned in _STOP_ENTITIES or cleaned in found:
            continue
        found.append(cleaned)
    return found


async def maybe_compact_thread(
    turns: list[dict[str, Any]],
    *,
    max_tokens: int = 1500,
    keep_recent: int = 2,
    llm_client: LLMClient | None = None,
    reference_date: dt.date | None = None,
    clock: Clock | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], bool]:
    """Compact older turns above `max_tokens` into structured memory while preserving filters.

    Returns `(history_summary, recent_turns, compacted)`. Keeps the last `keep_recent` turns
    verbatim and preserves resolved `countries`, `date_window`, `entities`, and `open_questions`.
    """
    total_tokens = sum(estimate_tokens(str(t.get("content", ""))) for t in turns)
    if total_tokens <= max_tokens or len(turns) <= keep_recent:
        return {}, list(turns), False

    resolved_ref = (
        reference_date
        if reference_date is not None
        else (clock.today() if clock is not None else SystemClock().today())
    )
    older = turns[:-keep_recent]
    recent = list(turns[-keep_recent:])

    countries: list[str] = []
    entities: list[str] = []
    open_questions: list[str] = []
    date_froms: list[dt.date] = []
    date_tos: list[dt.date] = []
    bullet_lines: list[str] = []
    compacted_roles: list[str] = []
    compacted_cids: list[str] = []

    for turn in older:
        content = str(turn.get("content", "")).strip()
        role = str(turn.get("role", "user"))
        ev_role = str(turn.get("max_evidence_role") or turn.get("role_at_time") or "public")
        compacted_roles.append(ev_role)
        for raw_cid in turn.get("cited_chunk_ids") or []:
            cid_s = str(raw_cid)
            if cid_s and cid_s not in compacted_cids:
                compacted_cids.append(cid_s)
        # Only what the person asked. An answer repeats what stands in documents, and this summary
        # goes into the plan of the next search (S5).
        if not content or role != "user":
            continue
        parsed = parse_query_filters(content, reference_date=resolved_ref)
        for cc in parsed.countries:
            if cc not in countries:
                countries.append(cc)
        if parsed.date_from is not None:
            date_froms.append(parsed.date_from)
        if parsed.date_to is not None:
            date_tos.append(parsed.date_to)
        for ent in _extract_entities(content):
            if ent not in entities:
                entities.append(ent)
        if "?" in content:
            open_questions.append(content[:240])
        bullet_lines.append(f"{role}: {content[:180]}")

    date_window: dict[str, str | None] = {
        "from": min(date_froms).isoformat() if date_froms else None,
        "to": max(date_tos).isoformat() if date_tos else None,
    }
    deterministic_summary = " | ".join(bullet_lines[:6])[:600]
    summary_text = deterministic_summary

    if llm_client is not None and older:
        prompt = (
            "Summarize these earlier conversation turns concisely in <= 60 words preserving "
            "all dates, countries, and key entities:\n" + "\n".join(bullet_lines[:10])
        )
        try:
            llm_summary, _ = await llm_client.generate_text(
                prompt=prompt,
                temperature=0.0,
                max_output_tokens=120,
            )
            if llm_summary.strip():
                summary_text = llm_summary.strip()[:600]
        except Exception:
            summary_text = deterministic_summary

    summary_payload: dict[str, Any] = {
        "entities": entities[:20],
        "countries": sorted(countries),
        "date_window": date_window,
        "open_questions": open_questions[-5:],
        "summary": summary_text,
        "compacted_turns": len(older),
        "max_evidence_role": highest_evidence_role(compacted_roles),
        "cited_chunk_ids": compacted_cids,
    }
    return summary_payload, recent, True

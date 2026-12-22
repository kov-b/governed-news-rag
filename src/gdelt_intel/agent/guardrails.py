"""Deterministic citation verifier and ACL guardrail (`verify_citations`, §P5.2, S13)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from gdelt_intel.agent.state import CitationResponse, CitedSentence, TimelineEntry
from gdelt_intel.auth.context import RequestAuthContext, allowed_roles

# Documented GDELT UTC rollover rule: article publish date (`SQLDATE`) may trail or lead the
# narrative event date by ±1 UTC day; verified timeline entries allow `±max_date_lag_days`.
GDELT_TIMELINE_LAG_DAYS_DEFAULT = 1


@dataclass
class VerifiedCitationResult:
    """Verified citation output plus dropped/rejected telemetry."""

    sentences: list[CitedSentence]
    citations: list[dict[str, Any]]
    rendered_text: str
    abstained: bool
    abstain_reason: str
    timeline_entries: list[TimelineEntry] = field(default_factory=list)
    dropped_sentence_count: int = 0
    dropped_timeline_entries: int = 0
    rejected_source_ids: list[str] = field(default_factory=list)


def is_chunk_authorized(meta: dict[str, Any], auth_ctx: RequestAuthContext) -> bool:
    """Verify tenant and hierarchical role authorization for a single retrieved chunk."""
    tenant_id = str(meta.get("tenant_id", ""))
    access_role = str(meta.get("access_role", ""))
    if tenant_id not in {auth_ctx.tenant_id, "global_public"}:
        return False
    return access_role in set(allowed_roles(auth_ctx.role))


def _parse_iso_date(raw: Any) -> dt.date | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()[:10]
    if len(cleaned) != 10:
        return None
    try:
        return dt.date.fromisoformat(cleaned)
    except ValueError:
        return None


def _is_date_verified_source(
    entry_date: dt.date,
    meta: dict[str, Any],
    *,
    max_date_lag_days: int,
) -> bool:
    """Verify a timeline entry's claimed date matches its source chunk within ±lag days."""
    if str(meta.get("source_type", "")) == "gdelt_metrics":
        for raw_d in meta.get("metric_dates") or []:
            parsed_d = _parse_iso_date(raw_d)
            if parsed_d is not None and abs((entry_date - parsed_d).days) <= max_date_lag_days:
                return True
        return False

    chunk_date = _parse_iso_date(meta.get("event_date"))
    if chunk_date is None:
        return False
    return abs((entry_date - chunk_date).days) <= max_date_lag_days


def _build_citations_metadata(
    ordered_ids: list[str],
    authorized_by_id: dict[str, dict[str, Any]],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    num_by_id = {sid: idx + 1 for idx, sid in enumerate(ordered_ids)}
    citations_meta: list[dict[str, Any]] = []
    for sid in ordered_ids:
        meta = authorized_by_id[sid]
        citations_meta.append(
            {
                "index": num_by_id[sid],
                "chunk_id": sid,
                "doc_id": str(meta.get("doc_id", "")),
                "title": str(meta.get("title", "")),
                "event_date": meta.get("event_date"),
                "country": meta.get("country"),
                "source_type": str(meta.get("source_type", "")),
                "source_uri": str(meta.get("source_uri", "")),
            }
        )
    return num_by_id, citations_meta


def _verify_timeline_citations(
    entries: list[TimelineEntry],
    authorized_by_id: dict[str, dict[str, Any]],
    *,
    max_drop_ratio: float,
    max_date_lag_days: int,
) -> VerifiedCitationResult:
    kept_pairs: list[tuple[str, int, TimelineEntry]] = []
    dropped = 0
    rejected_ids: list[str] = []

    for idx, entry in enumerate(entries):
        text = entry.text.strip()
        entry_date = _parse_iso_date(entry.date)
        if not text or entry_date is None:
            dropped += 1
            continue
        valid_ids: list[str] = []
        for raw_id in entry.source_ids:
            sid = raw_id.strip()
            if sid in authorized_by_id and _is_date_verified_source(
                entry_date,
                authorized_by_id[sid],
                max_date_lag_days=max_date_lag_days,
            ):
                if sid not in valid_ids:
                    valid_ids.append(sid)
            elif sid and sid not in rejected_ids:
                rejected_ids.append(sid)
        if not valid_ids:
            dropped += 1
            continue
        norm_entry = TimelineEntry(date=entry_date.isoformat(), text=text, source_ids=valid_ids)
        kept_pairs.append((norm_entry.date, idx, norm_entry))

    total = len(entries)
    if total == 0 or not kept_pairs or (dropped / total) > max_drop_ratio:
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text=(
                "I cannot construct a verified chronological timeline from authorized sources "
                "within the requested window."
            ),
            abstained=True,
            abstain_reason="insufficient_timeline_citations",
            dropped_timeline_entries=dropped,
            rejected_source_ids=rejected_ids,
        )

    kept_pairs.sort(key=lambda item: (item[0], item[1]))
    sorted_entries = [pair[2] for pair in kept_pairs]

    ordered_ids: list[str] = []
    for entry in sorted_entries:
        for sid in entry.source_ids:
            if sid not in ordered_ids:
                ordered_ids.append(sid)

    num_by_id, citations_meta = _build_citations_metadata(ordered_ids, authorized_by_id)
    sentences: list[CitedSentence] = []
    rendered_lines: list[str] = []
    for entry in sorted_entries:
        tags = "".join(f"[{num_by_id[sid]}]" for sid in entry.source_ids)
        sentences.append(
            CitedSentence(text=f"{entry.date}: {entry.text}", source_ids=entry.source_ids)
        )
        rendered_lines.append(f"- {entry.date}: {entry.text} {tags}")

    return VerifiedCitationResult(
        sentences=sentences,
        timeline_entries=sorted_entries,
        citations=citations_meta,
        rendered_text="\n".join(rendered_lines),
        abstained=False,
        abstain_reason="",
        dropped_timeline_entries=dropped,
        rejected_source_ids=rejected_ids,
    )


def verify_citations(
    response: CitationResponse,
    retrieved_meta: list[dict[str, Any]],
    auth_ctx: RequestAuthContext,
    *,
    max_drop_ratio: float = 0.30,
    task: str = "lookup",
    max_date_lag_days: int = GDELT_TIMELINE_LAG_DAYS_DEFAULT,
) -> VerifiedCitationResult:
    """Enforce deterministic ID-based citation grounding against authorized retrieved chunks.

    Every sentence must retain at least one `source_id` that exists in `retrieved_meta` and passes
    `is_chunk_authorized`. For timeline runs, every `TimelineEntry` must additionally match its
    cited chunk `event_date` within `±max_date_lag_days` and entries are sorted chronologically.
    """
    if response.abstained:
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text="I cannot answer from the available verified intelligence.",
            abstained=True,
            abstain_reason=response.abstain_reason or "insufficient_evidence",
        )

    authorized_by_id: dict[str, dict[str, Any]] = {}
    for item in retrieved_meta:
        cid = str(item.get("chunk_id", ""))
        if cid and is_chunk_authorized(item, auth_ctx):
            authorized_by_id[cid] = item

    if task == "timeline" or (not response.sentences and bool(response.timeline_entries)):
        return _verify_timeline_citations(
            list(response.timeline_entries),
            authorized_by_id,
            max_drop_ratio=max_drop_ratio,
            max_date_lag_days=max_date_lag_days,
        )

    kept: list[CitedSentence] = []
    dropped = 0
    rejected_ids: list[str] = []

    for sentence in response.sentences:
        text = sentence.text.strip()
        if not text:
            dropped += 1
            continue
        valid_ids: list[str] = []
        for raw_id in sentence.source_ids:
            sid = raw_id.strip()
            if sid in authorized_by_id:
                if sid not in valid_ids:
                    valid_ids.append(sid)
            elif sid and sid not in rejected_ids:
                rejected_ids.append(sid)
        if not valid_ids:
            dropped += 1
            continue
        kept.append(CitedSentence(text=text, source_ids=valid_ids))

    total = len(response.sentences)
    if total == 0 or not kept or (dropped / total) > max_drop_ratio:
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text=(
                "I cannot answer confidently with verified citations from authorized sources."
            ),
            abstained=True,
            abstain_reason="insufficient_citations",
            dropped_sentence_count=dropped,
            rejected_source_ids=rejected_ids,
        )

    # Number citations deterministically in order of first reference across verified sentences.
    ordered_ids: list[str] = []
    for sent in kept:
        for sid in sent.source_ids:
            if sid not in ordered_ids:
                ordered_ids.append(sid)

    num_by_id, citations_meta = _build_citations_metadata(ordered_ids, authorized_by_id)

    rendered_parts: list[str] = []
    for sent in kept:
        tags = "".join(f"[{num_by_id[sid]}]" for sid in sent.source_ids)
        rendered_parts.append(f"{sent.text} {tags}")

    return VerifiedCitationResult(
        sentences=kept,
        timeline_entries=[],
        citations=citations_meta,
        rendered_text=" ".join(rendered_parts),
        abstained=False,
        abstain_reason="",
        dropped_sentence_count=dropped,
        rejected_source_ids=rejected_ids,
    )

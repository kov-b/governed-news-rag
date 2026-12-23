"""Deterministic citation verifier and ACL guardrail (`verify_citations`, S13)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from gdelt_intel.agent.state import CitationResponse, CitedSentence, TimelineEntry
from gdelt_intel.auth.context import RequestAuthContext, allowed_roles

# Documented GDELT UTC rollover rule: article publish date (`SQLDATE`) may trail or lead the
# narrative event date by ±1 UTC day; verified timeline entries allow `±max_date_lag_days`.
GDELT_TIMELINE_LAG_DAYS_DEFAULT = 1

_REFUSAL_PREFIXES = (
    "cannot answer",
    "i cannot",
    "no information",
    "insufficient information",
    "not enough information",
)


class AbstainReason(StrEnum):
    """Typed abstention categories reported in API flags and eval results JSON."""

    NO_EVIDENCE = "no_evidence"
    BELOW_THRESHOLD = "below_threshold"
    CITATION_DROP = "citation_drop"
    LLM_DECLINED = "llm_declined"
    BUDGET = "budget"
    TOOL_ERROR = "tool_error"
    OUT_OF_SCOPE = "out_of_scope"


def classify_abstain_reason(raw_reason: str) -> AbstainReason:
    """Map an agent `abstain_reason` string deterministically to `AbstainReason`."""
    low = (raw_reason or "").lower().strip()
    if "out_of_scope" in low or low.startswith("invalid_"):
        return AbstainReason.OUT_OF_SCOPE
    if any(
        tok in low
        for tok in (
            "no_relevant_evidence",
            "empty_document_context",
            "empty_window",
            "no_authorized",
            "no_docs",
            "no_results",
        )
    ):
        return AbstainReason.NO_EVIDENCE
    if "below_threshold" in low or "evidence_below_threshold" in low:
        return AbstainReason.BELOW_THRESHOLD
    if "citation" in low:
        return AbstainReason.CITATION_DROP
    if any(tok in low for tok in ("budget", "timeout", "max_rounds", "repeated")):
        return AbstainReason.BUDGET
    if any(
        tok in low
        for tok in (
            "tool_server",
            "tool_error",
            "provider_unavailable",
            "generation_error",
            "no_llm_client",
        )
    ):
        return AbstainReason.TOOL_ERROR
    return AbstainReason.LLM_DECLINED


@dataclass
class VerifiedCitationResult:
    """Verified citation output plus dropped/rejected telemetry."""

    sentences: list[CitedSentence]
    citations: list[dict[str, Any]]
    rendered_text: str
    abstained: bool
    abstain_reason: str
    abstain_reason_type: str = ""
    citation_support_ratio: float = 1.0
    timeline_entries: list[TimelineEntry] = field(default_factory=list)
    dropped_sentence_count: int = 0
    dropped_timeline_entries: int = 0
    rejected_source_ids: list[str] = field(default_factory=list)


def is_chunk_authorized(meta: dict[str, Any], auth_ctx: RequestAuthContext) -> bool:
    """Verify tenant and hierarchical role ACL for a chunk; fail closed on missing metadata."""
    raw_tenant = meta.get("tenant_id")
    raw_role = meta.get("access_role")
    if not isinstance(raw_tenant, str) or not raw_tenant.strip():
        return False
    if not isinstance(raw_role, str) or not raw_role.strip():
        return False
    tenant_id = raw_tenant.strip()
    access_role = raw_role.strip()
    if tenant_id == "global_public":
        return access_role == "public"
    if tenant_id != auth_ctx.tenant_id:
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
                "access_role": str(meta.get("access_role", "")),
            }
        )
    return num_by_id, citations_meta


def _verify_timeline_citations(
    entries: list[TimelineEntry],
    authorized_by_id: dict[str, dict[str, Any]],
    *,
    max_drop_ratio: float,
    max_date_lag_days: int,
    drop_policy: Literal["keep_supported", "legacy_ratio"] = "keep_supported",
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
    support_ratio = round(len(kept_pairs) / max(1, total), 4) if total > 0 else 0.0
    exceeded_ratio = (
        drop_policy == "legacy_ratio" and total > 0 and (dropped / total) > max_drop_ratio
    )
    if total == 0 or not kept_pairs or exceeded_ratio:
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
            abstain_reason_type=AbstainReason.CITATION_DROP.value,
            citation_support_ratio=support_ratio,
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
        abstain_reason_type="",
        citation_support_ratio=support_ratio,
        dropped_timeline_entries=dropped,
        rejected_source_ids=rejected_ids,
    )


def _kept_answers_question(kept: list[CitedSentence], *, task: str) -> bool:
    """Deterministically verify supported sentences provide a real non-refusal answer."""
    if not kept:
        return False
    substantive: list[str] = []
    for sent in kept:
        clean = sent.text.strip()
        if len(clean) < 12:
            continue
        low = clean.lower()
        if any(low.startswith(prefix) for prefix in _REFUSAL_PREFIXES):
            continue
        substantive.append(clean)
    if not substantive:
        return False
    if task == "metrics":
        return any(any(ch.isdigit() for ch in s) or len(s) >= 20 for s in substantive)
    return True


def verify_citations(
    response: CitationResponse,
    retrieved_meta: list[dict[str, Any]],
    auth_ctx: RequestAuthContext,
    *,
    max_drop_ratio: float = 0.30,
    task: str = "lookup",
    max_date_lag_days: int = GDELT_TIMELINE_LAG_DAYS_DEFAULT,
    drop_policy: Literal["keep_supported", "legacy_ratio"] = "keep_supported",
    question: str = "",
) -> VerifiedCitationResult:
    """Enforce deterministic ID-based citation grounding against authorized retrieved chunks.

    Every sentence must retain at least one `source_id` that exists in `retrieved_meta` and passes
    `is_chunk_authorized`. For timeline runs, every `TimelineEntry` must additionally match its
    cited chunk `event_date` within `±max_date_lag_days` and entries are sorted chronologically.
    """
    del question
    if response.abstained:
        raw_r = response.abstain_reason or "insufficient_evidence"
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text="I cannot answer from the available verified intelligence.",
            abstained=True,
            abstain_reason=raw_r,
            abstain_reason_type=classify_abstain_reason(raw_r).value,
            citation_support_ratio=0.0,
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
            drop_policy=drop_policy,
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
    support_ratio = round(len(kept) / max(1, total), 4) if total > 0 else 0.0
    if drop_policy == "legacy_ratio":
        should_abstain = total == 0 or not kept or (dropped / total) > max_drop_ratio
    else:
        should_abstain = total == 0 or not kept or not _kept_answers_question(kept, task=task)
    if should_abstain:
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text=(
                "I cannot answer confidently with verified citations from authorized sources."
            ),
            abstained=True,
            abstain_reason="insufficient_citations",
            abstain_reason_type=AbstainReason.CITATION_DROP.value,
            citation_support_ratio=support_ratio,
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
        abstain_reason_type="",
        citation_support_ratio=support_ratio,
        dropped_sentence_count=dropped,
        rejected_source_ids=rejected_ids,
    )

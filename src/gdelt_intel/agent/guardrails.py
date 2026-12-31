"""Deterministic citation verifier and ACL guardrail (`verify_citations`, S13)."""

from __future__ import annotations

import datetime as dt
import itertools
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from gdelt_intel.agent import counts
from gdelt_intel.agent.language import nothing_about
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
    if "below_threshold" in low:
        return AbstainReason.BELOW_THRESHOLD
    if any(
        tok in low
        for tok in (
            "repeated",  # the same search again: there is nothing more to find, nothing is broken
            "no_relevant_evidence",
            "empty_document_context",
            "empty_window",
            "no_authorized",
            "no_docs",
            "no_results",
        )
    ):
        return AbstainReason.NO_EVIDENCE
    if "citation" in low:
        return AbstainReason.CITATION_DROP
    if any(tok in low for tok in ("budget", "timeout", "max_rounds")):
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
    moved_sources: int = 0
    unconfirmed_figures: int = 0
    invented_figures: int = 0
    #: Which ones those were. A count alone doesn't tell a slip of Claude's from one of the check's.
    refused_figures: list[str] = field(default_factory=list)


#: What can be looked up word for word: record numbers, dates, and figures of three digits or more.
#: A year alone says too little, and a small number stands in too many places. Japanese and Chinese
#: have no blanks, so with \b no figure was seen there: the letter before "960" belonged to it.
_FROM, _TO = r"(?<![A-Za-z\d_])", r"(?![A-Za-z\d_])"
_FACT = re.compile(
    rf"{_FROM}(?:[A-Z]{{3}}-\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}|\d[\d,]*\.\d+"
    rf"|(?!(?:19|20)\d\d{_TO})\d[\d,]+\d){_TO}"
)


def facts_in(text: str) -> set[str]:
    """The record numbers, dates and figures of a text."""
    return {fact.replace(",", "") for fact in _FACT.findall(text)}


def facts_held(meta: Mapping[str, Any], text: str) -> set[str]:
    """The facts a reader finds in a passage: in its title, its date or its words."""
    return facts_in(f"{meta.get('title', '')} {meta.get('event_date') or ''} {text}")


def point_at_the_right_part(
    sentence: str,
    source_ids: list[str],
    passages: Mapping[str, Mapping[str, Any]],
    texts: Mapping[str, str],
) -> list[str]:
    """Claude names the right document, but now and then the wrong part of it.

    Another AI that went through saved answers found five faulty ones from this app. In all five the
    figure stood in another part of the same document, which Claude had been given as well. The
    sentence stays as it is. Only the pointer moves, within a document that was named already, and
    only for a fact that the named parts don't hold.
    """
    claimed = facts_in(sentence)
    held = {sid: claimed & facts_held(m, texts.get(sid, "")) for sid, m in passages.items()}
    ids = list(source_ids)
    for fact in sorted(claimed):
        if any(fact in held[sid] for sid in ids):
            continue
        named = {passages[sid].get("doc_id") for sid in ids}
        others = [
            sid
            for sid, meta in passages.items()
            if sid not in ids and meta.get("doc_id") in named and fact in held[sid]
        ]
        if not others:
            continue
        best = max(others, key=lambda sid: len(held[sid]))
        # It takes the place of a part that adds nothing to it. Any other part stays beside it.
        spare = [
            sid
            for sid in ids
            if passages[sid].get("doc_id") == passages[best].get("doc_id")
            and held[sid] <= held[best]
        ]
        if spare:
            ids[ids.index(spare[0])] = best
            ids = [sid for sid in ids if sid not in spare]
        else:
            ids.append(best)
    return ids


_DENIES = re.compile(
    r"\b(?:not?|nor|never|none|nothing|without|instead|rather|cannot|unconfirmed)\b|n't\b",
    re.IGNORECASE,
)


_PERIOD = re.compile(
    r"\b(\d{4}-\d{2}-\d{2})\s*(?:and|to|through|until|till|[-\u2013/])\s*(\d{4}-\d{2}-\d{2})\b",
    re.IGNORECASE,
)


def without_the_asked_period(
    sentence: str, question: str, sources: Sequence[Mapping[str, Any]]
) -> str:
    """The sentence without "between 25 and 27 November", where the question asked for just that.

    Then it says when was looked, which no source has to confirm. Only for news events, and only if
    each of them is from within: of a company rule the same words would be a claim.
    """
    asked = set(_PERIOD.findall(question))

    def said_when(match: re.Match[str]) -> str:
        start, end = match.groups()
        inside = bool(sources) and all(
            source.get("source_type") == "gdelt_event"
            and start <= str(source.get("event_date") or "") <= end
            for source in sources
        )
        return " " if (start, end) in asked and inside else match.group(0)

    return _PERIOD.sub(said_when, sentence)


def takes_it_from_the_question(
    sentence: str,
    question: str,
    passages: Mapping[str, Mapping[str, Any]],
    texts: Mapping[str, str],
) -> bool:
    """Whether a sentence states a figure that stands in the question and in no passage.

    Asked why a limit "rose from 150 to 187 hours", Claude confirmed the 150, with a source that
    says nothing of the kind. A sentence that denies the figure is right, and stays.
    """
    only_asked = facts_in(sentence) & facts_in(question)
    for sid, meta in passages.items():
        if not _is_a_table(meta, texts.get(sid, "")):
            only_asked -= facts_held(meta, texts.get(sid, ""))
    if only_asked:
        only_asked -= _from_the_counts(sentence, passages, texts)
    return bool(only_asked) and not _DENIES.search(sentence)


#: A figure of one or two digits, where a unit says that it is one: "42 hours", "7%", "15 minutes".
_SMALL = re.compile(
    r"(?<![\w.,:-])(\d{1,2})(?:\s*(?:%|percent\b)|[\s-](?:hours?|days?|weeks?|months?|years?|minutes?"
    r"|tonnes?|tons?|containers?|people|deaths?|million|billion|thousand|times)\b)",
    re.IGNORECASE,
)


def _is_a_table(meta: Mapping[str, Any], text: str) -> bool:
    return meta.get("source_type") == "gdelt_metrics" and counts.read(text) is not None


def _from_the_counts(
    sentence: str, passages: Mapping[str, Mapping[str, Any]], texts: Mapping[str, str]
) -> set[str]:
    """The figures that the count tool returned for what this sentence names, and its dates."""
    held = [
        texts.get(sid, "")
        for sid, meta in passages.items()
        if meta.get("source_type") == "gdelt_metrics"
    ]
    dates = {day for text in held for day in _ISO_DAY.findall(text)}
    tables = [table for table in map(counts.read, held) if table is not None]
    return dates | counts.backed(sentence, tables)


def _claimed(sentence: str) -> str:
    """The sentence without the parts that deny something: "and I found no limit of 999 hours"."""
    parts = re.split(r"[,;:](?!\d)|\s(?:but|although|while)\s", sentence)
    return " , ".join(part for part in parts if not _DENIES.search(part))


def states_what_nobody_says(
    sentence: str,
    question: str,
    passages: Mapping[str, Mapping[str, Any]],
    texts: Mapping[str, str],
) -> bool:
    """Whether a sentence has a record number, a date or a figure that stands nowhere."""
    return bool(what_nobody_says(sentence, question, passages, texts))


def what_nobody_says(
    sentence: str,
    question: str,
    passages: Mapping[str, Mapping[str, Any]],
    texts: Mapping[str, str],
) -> set[str]:
    """The record numbers, dates and figures of a sentence that stand nowhere.

    In 591 saved answers there was one: Claude had dated an event to 2025 that was from 2026. Counts
    belong to what the sentence names (`counts.py`). Where the words of a passage are missing, this
    says nothing.

    Not looked at: figures written as words, dates like "5 December", one or two digits without a
    unit, and the part of a sentence that denies something. `docs/AUDIT.md` says so too.
    """
    if any(sid not in texts for sid in passages):
        return set()
    known, everything = facts_in(question), question
    for sid, meta in passages.items():
        text = texts.get(sid, "")
        if _is_a_table(meta, text):
            continue
        known |= facts_held(meta, text)
        everything += f" {meta.get('title', '')} {text}"
    said = _claimed(counts.as_in_english(sentence))
    known |= _from_the_counts(said, passages, texts)
    if nowhere := facts_in(said) - known:
        return nowhere
    small = {n for n in _SMALL.findall(said) if n not in known}
    return {n for n in small if not re.search(rf"(?<!\d){n}(?!\d)", everything)}


_RECORD = re.compile(r"\b[A-Z]{3}-\d{4}\b")
_ADDS_UP = re.compile(r"\b(?:total|together|add(?:s|ed)? up|combined|sum|in all)\b", re.IGNORECASE)
#: What a figure is a figure of, one word for each. A unit that isn't here says nothing.
_UNITS = {
    "tonnes": r"tonnes?|metric tons?|tons?|t",
    "kilograms": r"kilograms?|kilos?|kg",
    "hours": r"hours?|hrs?",
    "days": r"days?",
    "weeks": r"weeks?",
    "months": r"months?",
    "minutes": r"minutes?",
    "percent": r"percent|per cent|%",
    "dollars": r"(?:US )?dollars?|USD",
    "containers": r"containers?|TEU",
}
_UNIT_AFTER = re.compile(
    r"[\s-]?(?:" + "|".join(f"(?P<{unit}>{words})" for unit, words in _UNITS.items()) + r")(?!\w)",
    re.IGNORECASE,
)


def _units_of(figure: str, text: str) -> set[str]:
    """The units that follow a figure in a text: {"tonnes"} for the 420 of "420 tonnes"."""
    plain, units = re.sub(r"(?<=\d),(?=\d)", "", text), set()
    for m in re.finditer(rf"(?<![\w.,-]){re.escape(figure)}(?![\d]|[.,]\d)", plain):
        if unit := _UNIT_AFTER.match(plain, m.end()):
            units.add(str(unit.lastgroup))
    return units


def _sums(texts: Sequence[str]) -> set[str]:
    """What one figure of each text adds up to."""
    whole = [
        {int(f) for f in facts_in(t) if f.isdigit()} | {int(n) for n in _SMALL.findall(t)}
        for t in texts
    ]
    if not 2 <= len(whole) <= 4 or math.prod(len(w) for w in whole) > 5000:
        return set()
    return {str(sum(pick)) for pick in itertools.product(*whole)}


def what_belongs_to_another(
    sentence: str,
    source_ids: Sequence[str],
    passages: Mapping[str, Mapping[str, Any]],
    texts: Mapping[str, str],
) -> set[str]:
    """The figures of a sentence that stand only with a record it doesn't speak of.

    "ACM-2048 sets 970 tonnes" was shown because ACM-2066, found beside it, does. A sentence that
    names records may have figures of their documents, and of a source it points at that is about no
    record, such as a news event. One that names none, the figures of the documents it points at.
    The unit counts as well, where both sides have one that is known here. Dates are left to
    `what_nobody_says`, and counts to `counts.py`.
    """
    if any(sid not in texts for sid in passages):
        return set()
    said = _claimed(counts.as_in_english(sentence))
    figures = {f for f in facts_in(said) if not _RECORD.fullmatch(f) and not _ISO_DAY.fullmatch(f)}
    figures |= set(_SMALL.findall(said))
    figures -= _from_the_counts(said, passages, texts)
    if not figures:
        return set()
    words = {
        sid: f"{m.get('title', '')} {texts[sid]}"
        for sid, m in passages.items()
        if not _is_a_table(m, texts[sid])
    }
    named = set(_RECORD.findall(said))
    of_the_named = {sid for sid, text in words.items() if named & set(_RECORD.findall(text))}
    cited = {sid for sid in source_ids if sid in words}
    if named and of_the_named:
        home = of_the_named | {sid for sid in cited if not _RECORD.search(words[sid])}
    else:
        home = cited
    documents = {passages[sid].get("doc_id") for sid in home}
    parts: dict[Any, str] = {}
    for sid in words:
        meta = passages[sid]
        if meta.get("doc_id") in documents:
            parts[meta.get("doc_id")] = f"{parts.get(meta.get('doc_id'), '')} {words[sid]}"
    held = " ".join(parts.values())
    known = facts_in(held) | set(re.findall(r"(?<![\w.,-])\d{1,2}(?![\w]|[.,]\d)", held))
    if _ADDS_UP.search(said):
        figures -= _sums(list(parts.values()))
    wrong = figures - known
    for figure in figures & known:
        here, there = _units_of(figure, said), _units_of(figure, held)
        if here and there and not here & there:
            wrong.add(figure)
    return wrong


def what_is_missing(
    missing: str | None,
    question: str,
    passages: Mapping[str, Mapping[str, Any]],
    texts: Mapping[str, str],
) -> str:
    """What Claude says it didn't find. It has no source, so it may not bring in anything new."""
    text = (missing or "").strip()
    known = facts_in(question)
    for sid, meta in passages.items():
        known |= facts_held(meta, texts.get(sid, ""))
    if not text or len(text) > 300 or not denies(text) or facts_in(text) - known:
        return ""
    return text


#: "Ich habe nichts dazu gefunden" was taken out, because it doesn't deny anything in English.
_DENIES_ELSEWHERE = re.compile(
    r"\b(?:nichts|nicht|kein\w*|rien|aucun\w*|pas|nada|ning\w+n\w*|niente|nulla|nessun\w*|non"
    r"|n[ãa]o|nenhum\w*|geen|niets|inte|ingen\w*|nie|nic|brak)\b",
    re.IGNORECASE,
)


def denies(text: str) -> bool:
    """Whether a sentence says that something isn't there, in one of the languages we know."""
    return bool(_DENIES.search(text) or _DENIES_ELSEWHERE.search(text))


def _parts_not_found(response: CitationResponse, missing: str, typed: str) -> str:
    """The parts of a question that nothing was found on, where Claude's own words leave one out.

    A visitor asked for six subjects and got one, without a word about the other five. The names of
    the parts have no source, so each needs a word of the question in it, and no figure of its own.
    """
    asked = set(re.findall(r"[^\W\d_]{4,}", typed.lower()))
    unnamed = []
    for part in response.parts:
        words = set(re.findall(r"[^\W\d_]{4,}", part.asked.lower()))
        of_the_question = words & asked and not facts_in(part.asked) - facts_in(typed)
        if not part.found and of_the_question and not any(w in missing.lower() for w in words):
            unnamed.append(part.asked.strip(" .?"))
    if not unnamed or len(unnamed) == len(response.parts):
        return missing
    return f"{missing} {nothing_about(unnamed, typed)}".strip()


def is_about_something_else(sentence: str) -> bool:
    """ "Amazon withdrew its application. This is about Amazon, not Acme Corp." Claude says itself
    that nobody asked for it, and a visitor got two such stories in place of "nothing"."""
    return bool(re.search(r"\b(?:this|it|that) is about\b[^.]{2,80}\bnot\b", sentence, re.I))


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


_ISO_DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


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
    newest_first: bool = False,
    missing: str = "",
    question: str = "",
    texts: Mapping[str, str] | None = None,
) -> VerifiedCitationResult:
    kept_pairs: list[tuple[str, int, TimelineEntry]] = []
    dropped = invented = 0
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
        if texts is not None and (
            # the days somebody asked about may be named in an entry, and stand in no source
            takes_it_from_the_question(_ISO_DAY.sub("", text), question, authorized_by_id, texts)
            or states_what_nobody_says(text, question, authorized_by_id, texts)
        ):
            invented += 1
            dropped += 1
            continue
        norm_entry = TimelineEntry(date=entry_date.isoformat(), text=text, source_ids=valid_ids)
        kept_pairs.append((norm_entry.date, idx, norm_entry))

    total = len(entries)
    support_ratio = round(len(kept_pairs) / max(1, total), 4) if total > 0 else 0.0
    exceeded_ratio = (
        drop_policy == "legacy_ratio" and total > 0 and (dropped / total) > max_drop_ratio
    )
    if not kept_pairs and missing:
        return _nothing_but_that(missing)
    if total == 0 or not kept_pairs or exceeded_ratio:
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text=_UNSOURCED,
            abstained=True,
            abstain_reason="insufficient_timeline_citations",
            abstain_reason_type=AbstainReason.CITATION_DROP.value,
            citation_support_ratio=support_ratio,
            dropped_timeline_entries=dropped,
            rejected_source_ids=rejected_ids,
        )

    kept_pairs.sort(key=lambda item: item[1])
    kept_pairs.sort(key=lambda item: item[0], reverse=newest_first)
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
        rendered_text="\n".join(rendered_lines) + (f"\n\n{missing}" if missing else ""),
        abstained=False,
        abstain_reason="",
        abstain_reason_type="",
        citation_support_ratio=support_ratio,
        dropped_timeline_entries=dropped,
        rejected_source_ids=rejected_ids,
        invented_figures=invented,
    )


DECLINE = "I can't answer this from the documents and events you have access to."
_UNSOURCED = (
    f"{DECLINE} An answer was written, but none of it had a source that could be checked, so it "
    "isn't shown."
)


def _nothing_but_that(missing: str) -> VerifiedCitationResult:
    """Claude found nothing and said so. That is a reason, not an answer without sources."""
    return VerifiedCitationResult(
        sentences=[],
        citations=[],
        rendered_text=f"{DECLINE} {missing}",
        abstained=True,
        abstain_reason=missing,
        abstain_reason_type=AbstainReason.LLM_DECLINED.value,
        citation_support_ratio=0.0,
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
    texts: Mapping[str, str] | None = None,
    newest_first: bool = False,
    typed: str = "",
) -> VerifiedCitationResult:
    """Enforce deterministic ID-based citation grounding against authorized retrieved chunks.

    Every sentence must retain at least one `source_id` that exists in `retrieved_meta` and passes
    `is_chunk_authorized`. For timeline runs, every `TimelineEntry` must additionally match its
    cited chunk `event_date` within `±max_date_lag_days` and entries are sorted chronologically.
    With `texts`, what the passages say, a sentence's figures must stand in the parts it names, or
    the pointer moves to the part that has them. A figure that only the question names goes, with
    its sentence, and so does one that stands nowhere at all.
    """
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

    missing = what_is_missing(response.missing, question, authorized_by_id, texts or {})
    missing = _parts_not_found(response, missing, typed or question)
    sentences = [s for s in response.sentences if not is_about_something_else(s.text)]
    entries = [e for e in response.timeline_entries if not is_about_something_else(e.text)]
    if not (sentences or entries) and (response.sentences or response.timeline_entries):
        return _nothing_but_that(missing or "I found nothing about that.")
    response = response.model_copy(update={"sentences": sentences, "timeline_entries": entries})
    if task == "timeline" or (not response.sentences and bool(response.timeline_entries)):
        return _verify_timeline_citations(
            list(response.timeline_entries),
            authorized_by_id,
            max_drop_ratio=max_drop_ratio,
            max_date_lag_days=max_date_lag_days,
            drop_policy=drop_policy,
            newest_first=newest_first,
            missing=missing,
            question=question,
            texts=texts,
        )

    kept: list[CitedSentence] = []
    dropped = 0
    moved = 0
    unconfirmed = 0
    invented = 0
    refused: set[str] = set()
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
        if texts is not None:
            claim = without_the_asked_period(
                text, question, [authorized_by_id[sid] for sid in valid_ids]
            )
            if takes_it_from_the_question(claim, question, authorized_by_id, texts):
                unconfirmed += 1
                dropped += 1
                continue
            nowhere = what_nobody_says(text, question, authorized_by_id, texts)
            if nowhere and _ADDS_UP.search(text):
                nowhere -= _sums([texts.get(sid, "") for sid in valid_ids])
            nowhere |= what_belongs_to_another(text, valid_ids, authorized_by_id, texts)
            if nowhere:
                invented += 1
                dropped += 1
                refused |= nowhere
                continue
            right_ids = point_at_the_right_part(text, valid_ids, authorized_by_id, texts)
            moved += right_ids != valid_ids
            valid_ids = right_ids
        kept.append(CitedSentence(text=text, source_ids=valid_ids))

    total = len(response.sentences)
    support_ratio = round(len(kept) / max(1, total), 4) if total > 0 else 0.0
    if drop_policy == "legacy_ratio":
        should_abstain = total == 0 or not kept or (dropped / total) > max_drop_ratio
    else:
        should_abstain = total == 0 or not kept or not _kept_answers_question(kept, task=task)
    if not kept and missing and not unconfirmed:
        return _nothing_but_that(missing)
    if should_abstain:
        return VerifiedCitationResult(
            sentences=[],
            timeline_entries=[],
            citations=[],
            rendered_text=_UNSOURCED
            if not unconfirmed
            else f"{DECLINE} Your question names a figure or a date that nothing I found confirms.",
            abstained=True,
            abstain_reason="insufficient_citations",
            abstain_reason_type=AbstainReason.CITATION_DROP.value,
            citation_support_ratio=support_ratio,
            dropped_sentence_count=dropped,
            rejected_source_ids=rejected_ids,
            unconfirmed_figures=unconfirmed,
            invented_figures=invented,
            refused_figures=sorted(refused),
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
        rendered_text=" ".join(rendered_parts) + (f"\n\n{missing}" if missing else ""),
        abstained=False,
        abstain_reason="",
        abstain_reason_type="",
        citation_support_ratio=support_ratio,
        dropped_sentence_count=dropped,
        rejected_source_ids=rejected_ids,
        moved_sources=moved,
        unconfirmed_figures=unconfirmed,
        invented_figures=invented,
        refused_figures=sorted(refused),
    )

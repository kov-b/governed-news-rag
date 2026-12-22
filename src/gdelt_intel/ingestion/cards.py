"""Significance filtering, two-stage dedup, stratification, and deterministic event cards."""

from __future__ import annotations

import hashlib
from collections import defaultdict, deque
from dataclasses import dataclass
from urllib.parse import urlparse

from gdelt_intel.ingestion.parsers import ParsedEvent
from gdelt_intel.ingestion.reference import ReferenceTables

RENDER_VERSION = "card_v1"


@dataclass(frozen=True, slots=True)
class SelectionStats:
    """Funnel counts produced by significance filtering, dedup, and stratification."""

    raw_rows: int
    after_significance: int
    after_event_id_dedup: int
    after_content_dedup: int
    selected: int


@dataclass(frozen=True, slots=True)
class RenderedEventCard:
    """Deterministic text representation and metadata for a single GDELT event."""

    event: ParsedEvent
    title: str
    text: str
    content_sha256: str
    untrusted_text: bool
    render_version: str = RENDER_VERSION


def filter_significant(events: list[ParsedEvent], *, min_num_sources: int = 2) -> list[ParsedEvent]:
    """Keep root events meeting the minimum independent-source threshold."""
    return [e for e in events if e.is_root_event and e.num_sources >= min_num_sources]


def _content_dedup_key(event: ParsedEvent) -> str:
    norm = "|".join(
        [
            event.source_url.strip().lower(),
            event.root_code.strip(),
            (event.actor1_code or "").strip().upper(),
            (event.actor2_code or "").strip().upper(),
            (event.action_geo_feature_id or "").strip().upper(),
        ]
    )
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def deduplicate_events(
    events: list[ParsedEvent],
) -> tuple[list[ParsedEvent], int, int]:
    """Deduplicate by (a) GLOBALEVENTID and (b) normalized content key keeping max NumMentions."""
    by_event_id: dict[int, ParsedEvent] = {}
    for ev in events:
        prev = by_event_id.get(ev.event_id)
        if prev is None or (ev.num_mentions, ev.num_sources) > (
            prev.num_mentions,
            prev.num_sources,
        ):
            by_event_id[ev.event_id] = ev
    after_event_id = len(by_event_id)

    by_content: dict[str, ParsedEvent] = {}
    for ev in by_event_id.values():
        ckey = _content_dedup_key(ev)
        prev = by_content.get(ckey)
        if prev is None or (ev.num_mentions, ev.event_id) > (
            prev.num_mentions,
            prev.event_id,
        ):
            by_content[ckey] = ev
    deduped = sorted(by_content.values(), key=lambda e: (-e.num_mentions, e.event_id))
    return deduped, after_event_id, len(deduped)


def stratify_by_country(events: list[ParsedEvent], *, max_events: int) -> list[ParsedEvent]:
    """Round-robin pick across `action_country_iso2` buckets so one country cannot dominate."""
    if max_events <= 0 or not events:
        return []
    buckets: dict[str, deque[ParsedEvent]] = defaultdict(deque)
    ordered = sorted(events, key=lambda e: (-e.num_mentions, e.event_id))
    for ev in ordered:
        buckets[ev.action_country_iso2 or "ZZ"].append(ev)

    # Order country buckets deterministically by highest-mention event first
    bucket_keys = sorted(
        buckets.keys(),
        key=lambda k: (-buckets[k][0].num_mentions, k),
    )
    selected: list[ParsedEvent] = []
    while len(selected) < max_events:
        progressed = False
        for key in bucket_keys:
            q = buckets[key]
            if q:
                selected.append(q.popleft())
                progressed = True
                if len(selected) >= max_events:
                    break
        if not progressed:
            break
    return selected


def select_events(
    events: list[ParsedEvent],
    *,
    min_num_sources: int,
    max_events: int,
) -> tuple[list[ParsedEvent], SelectionStats]:
    """Run significance filter, two-stage dedup, and country-stratified selection."""
    significant = filter_significant(events, min_num_sources=min_num_sources)
    deduped, after_id, after_content = deduplicate_events(significant)
    selected = stratify_by_country(deduped, max_events=max_events)
    stats = SelectionStats(
        raw_rows=len(events),
        after_significance=len(significant),
        after_event_id_dedup=after_id,
        after_content_dedup=after_content,
        selected=len(selected),
    )
    return selected, stats


def _format_actor(name: str | None, code: str | None) -> str | None:
    if name and code:
        return f"{name} ({code})"
    if name:
        return name
    if code:
        return code
    return None


def _source_domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host or "unknown-source"


def render_event_card(
    event: ParsedEvent,
    refs: ReferenceTables,
    *,
    page_title: str | None = None,
) -> RenderedEventCard:
    """Render a deterministic plain-text event card per §S3.1 without `None` placeholders."""
    date_str = event.event_date.isoformat()
    actor1 = _format_actor(event.actor1_name, event.actor1_code)
    actor2 = _format_actor(event.actor2_name, event.actor2_code)
    event_desc = refs.cameo_description(event.event_code) or f"Event {event.event_code}"
    root_desc = refs.root_description(event.root_code) or f"Root {event.root_code}"
    quad_name = refs.quad_class_name(event.quad_class) or f"QuadClass {event.quad_class}"

    if actor1 and actor2:
        actors_phrase = f"{actor1} and {actor2} were involved in"
    elif actor1:
        actors_phrase = f"{actor1} was involved in"
    elif actor2:
        actors_phrase = f"{actor2} was targeted in"
    else:
        actors_phrase = "An event occurred involving"

    location_parts: list[str] = []
    if event.action_geo_name:
        location_parts.append(event.action_geo_name)
    elif event.action_country_iso2:
        country_name = refs.country_name(event.action_country_iso2) or event.action_country_iso2
        location_parts.append(country_name)
    location_suffix = f" in {location_parts[0]}" if location_parts else ""

    line1 = (
        f'On {date_str}, {actors_phrase} "{event_desc}" '
        f"(CAMEO {event.event_code}){location_suffix}."
    )

    meta_parts = [f"Category: {root_desc}", f"Quad class: {quad_name}"]
    if event.goldstein is not None:
        meta_parts.append(f"Goldstein {event.goldstein:.1f}")
    if event.avg_tone is not None:
        meta_parts.append(f"Average tone {event.avg_tone:.2f}")
    line2 = " \u00b7 ".join(meta_parts) + "."

    cov_parts = [
        f"Coverage: {event.num_sources} sources, {event.num_articles} articles, "
        f"{event.num_mentions} mentions."
    ]
    cleaned_title = page_title.strip() if page_title else ""
    if cleaned_title:
        cov_parts.append(f'Headline: "{cleaned_title}".')
    line3 = " ".join(cov_parts)

    domain = _source_domain(event.source_url)
    seen_utc = event.date_added.strftime("%Y-%m-%dT%H:%M:%SZ")
    line4 = f"Source: {domain} \u00b7 first seen {seen_utc} \u00b7 GDELT event {event.event_id}."

    text = "\n".join([line1, line2, line3, line4])
    title = (
        cleaned_title
        if cleaned_title
        else f"{date_str}: {event_desc}" + (f" ({location_parts[0]})" if location_parts else "")
    )
    content_sha = hashlib.sha256(f"{RENDER_VERSION}\n{text}".encode()).hexdigest()
    untrusted = bool(cleaned_title or event.actor1_name or event.actor2_name)
    return RenderedEventCard(
        event=event,
        title=title[:200],
        text=text,
        content_sha256=content_sha,
        untrusted_text=untrusted,
        render_version=RENDER_VERSION,
    )

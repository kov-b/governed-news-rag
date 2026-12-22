"""Unit tests for significance filtering, deduplication, stratification, and event cards."""

from __future__ import annotations

import datetime as dt

import pytest

from gdelt_intel.ingestion.cards import render_event_card, select_events
from gdelt_intel.ingestion.parsers import ParsedEvent
from gdelt_intel.ingestion.reference import load_reference_tables


def _make_event(
    *,
    event_id: int = 1001,
    is_root: bool = True,
    num_sources: int = 3,
    num_mentions: int = 10,
    country_iso2: str | None = "DE",
    actor1_name: str | None = "HAMBURG PORT UNION",
    actor2_name: str | None = "GERMAN GOVERNMENT",
    geo_name: str | None = "Hamburg, Germany",
    source_url: str = "https://www.reuters.example.com/world/hamburg-port",
) -> ParsedEvent:
    return ParsedEvent(
        event_id=event_id,
        event_date=dt.date(2026, 12, 9),
        date_added=dt.datetime(2026, 12, 9, 3, 30, tzinfo=dt.UTC),
        actor1_code="LAB" if actor1_name else None,
        actor1_name=actor1_name,
        actor1_country_iso2="DE" if actor1_name else None,
        actor2_code="GOV" if actor2_name else None,
        actor2_name=actor2_name,
        actor2_country_iso2="DE" if actor2_name else None,
        is_root_event=is_root,
        event_code="141",
        base_code="141",
        root_code="14",
        quad_class=4,
        goldstein=-6.5,
        avg_tone=-3.25,
        num_mentions=num_mentions,
        num_sources=num_sources,
        num_articles=4,
        action_country_fips="GM" if country_iso2 == "DE" else "US",
        action_country_iso2=country_iso2,
        action_geo_name=geo_name,
        action_geo_feature_id="12345",
        action_lat=53.55,
        action_lon=9.99,
        source_url=source_url,
    )


@pytest.mark.unit
def test_render_event_card_golden_and_missing_fields() -> None:
    refs = load_reference_tables()
    ev = _make_event()
    card = render_event_card(ev, refs, page_title="Dockworkers rally at Hamburg port")
    expected = (
        "On 2026-12-09, HAMBURG PORT UNION (LAB) and GERMAN GOVERNMENT (GOV) were involved in "
        '"Demonstrate or rally" (CAMEO 141) in Hamburg, Germany.\n'
        "Category: PROTEST \u00b7 Quad class: Material Conflict \u00b7 "
        "Goldstein -6.5 \u00b7 Average tone -3.25.\n"
        "Coverage: 3 sources, 4 articles, 10 mentions. "
        'Headline: "Dockworkers rally at Hamburg port".\n'
        "Source: reuters.example.com \u00b7 first seen 2026-12-09T03:30:00Z \u00b7 "
        "GDELT event 1001."
    )
    assert card.text == expected
    assert card.untrusted_text is True
    assert "None" not in card.text

    minimal = _make_event(
        event_id=2002,
        actor1_name=None,
        actor2_name=None,
        geo_name=None,
        country_iso2=None,
    )
    minimal_card = render_event_card(minimal, refs)
    assert "None" not in minimal_card.text
    assert "Headline:" not in minimal_card.text
    assert minimal_card.untrusted_text is False


@pytest.mark.unit
def test_select_events_filters_deduplicates_and_stratifies() -> None:
    events = [
        _make_event(event_id=1, is_root=False, num_sources=5),  # filtered (not root)
        _make_event(event_id=2, is_root=True, num_sources=1),  # filtered (<2 sources)
        _make_event(event_id=3, num_mentions=20, country_iso2="US", source_url="https://a/1"),
        _make_event(event_id=4, num_mentions=5, country_iso2="US", source_url="https://a/1"),  # dup
        _make_event(event_id=5, num_mentions=18, country_iso2="US", source_url="https://a/2"),
        _make_event(event_id=6, num_mentions=15, country_iso2="US", source_url="https://a/3"),
        _make_event(event_id=7, num_mentions=12, country_iso2="KE", source_url="https://b/1"),
    ]
    selected, stats = select_events(events, min_num_sources=2, max_events=2)
    assert stats.raw_rows == 7
    assert stats.after_significance == 5
    assert stats.after_event_id_dedup == 5
    assert stats.after_content_dedup == 4
    assert stats.selected == 2
    assert {e.action_country_iso2 for e in selected} == {"US", "KE"}

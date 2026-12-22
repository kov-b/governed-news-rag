"""Unit tests for token-aware chunking and optional BigQuery loader cost guard."""

from __future__ import annotations

import datetime as dt

import pytest

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.bigquery_loader import load_events_to_bigquery
from gdelt_intel.ingestion.chunker import (
    TokenChunker,
    WhitespaceFallbackTokenizer,
    compute_token_stats,
)
from gdelt_intel.ingestion.parsers import ParsedEvent


@pytest.mark.unit
def test_token_chunker_splits_with_overlap_and_computes_stats() -> None:
    tok = WhitespaceFallbackTokenizer()
    chunker = TokenChunker(tok, max_tokens=10, overlap_tokens=3)

    short_chunks = chunker.chunk_event_card("one two three four five")
    assert len(short_chunks) == 1
    assert short_chunks[0].token_count == 5

    long_text = " ".join(f"w{i}" for i in range(22))
    chunks = chunker.chunk_document(long_text)
    assert len(chunks) == 3
    assert chunks[0].token_count == 10
    assert chunks[1].text.split()[:3] == chunks[0].text.split()[-3:]
    assert chunks[2].text.split()[-1] == "w21"

    stats = compute_token_stats([5, 10, 10, 20])
    assert stats["min"] == 5
    assert stats["max"] == 20
    assert stats["p50"] == 10.0


@pytest.mark.unit
def test_bigquery_loader_skips_cleanly_when_disabled() -> None:
    settings = Settings(_env_file=None, enable_bigquery=False)
    ev = ParsedEvent(
        event_id=1,
        event_date=dt.date(2026, 12, 9),
        date_added=dt.datetime(2026, 12, 9, 3, 30, tzinfo=dt.UTC),
        actor1_code=None,
        actor1_name=None,
        actor1_country_iso2=None,
        actor2_code=None,
        actor2_name=None,
        actor2_country_iso2=None,
        is_root_event=True,
        event_code="141",
        base_code="141",
        root_code="14",
        quad_class=4,
        goldstein=-5.0,
        avg_tone=-1.0,
        num_mentions=5,
        num_sources=2,
        num_articles=2,
        action_country_fips="GM",
        action_country_iso2="DE",
        action_geo_name="Berlin",
        action_geo_feature_id="1",
        action_lat=52.5,
        action_lon=13.4,
        source_url="https://news.example.com/1",
    )
    res = load_events_to_bigquery([ev], settings=settings)
    assert res.enabled is False
    assert res.rows_loaded == 0
    assert res.skipped_reason == "ENABLE_BIGQUERY=false"

    class _FakeBQ:
        def __init__(self) -> None:
            self.inserted: list[dict[str, object]] = []

        def insert_rows_json(self, table_id: str, rows: list[dict[str, object]]) -> list[object]:
            assert table_id == "proj.gdelt_intel.events"
            self.inserted.extend(rows)
            return []

    fake = _FakeBQ()
    enabled_settings = Settings(_env_file=None, enable_bigquery=True, gcp_project_id="proj")
    res_on = load_events_to_bigquery([ev], settings=enabled_settings, client=fake)
    assert res_on.enabled is True
    assert res_on.rows_loaded == 1
    assert len(fake.inserted) == 1

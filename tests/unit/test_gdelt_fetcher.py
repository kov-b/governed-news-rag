"""Unit tests for GDELT slot arithmetic, MD5 validation, 404 retry, walk-back, and gap filler."""

from __future__ import annotations

import datetime as dt
import hashlib
import zipfile
from pathlib import Path

import httpx
import pytest

from gdelt_intel.ingestion.gdelt_fetcher import (
    FetchMetrics,
    GdeltFetcher,
    parse_lastupdate,
)
from gdelt_intel.ingestion.slots import (
    InMemorySlotLedger,
    build_slot_url,
    iter_backfill_slots,
    parse_slot_ts,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "gdelt"


@pytest.mark.unit
def test_slot_helpers_and_lastupdate_parsing() -> None:
    sample_zip = (FIXTURES_DIR / "20261209033000.export.CSV.zip").read_bytes()
    digest = hashlib.md5(sample_zip, usedforsecurity=False).hexdigest()
    txt = (
        f"{len(sample_zip)} {digest} http://data.gdeltproject.org/gdeltv2/20261209033000.export.CSV.zip\n"
        "100 abcdef0123456789abcdef0123456789 http://data.gdeltproject.org/gdeltv2/20261209033000.mentions.CSV.zip\n"
        "200 0123456789abcdef0123456789abcdef http://data.gdeltproject.org/gdeltv2/20261209033000.gkg.csv.zip\n"
    )
    parsed = parse_lastupdate(txt)
    assert set(parsed) == {"export", "mentions", "gkg"}
    assert parsed["export"].size_bytes == len(sample_zip)
    assert parsed["export"].slot_ts == parse_slot_ts("20261209033000")

    slots = iter_backfill_slots(parse_slot_ts("20261209033000"), hours=2)
    assert len(slots) == 8
    assert slots[0] > slots[-1]
    assert build_slot_url("http://x.test/gdeltv2", slots[0], "gkg").endswith(".gkg.csv.zip")
    assert build_slot_url("http://x.test/gdeltv2", slots[0], "export").endswith(".export.CSV.zip")


@pytest.mark.unit
async def test_fetcher_404_then_200_succeeds() -> None:
    payload = (FIXTURES_DIR / "20261209033000.export.CSV.zip").read_bytes()
    digest = hashlib.md5(payload, usedforsecurity=False).hexdigest()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx.Response(404)
        return httpx.Response(200, content=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetcher = GdeltFetcher(
            client=client,
            base_url="http://gdelt.test/gdeltv2/",
            lastupdate_url="http://gdelt.test/gdeltv2/lastupdate.txt",
            max_retries=4,
            base_delay_sec=0.001,
            jitter_ratio=0.0,
        )
        ledger = InMemorySlotLedger()
        metrics = FetchMetrics()
        slot_ts = parse_slot_ts("20261209033000")
        feed = await fetcher.fetch_slot_export(
            slot_ts=slot_ts,
            ledger=ledger,
            metrics=metrics,
            expected_size=len(payload),
            expected_md5=digest,
        )
    assert feed is not None
    assert feed.md5_ok is True
    assert calls == 3
    assert metrics.slots_ok == 1
    entry = await ledger.get(slot_ts)
    assert entry is not None and entry.status == "ok"


@pytest.mark.unit
async def test_fetcher_404_forever_triggers_walkback_and_ledger() -> None:
    payload = (FIXTURES_DIR / "20261209033000.export.CSV.zip").read_bytes()
    latest_ts = parse_slot_ts("20261209033000")
    prev_ts = latest_ts - dt.timedelta(minutes=15)

    def handler(request: httpx.Request) -> httpx.Response:
        if "20261209033000" in str(request.url):
            return httpx.Response(404)
        if "20261209031500" in str(request.url):
            return httpx.Response(200, content=payload)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetcher = GdeltFetcher(
            client=client,
            base_url="http://gdelt.test/gdeltv2/",
            lastupdate_url="http://gdelt.test/gdeltv2/lastupdate.txt",
            max_retries=2,
            base_delay_sec=0.001,
            jitter_ratio=0.0,
        )
        ledger = InMemorySlotLedger()
        metrics = FetchMetrics()
        feed = await fetcher.fetch_slot_export(
            slot_ts=latest_ts,
            ledger=ledger,
            metrics=metrics,
            walk_back_on_miss=True,
        )
    assert feed is not None and feed.slot_ts == prev_ts
    assert metrics.walkbacks_triggered == 1
    assert metrics.slots_missing_retry == 1
    assert metrics.slots_ok == 1
    missed = await ledger.get(latest_ts)
    recovered = await ledger.get(prev_ts)
    assert missed is not None and missed.status == "missing_retry"
    assert recovered is not None and recovered.status == "ok"


@pytest.mark.unit
async def test_fetcher_md5_mismatch_and_gap_filler_expiry() -> None:
    payload = (FIXTURES_DIR / "20261209033000.export.CSV.zip").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetcher = GdeltFetcher(
            client=client,
            base_url="http://gdelt.test/gdeltv2/",
            lastupdate_url="http://gdelt.test/gdeltv2/lastupdate.txt",
            max_retries=2,
            base_delay_sec=0.001,
            jitter_ratio=0.0,
        )
        ledger = InMemorySlotLedger()
        metrics = FetchMetrics()
        slot_recent = parse_slot_ts("20261209033000")
        bad_feed = await fetcher.fetch_slot_export(
            slot_ts=slot_recent,
            ledger=ledger,
            metrics=metrics,
            expected_size=len(payload),
            expected_md5="0" * 32,
        )
        assert bad_feed is None
        assert metrics.md5_failures == 1

        old_slot = slot_recent - dt.timedelta(hours=30)
        await ledger.upsert(
            slot_ts=old_slot,
            status="missing_retry",
            bytes_downloaded=0,
            md5_ok=False,
            rows=0,
        )
        recovered = await fetcher.fill_gaps(
            ledger=ledger,
            metrics=metrics,
            now=slot_recent + dt.timedelta(minutes=5),
        )
        assert len(recovered) == 1
        assert recovered[0].slot_ts == slot_recent
        old_entry = await ledger.get(old_slot)
        assert old_entry is not None and old_entry.status == "missing_permanent"
        assert metrics.slots_missing_permanent == 1


@pytest.mark.unit
async def test_fetcher_truncated_zip_raises_on_parse() -> None:
    truncated = b"PK\x03\x04truncated-corrupt-zip"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=truncated)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fetcher = GdeltFetcher(
            client=client,
            base_url="http://gdelt.test/gdeltv2/",
            lastupdate_url="http://gdelt.test/gdeltv2/lastupdate.txt",
            max_retries=1,
            base_delay_sec=0.001,
            jitter_ratio=0.0,
        )
        ledger = InMemorySlotLedger()
        metrics = FetchMetrics()
        feed = await fetcher.fetch_slot_export(
            slot_ts=parse_slot_ts("20261209033000"),
            ledger=ledger,
            metrics=metrics,
        )
    assert feed is not None
    with pytest.raises(zipfile.BadZipFile):
        zipfile.ZipFile(__import__("io").BytesIO(feed.content))

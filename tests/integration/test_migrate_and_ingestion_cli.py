"""Integration tests for idempotent migrations, slot ledger, ingestion loaders, and CLI."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import pytest

from gdelt_intel.config import Settings
from gdelt_intel.db.migrate import main as migrate_main
from gdelt_intel.ingestion import cli as cli_mod
from gdelt_intel.ingestion.chunker import WhitespaceFallbackTokenizer
from gdelt_intel.ingestion.loaders import upsert_events_batch
from gdelt_intel.ingestion.parsers import ParsedEvent
from gdelt_intel.ingestion.slots import PostgresSlotLedger


def _superuser_dsn(settings: Settings) -> str:
    parsed = urlparse(settings.database_url_owner.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    return urlunparse(
        parsed._replace(
            netloc=f"postgres:{settings.postgres_password.get_secret_value()}@{host}{port}"
        )
    )


@pytest.mark.integration
async def test_migrations_slot_ledger_and_cli_backfill_roundtrip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert migrate_main(["--target", "both"]) == 0
    settings = Settings()

    # Verify PostgresSlotLedger get/upsert/list_missing_retry + upsert_events_batch
    test_slot = dt.datetime(2099, 1, 1, 0, 0, tzinfo=dt.UTC)
    test_event_id = 9_999_999_991
    fake_ev = ParsedEvent(
        event_id=test_event_id,
        event_date=dt.date(2026, 12, 9),
        date_added=dt.datetime(2026, 12, 9, 3, 30, tzinfo=dt.UTC),
        actor1_code="USA",
        actor1_name="UNITED STATES",
        actor1_country_iso2="US",
        actor2_code=None,
        actor2_name=None,
        actor2_country_iso2=None,
        is_root_event=True,
        event_code="141",
        base_code="141",
        root_code="14",
        quad_class=4,
        goldstein=-5.0,
        avg_tone=-1.5,
        num_mentions=12,
        num_sources=4,
        num_articles=4,
        action_country_fips="GM",
        action_country_iso2="DE",
        action_geo_name="Berlin, Germany",
        action_geo_feature_id="1",
        action_lat=52.52,
        action_lon=13.4,
        source_url="https://news.example.com/cli-test",
    )

    try:
        async with await psycopg.AsyncConnection.connect(
            settings.database_url_writer.get_secret_value()
        ) as conn:
            ledger = PostgresSlotLedger(conn)
            assert await ledger.get(test_slot) is None
            entry = await ledger.upsert(
                slot_ts=test_slot,
                status="missing_retry",
                bytes_downloaded=0,
                md5_ok=False,
                rows=0,
            )
            assert entry.status == "missing_retry"
            retries = await ledger.list_missing_retry()
            assert any(r.slot_ts == test_slot for r in retries)

            inserted_first = await upsert_events_batch(conn, [fake_ev])
            inserted_second = await upsert_events_batch(conn, [fake_ev])
            assert inserted_first == 1
            assert inserted_second == 0
    finally:
        async with await psycopg.AsyncConnection.connect(_superuser_dsn(settings)) as admin_conn:
            async with admin_conn.transaction():
                async with admin_conn.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM ingestion_slots WHERE slot_ts = %s", (test_slot,)
                    )
                    await cur.execute("DELETE FROM events WHERE event_id = %s", (test_event_id,))

    # Exercise CLI `_run_storage_stats` against real Postgres writing to tmp_path
    stats_out = tmp_path / "stats.json"
    stats_payload = await cli_mod._run_storage_stats(settings=settings, report_path=stats_out)
    assert stats_payload["mode"] == "storage_stats"
    assert stats_payload["hnsw_reindex_ms"] >= 0.0
    raw_stats = await asyncio.to_thread(stats_out.read_text, encoding="utf-8")
    assert json.loads(raw_stats)["mode"] == "storage_stats"

    # Exercise CLI `_run_gdelt_ingest` cleanly with mocked HTTP transport + lightweight embedder
    fixture_zip = await asyncio.to_thread(
        Path("tests/fixtures/gdelt/20261209033000.export.CSV.zip").read_bytes
    )
    fixture_md5 = hashlib.md5(fixture_zip, usedforsecurity=False).hexdigest()
    lastupdate_txt = (
        f"{len(fixture_zip)} {fixture_md5} "
        "http://data.gdeltproject.org/gdeltv2/20990101010000.export.CSV.zip\n"
    )

    class _FakeFastEmbedder:
        def __init__(self, **kwargs: object) -> None:
            del kwargs
            self.model_name = "test/fake-bge"
            self.dim = 384

        def get_tokenizer(self) -> WhitespaceFallbackTokenizer:
            return WhitespaceFallbackTokenizer()

        async def embed_with_timing(self, texts: list[str]) -> tuple[list[list[float]], float]:
            return ([[0.02] * 384 for _ in texts], 0.001)

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("lastupdate.txt"):
            return httpx.Response(200, text=lastupdate_txt)
        if request.url.path.endswith("20990101010000.export.CSV.zip"):
            return httpx.Response(200, content=fixture_zip)
        return httpx.Response(404)

    transport = httpx.MockTransport(_mock_handler)
    orig_async_client = httpx.AsyncClient
    monkeypatch.setattr(cli_mod, "FastEmbedder", _FakeFastEmbedder)
    monkeypatch.setattr(
        cli_mod.httpx,
        "AsyncClient",
        lambda **kw: orig_async_client(transport=transport),
    )

    mock_report_path = tmp_path / "mock_ingest.json"
    mock_settings = Settings(
        _env_file=None,
        database_url_writer=settings.database_url_writer,
        ingest_min_num_sources=999_999,  # selects 0 events so corpus rows stay untouched
    )
    ingest_res = await cli_mod._run_gdelt_ingest(
        settings=mock_settings,
        mode="backfill",
        hours=1,
        report_path=mock_report_path,
    )
    try:
        assert ingest_res["funnel"]["slots_attempted"] == 4
        assert ingest_res["funnel"]["inserted"] == 0
        assert mock_report_path.is_file()
    finally:
        async with await psycopg.AsyncConnection.connect(_superuser_dsn(settings)) as admin_conn:
            async with admin_conn.transaction():
                async with admin_conn.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM ingestion_runs WHERE run_id = %s",
                        (ingest_res["run_id"],),
                    )
                    await cur.execute(
                        "DELETE FROM ingestion_slots "
                        "WHERE slot_ts >= '2099-01-01T00:00:00Z'::timestamptz"
                    )


@pytest.mark.unit
def test_cli_main_dispatches_subcommands(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[str] = []

    async def _fake_ingest(**kw: object) -> dict[str, object]:
        calls.append(str(kw["mode"]))
        return {"mode": kw["mode"]}

    async def _fake_tenants(**kw: object) -> dict[str, object]:
        del kw
        calls.append("seed_tenants")
        return {"mode": "seed_tenants"}

    async def _fake_stats(**kw: object) -> dict[str, object]:
        del kw
        calls.append("storage_stats")
        return {"mode": "storage_stats"}

    monkeypatch.setattr(cli_mod, "_run_gdelt_ingest", _fake_ingest)
    monkeypatch.setattr(cli_mod, "_run_seed_tenants", _fake_tenants)
    monkeypatch.setattr(cli_mod, "_run_storage_stats", _fake_stats)

    assert cli_mod.main(["backfill", "--hours", "1"]) == 0
    assert cli_mod.main(["live"]) == 0
    assert cli_mod.main(["seed-tenants"]) == 0
    assert cli_mod.main(["storage-stats", "--report", str(tmp_path / "s.json")]) == 0
    assert calls == ["backfill", "live", "seed_tenants", "storage_stats"]

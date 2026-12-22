"""Unit tests for 61-col Events, 16-col Mentions, and 27-col GKG 2.1 parsers."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from gdelt_intel.ingestion.parsers import (
    EVENT_COLUMNS,
    GKG_COLUMNS,
    MENTION_COLUMNS,
    parse_events_zip,
    parse_gkg_titles_zip,
    parse_mentions_zip,
)
from gdelt_intel.ingestion.reference import load_reference_tables

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "gdelt"


def _make_zip_bytes(filename: str, content: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(filename, content)
    return buf.getvalue()


@pytest.mark.unit
def test_column_counts_match_gdelt_codebooks() -> None:
    assert len(EVENT_COLUMNS) == 61
    assert len(MENTION_COLUMNS) == 16
    assert len(GKG_COLUMNS) == 27


@pytest.mark.unit
def test_parse_real_gdelt_export_and_mentions_fixtures() -> None:
    refs = load_reference_tables()
    export_zip = (FIXTURES_DIR / "20261209033000.export.CSV.zip").read_bytes()
    mentions_zip = (FIXTURES_DIR / "20261209033000.mentions.CSV.zip").read_bytes()

    events_res = parse_events_zip(export_zip, refs)
    mentions_res = parse_mentions_zip(mentions_zip)

    assert events_res.rows_parsed == 25
    assert events_res.rows_bad == 0
    assert events_res.rows[0].source_url.startswith("http")

    assert mentions_res.rows_parsed == 25
    assert mentions_res.rows_bad == 0
    assert mentions_res.rows[0].event_id > 0


@pytest.mark.unit
def test_parse_events_quarantines_malformed_rows() -> None:
    refs = load_reference_tables()
    good_cols = [""] * 61
    good_cols[0] = "123456789"
    good_cols[1] = "20261209"
    good_cols[25] = "1"
    good_cols[26] = "141"
    good_cols[27] = "141"
    good_cols[28] = "14"
    good_cols[29] = "4"
    good_cols[30] = "-5.0"
    good_cols[31] = "10"
    good_cols[32] = "3"
    good_cols[33] = "4"
    good_cols[34] = "-2.5"
    good_cols[52] = "Beijing, China"
    good_cols[53] = "CH"
    good_cols[59] = "20261209033000"
    good_cols[60] = "https://news.example.com/beijing"

    bad_cols_len = "123\t20261209\tbad"
    bad_quad = list(good_cols)
    bad_quad[29] = "9"

    payload = "\n".join(["\t".join(good_cols), bad_cols_len, "\t".join(bad_quad)]) + "\n"
    res = parse_events_zip(_make_zip_bytes("test.export.CSV", payload.encode("utf-8")), refs)
    assert res.rows_parsed == 1
    assert res.rows_bad == 2
    assert res.bad_reasons["wrong_column_count"] == 1
    assert res.bad_reasons["ValueError"] == 1
    assert res.rows[0].action_country_iso2 == "CN"


@pytest.mark.unit
def test_parse_gkg_extracts_page_title_and_handles_invalid_utf8() -> None:
    cols = [""] * 27
    cols[0] = "20261209033000-1"
    cols[1] = "20261209033000"
    cols[4] = "https://news.example.com/port-strike"
    cols[26] = (
        "<PAGE_TITLE>Port workers protest   in Hamburg</PAGE_TITLE><PAGE_AUTHORS>A</PAGE_AUTHORS>"
    )
    bad_row = b"\xff\xfe" + b"\t".join(b"x" for _ in range(27)) + b"\n"
    raw = ("\t".join(cols) + "\n").encode("utf-8") + bad_row
    titles, res = parse_gkg_titles_zip(_make_zip_bytes("20261209033000.gkg.csv", raw))
    assert res.invalid_utf8_count >= 1
    assert res.rows_parsed == 2
    assert titles["https://news.example.com/port-strike"] == "Port workers protest in Hamburg"

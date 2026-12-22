"""Unit tests for multi-format parsers, robots connector, and onboarding PII flow."""

from __future__ import annotations

import zlib
from pathlib import Path

import httpx
import pytest
from onboarding.connector import (
    RobotsRespectingUrlConnector,
    discover_folder_documents,
    is_safe_public_url,
)
from onboarding.kit import (
    _build_minimal_docx_bytes,
    _build_minimal_pdf_bytes,
    generate_demo_onboarding_fixture,
    onboard_documents_offline,
)
from onboarding.parsers import parse_bytes, parse_file


@pytest.mark.unit
def test_parsers_handle_md_html_docx_and_compressed_pdf() -> None:
    md_doc = parse_bytes("policy.md", b"# Capital Limit\nMinimum reserve is 15000 USD.\n")
    assert md_doc.title == "Capital Limit"
    assert "15000 USD" in md_doc.content

    html_doc = parse_bytes(
        "guide.html",
        (
            b"<html><head><title>Audit Policy</title>"
            b"<script>secret()</script></head>"
            b"<body><p>Mandatory SLA is 20 minutes.</p></body></html>"
        ),
        access_role="public",
    )
    assert html_doc.title == "Audit Policy"
    assert "secret()" not in html_doc.content
    assert "20 minutes" in html_doc.content
    assert html_doc.access_role == "public"

    docx_bytes = _build_minimal_docx_bytes(
        "DOCX Charter",
        ["Settlement cap is 45000 USD."],
    )
    docx_doc = parse_bytes("charter.docx", docx_bytes, access_role="restricted")
    assert "45000 USD" in docx_doc.content
    assert docx_doc.access_role == "restricted"

    # Compressed FlateDecode PDF content stream
    raw_stream = b"BT (Treasury Brief) Tj 0 -20 Td (Daily floor is 75000 USD.) Tj ET"
    z_stream = zlib.compress(raw_stream)
    pdf_bytes = (
        b"%PDF-1.4\n1 0 obj << /Length "
        + str(len(z_stream)).encode()
        + b" /Filter /FlateDecode >>\nstream\n"
        + z_stream
        + b"\nendstream\nendobj\n%%EOF\n"
    )
    pdf_doc = parse_bytes("brief.pdf", pdf_bytes)
    assert "Treasury Brief" in pdf_doc.content
    assert "75000 USD" in pdf_doc.content

    plain_pdf = _build_minimal_pdf_bytes("Plain PDF", "Threshold 12000 USD")
    assert "Threshold 12000 USD" in parse_bytes("plain.pdf", plain_pdf).content


@pytest.mark.unit
@pytest.mark.asyncio
async def test_robots_connector_respects_disallow_and_ssrf_guard() -> None:
    assert is_safe_public_url("https://example.org/docs/policy.md") is True
    assert is_safe_public_url("http://127.0.0.1:8080/secret") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("http://localhost:5432/") is False
    assert is_safe_public_url("file:///etc/passwd") is False

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/\nAllow: /public/\n")
        if request.url.path == "/public/brief.md":
            return httpx.Response(
                200,
                content=b"# Public Policy\nSettlement window is 30 minutes.\n",
                headers={"content-type": "text/markdown"},
            )
        return httpx.Response(404, text="not found")

    connector = RobotsRespectingUrlConnector(transport=httpx.MockTransport(_handler))
    res = await connector.fetch_urls(
        [
            "http://127.0.0.1/admin",
            "https://example.org/private/internal.md",
            "https://example.org/public/brief.md",
        ],
        access_role="public",
    )
    assert res.skipped_unsafe == ["http://127.0.0.1/admin"]
    assert res.skipped_robots == ["https://example.org/private/internal.md"]
    assert len(res.fetched) == 1
    assert res.fetched[0].title == "Public Policy"
    assert res.errors == []


@pytest.mark.unit
def test_folder_discovery_and_pii_policies(tmp_path: Path) -> None:
    fixture_dir = generate_demo_onboarding_fixture(tmp_path / "demo_fintech", count=12)
    discovered = discover_folder_documents(fixture_dir)
    assert len(discovered) == 12
    docs = [parse_file(path, access_role=role, root_dir=fixture_dir) for path, role in discovered]

    redacted_report = onboard_documents_offline(
        tenant_id="demo_fintech",
        display_name="Demo Fintech Corp",
        docs=docs,
        pii_policy="redact",
    )
    assert redacted_report.discovered_files == 12
    assert redacted_report.ingested_docs == 12
    assert redacted_report.redacted_pii_docs >= 1
    assert redacted_report.pii_findings_total >= 1
    assert redacted_report.first_answer_grounded is True

    rejected_report = onboard_documents_offline(
        tenant_id="demo_fintech",
        display_name="Demo Fintech Corp",
        docs=docs,
        pii_policy="reject",
    )
    assert rejected_report.rejected_pii_docs >= 1
    assert rejected_report.ingested_docs < 12

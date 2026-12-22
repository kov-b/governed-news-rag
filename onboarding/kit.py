"""Customer onboarding engine: PII screening, DB ingestion, and time-to-first-answer probe."""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import json
import time
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import psycopg
from pydantic import BaseModel, Field

from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.governance.lifecycle import DocumentValidationError, upload_tenant_document
from gdelt_intel.governance.pii import PiiPolicy, redact_pii, scan_pii
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from onboarding.parsers import ParsedDocument


class OnboardingReport(BaseModel):
    """Structured onboarding report emitted by offline or Postgres ingestion."""

    tenant_id: str
    display_name: str
    pii_policy: PiiPolicy
    discovered_files: int
    ingested_docs: int
    rejected_pii_docs: int = 0
    redacted_pii_docs: int = 0
    pii_findings_total: int = 0
    chunks_created: int = 0
    role_counts: dict[str, int] = Field(default_factory=dict)
    time_to_first_answer_ms: float = 0.0
    first_answer_grounded: bool = False
    first_answer_citations: list[str] = Field(default_factory=list)
    doc_records: list[dict[str, Any]] = Field(default_factory=list)


async def upsert_tenant_record(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    tenant_id: str,
    display_name: str,
    role_map: dict[str, Role] | None = None,
) -> None:
    """Create or update a tenant row and its folder-to-role onboarding map."""
    map_json = json.dumps(
        role_map or {"public": "public", "analyst": "analyst", "restricted": "restricted"}
    )
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO tenants (tenant_id, display_name, cache_epoch, role_map)
                VALUES (%s, %s, 1, %s::jsonb)
                ON CONFLICT (tenant_id) DO UPDATE
                SET display_name = EXCLUDED.display_name,
                    role_map = EXCLUDED.role_map
                """,
                (tenant_id, display_name, map_json),
            )


def onboard_documents_offline(
    *,
    tenant_id: str,
    display_name: str,
    docs: Sequence[ParsedDocument],
    pii_policy: PiiPolicy = "redact",
) -> OnboardingReport:
    """Apply deterministic PII policy checks and compute offline onboarding statistics."""
    t0 = time.perf_counter()
    role_counts: dict[str, int] = {"public": 0, "analyst": 0, "restricted": 0}
    ingested = 0
    rejected = 0
    redacted = 0
    pii_total = 0
    chunks_est = 0
    records: list[dict[str, Any]] = []
    first_citations: list[str] = []

    for doc in docs:
        findings = scan_pii(doc.content)
        pii_total += len(findings)
        final_text = doc.content
        if findings and pii_policy == "reject":
            rejected += 1
            records.append(
                {
                    "doc_key": doc.doc_key,
                    "title": doc.title,
                    "access_role": doc.access_role,
                    "status": "rejected_pii",
                    "pii_count": len(findings),
                }
            )
            continue
        if findings and pii_policy == "redact":
            final_text, findings = redact_pii(doc.content)
            redacted += 1

        ingested += 1
        doc_chunks = max(1, (len(final_text.split()) + 399) // 400)
        chunks_est += doc_chunks
        role_counts[doc.access_role] = role_counts.get(doc.access_role, 0) + 1
        if not first_citations:
            first_citations.append(doc.doc_key)
        records.append(
            {
                "doc_key": doc.doc_key,
                "title": doc.title,
                "access_role": doc.access_role,
                "status": "ingested",
                "pii_count": len(findings),
                "chunks": doc_chunks,
                "media_type": doc.media_type,
            }
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return OnboardingReport(
        tenant_id=tenant_id,
        display_name=display_name,
        pii_policy=pii_policy,
        discovered_files=len(docs),
        ingested_docs=ingested,
        rejected_pii_docs=rejected,
        redacted_pii_docs=redacted,
        pii_findings_total=pii_total,
        chunks_created=chunks_est,
        role_counts=role_counts,
        time_to_first_answer_ms=elapsed_ms,
        first_answer_grounded=bool(first_citations),
        first_answer_citations=first_citations,
        doc_records=records,
    )


async def onboard_documents_to_db(
    writer_conn: psycopg.AsyncConnection[Any],
    reader_conn: psycopg.AsyncConnection[Any] | None = None,
    *,
    auth_ctx: RequestAuthContext,
    display_name: str,
    role_map: dict[str, Role] | None = None,
    docs: Sequence[ParsedDocument],
    embedder: EmbedderProtocol,
    dual_write_embedder: EmbedderProtocol | None = None,
    embed_version: str = "v1",
    pii_policy: PiiPolicy = "redact",
) -> OnboardingReport:
    """Persist tenant metadata, ingest docs through governance lifecycle, and measure TTFA."""
    t0 = time.perf_counter()
    await upsert_tenant_record(
        writer_conn,
        tenant_id=auth_ctx.tenant_id,
        display_name=display_name,
        role_map=role_map,
    )

    user_hash = hashlib.sha256(f"{auth_ctx.tenant_id}:{auth_ctx.user_id}".encode()).hexdigest()
    role_counts: dict[str, int] = {"public": 0, "analyst": 0, "restricted": 0}
    ingested = 0
    rejected = 0
    redacted = 0
    pii_total = 0
    chunks_created = 0
    records: list[dict[str, Any]] = []
    ttfa_ms = 0.0
    first_citations: list[str] = []

    for doc in docs:
        raw_findings = scan_pii(doc.content)
        pii_total += len(raw_findings)
        try:
            res = await upload_tenant_document(
                writer_conn,
                auth_ctx=auth_ctx,
                user_hash=user_hash,
                title=doc.title,
                content=doc.content,
                access_role=doc.access_role,
                event_date=dt.datetime.now(dt.UTC).date(),
                source_uri=doc.source_uri,
                embedder=embedder,
                dual_write_embedder=dual_write_embedder,
                embed_version=embed_version,
                pii_policy=pii_policy,
            )
        except DocumentValidationError as exc:
            rejected += 1
            records.append(
                {
                    "doc_key": doc.doc_key,
                    "title": doc.title,
                    "access_role": doc.access_role,
                    "status": "rejected_pii",
                    "error": str(exc),
                }
            )
            continue

        ingested += 1
        if res["pii_findings"] and pii_policy == "redact":
            redacted += 1
        chunks_created += int(res["chunks_inserted"])
        role_counts[doc.access_role] = role_counts.get(doc.access_role, 0) + 1
        records.append(
            {
                "doc_key": doc.doc_key,
                "doc_id": res["doc_id"],
                "title": doc.title,
                "access_role": doc.access_role,
                "status": "ingested",
                "chunks": int(res["chunks_inserted"]),
                "pii_count": len(res["pii_findings"]),
                "media_type": doc.media_type,
            }
        )

        # Measure time-to-first-answer from ingestion start through scoped RLS read of first chunk.
        if not first_citations and res["chunk_ids"]:
            if reader_conn is not None:
                async with tenant_tx(reader_conn, auth_ctx) as rtx:
                    async with rtx.cursor() as cur:
                        await cur.execute(
                            """
                            SELECT chunk_id::text FROM chunks
                            WHERE tenant_id = %s AND chunk_id = %s::uuid
                            LIMIT 1
                            """,
                            (auth_ctx.tenant_id, res["chunk_ids"][0]),
                        )
                        row = await cur.fetchone()
                        if isinstance(row, tuple | list) and row:
                            first_citations.append(str(row[0]))
            else:
                first_citations.append(str(res["chunk_ids"][0]))
            ttfa_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if ttfa_ms == 0.0:
        ttfa_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return OnboardingReport(
        tenant_id=auth_ctx.tenant_id,
        display_name=display_name,
        pii_policy=pii_policy,
        discovered_files=len(docs),
        ingested_docs=ingested,
        rejected_pii_docs=rejected,
        redacted_pii_docs=redacted,
        pii_findings_total=pii_total,
        chunks_created=chunks_created,
        role_counts=role_counts,
        time_to_first_answer_ms=ttfa_ms,
        first_answer_grounded=bool(first_citations),
        first_answer_citations=first_citations,
        doc_records=records,
    )


def _build_minimal_docx_bytes(title: str, body_lines: Sequence[str]) -> bytes:
    paragraphs = "".join(
        f"<w:p><w:r><w:t>{html.escape(line)}</w:t></w:r></w:p>" for line in (title, *body_lines)
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraphs}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
    return buf.getvalue()


def _build_minimal_pdf_bytes(title: str, body: str) -> bytes:
    safe_title = title.replace("(", "[").replace(")", "]")
    safe_body = body.replace("(", "[").replace(")", "]")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe_title}) Tj 0 -24 Td ({safe_body}) Tj ET".encode()
    obj1 = b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    obj2 = b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    obj3 = b"3 0 obj << /Type /Page /Parent 2 0 R /Contents 4 0 R >> endobj\n"
    obj4 = (
        f"4 0 obj << /Length {len(stream)} >>\nstream\n".encode()
        + stream
        + b"\nendstream\nendobj\n"
    )
    return b"%PDF-1.4\n" + obj1 + obj2 + obj3 + obj4 + b"%%EOF\n"


def generate_demo_onboarding_fixture(out_dir: Path, count: int = 30) -> Path:
    """Make a folder of invented policies in four file formats, plus questions to try on them."""
    out_dir.mkdir(parents=True, exist_ok=True)
    roles: tuple[Role, ...] = ("public", "analyst", "restricted")
    regions = ("US", "DE", "SG", "GB", "JP", "CA")

    questions = ["question,asked_as,document,may_see"]
    for idx in range(count):
        role = roles[idx % len(roles)]
        region = regions[idx % len(regions)]
        threshold_usd = 10_000 + (idx * 2500)
        sla_minutes = 15 + (idx % 6) * 5
        doc_code = f"POL-FT-{idx + 1:03d}"
        ask = f"What is the settlement cap in policy {doc_code}?"
        questions.append(f"{ask},{role},{doc_code.lower()},yes")
        if role == "restricted":
            questions.append(f"{ask},analyst,{doc_code.lower()},no")
        role_dir = out_dir / role
        role_dir.mkdir(parents=True, exist_ok=True)

        title = f"{doc_code} Regional Settlement & Risk Limit ({region})"
        pii_suffix = ""
        if idx in (2, 17):
            pii_suffix = (
                f" Escalation contact: risk-desk-{idx}@example-fintech.test "
                "or +1-555-010-1200 for urgent freeze overrides."
            )
        paragraph = (
            f"Document {doc_code} defines the {role}-tier settlement cap for region {region} "
            f"at {threshold_usd} USD per batch with mandatory verification within {sla_minutes} "
            f"minutes under audit control ID CTL-{idx + 100}.{pii_suffix}"
        )

        fmt = idx % 4
        if fmt == 0:
            (role_dir / f"{doc_code.lower()}.md").write_text(
                f"# {title}\n\n{paragraph}\n", encoding="utf-8"
            )
        elif fmt == 1:
            (role_dir / f"{doc_code.lower()}.html").write_text(
                f"<html><head><title>{title}</title></head>"
                f"<body><h1>{title}</h1><p>{paragraph}</p></body></html>",
                encoding="utf-8",
            )
        elif fmt == 2:
            (role_dir / f"{doc_code.lower()}.docx").write_bytes(
                _build_minimal_docx_bytes(title, [paragraph])
            )
        else:
            (role_dir / f"{doc_code.lower()}.pdf").write_bytes(
                _build_minimal_pdf_bytes(title, paragraph)
            )
    (out_dir / "questions.csv").write_text("\n".join(questions) + "\n", encoding="utf-8")
    return out_dir

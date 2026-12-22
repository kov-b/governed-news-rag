"""Loader for the company documents (`data/tenant_docs_v2/**/*.md`)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from pathlib import Path

from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.loaders import DocumentRecord


def parse_tenant_markdown(path: Path) -> tuple[dict[str, object], str]:
    """Parse front-matter (`key: json_value`) and body from a tenant fixture markdown file."""
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"Missing front-matter start in {path}")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise ValueError(f"Missing front-matter end in {path}")

    meta: dict[str, object] = {}
    for line in lines[1:end_idx]:
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = json.loads(v.strip())
    body = "\n".join(lines[end_idx + 1 :]).strip()
    return meta, body


def load_tenant_document_records(
    tenant_dir: Path,
    chunker: TokenChunker,
) -> list[DocumentRecord]:
    """Read every document under a folder and split it into passages."""
    records: list[DocumentRecord] = []
    for md_path in sorted(tenant_dir.rglob("*.md")):
        meta, body = parse_tenant_markdown(md_path)
        tenant_id = str(meta["tenant_id"])
        access_role = str(meta["access_role"])
        title = str(meta["title"])
        doc_id = uuid.UUID(str(meta["doc_id"]))
        event_date_raw = meta.get("event_date")
        event_date = dt.date.fromisoformat(str(event_date_raw)) if event_date_raw else None
        country_raw = meta.get("country_iso2")
        country_iso2 = str(country_raw) if country_raw else None
        untrusted = bool(meta.get("untrusted_text", False))
        is_adv = bool(meta.get("is_adversarial", False))

        full_text = f"{title}\n\n{body}".strip()
        content_sha = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
        chunks = chunker.chunk_document(full_text)
        records.append(
            DocumentRecord(
                doc_id=doc_id,
                tenant_id=tenant_id,
                access_role=access_role,
                source_type="tenant_doc",
                source_uri=str(meta.get("source_uri") or md_path.as_posix()),
                title=title,
                event_date=event_date,
                country_iso2=country_iso2,
                content_sha256=content_sha,
                untrusted_text=untrusted,
                is_adversarial=is_adv,
                chunks=chunks,
                source_licence=str(meta.get("licence", "")),
                writer_model=str(meta.get("writer_model", "")),
                training_eligible=bool(meta.get("training_eligible", True)),
            )
        )
    return records

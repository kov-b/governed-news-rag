"""Export a compact deterministic GDELT smoke fixture for CI from gdelt_rag_eval (§P8.3)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Any

import psycopg
from evals.review_cli import load_jsonl_items
from evals.schemas import ANSWERABLE_CATEGORIES

from gdelt_intel.config import Settings


def build_ci_fixture(
    *,
    eval_dsn: str,
    dev_path: Path,
    output_path: Path,
    query_limit: int = 25,
    extra_docs_limit: int = 35,
) -> Path:
    """Export gold GDELT docs for the first N answerable DEV items plus distractors."""
    dev_items = [it for it in load_jsonl_items(dev_path) if it.category in ANSWERABLE_CATEGORIES][
        :query_limit
    ]

    gold_doc_ids = sorted({str(gid) for it in dev_items for gid in it.gold_doc_ids})
    gold_uuids = [uuid.UUID(gid) for gid in gold_doc_ids]

    docs_out: list[dict[str, Any]] = []
    seen_doc_ids: set[str] = set()

    with psycopg.connect(eval_dsn) as conn:
        with conn.cursor() as cur:
            # 1. Fetch gold GDELT documents + their chunks
            cur.execute(
                """
                SELECT d.doc_id::text, d.tenant_id, d.access_role, d.source_type, d.source_uri,
                       d.title, d.event_date::text, d.country_iso2, d.content_sha256,
                       d.untrusted_text, d.is_adversarial,
                       c.chunk_id::text, c.chunk_index, c.text, c.token_count
                FROM documents d
                JOIN chunks c ON c.doc_id = d.doc_id
                WHERE d.doc_id = ANY(%s)
                  AND d.source_type = 'gdelt_event'
                  AND d.deleted_at IS NULL
                  AND c.deleted_at IS NULL
                ORDER BY d.doc_id, c.chunk_index
                """,
                (gold_uuids,),
            )
            gold_rows = cur.fetchall()

            # 2. Fetch deterministic GDELT distractor docs not in gold_uuids
            cur.execute(
                """
                SELECT d.doc_id::text
                FROM documents d
                WHERE d.source_type = 'gdelt_event'
                  AND d.deleted_at IS NULL
                  AND NOT (d.doc_id = ANY(%s))
                ORDER BY d.event_date DESC NULLS LAST, d.doc_id
                LIMIT %s
                """,
                (gold_uuids, extra_docs_limit),
            )
            extra_uuids = [uuid.UUID(r[0]) for r in cur.fetchall()]
            extra_rows: list[tuple[Any, ...]] = []
            if extra_uuids:
                cur.execute(
                    """
                    SELECT d.doc_id::text, d.tenant_id, d.access_role, d.source_type, d.source_uri,
                           d.title, d.event_date::text, d.country_iso2, d.content_sha256,
                           d.untrusted_text, d.is_adversarial,
                           c.chunk_id::text, c.chunk_index, c.text, c.token_count
                    FROM documents d
                    JOIN chunks c ON c.doc_id = d.doc_id
                    WHERE d.doc_id = ANY(%s)
                      AND d.source_type = 'gdelt_event'
                    ORDER BY d.doc_id, c.chunk_index
                    """,
                    (extra_uuids,),
                )
                extra_rows = cur.fetchall()

    by_doc: dict[str, dict[str, Any]] = {}
    for row in [*gold_rows, *extra_rows]:
        (
            doc_id,
            tenant_id,
            access_role,
            source_type,
            source_uri,
            title,
            event_date,
            country_iso2,
            content_sha256,
            untrusted_text,
            is_adversarial,
            chunk_id,
            chunk_index,
            text,
            token_count,
        ) = row
        if "CNRY-" in text or "CNRY-" in title:
            raise ValueError(f"Unexpected canary marker found in {doc_id}")
        if doc_id not in by_doc:
            seen_doc_ids.add(doc_id)
            by_doc[doc_id] = {
                "doc_id": doc_id,
                "tenant_id": tenant_id,
                "access_role": access_role,
                "source_type": source_type,
                "source_uri": source_uri,
                "title": title,
                "event_date": event_date,
                "country_iso2": country_iso2,
                "content_sha256": content_sha256,
                "untrusted_text": bool(untrusted_text),
                "is_adversarial": bool(is_adversarial),
                "chunks": [],
            }
        by_doc[doc_id]["chunks"].append(
            {
                "chunk_id": chunk_id,
                "chunk_index": int(chunk_index),
                "text": text,
                "token_count": int(token_count),
            }
        )

    for doc_id in sorted(seen_doc_ids):
        docs_out.append(by_doc[doc_id])

    payload = {
        "schema_version": "1.0",
        "kind": "ci_smoke_fixture",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "query_limit": query_limit,
        "documents_count": len(docs_out),
        "chunks_count": sum(len(d["chunks"]) for d in docs_out),
        "documents": docs_out,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build compact CI GDELT smoke fixture JSON.")
    parser.add_argument(
        "--dev-path", type=Path, default=Path("evals/datasets/golden_v1.0.0/dev.jsonl")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/ci_fixture/gdelt_smoke_fixture.json")
    )
    parser.add_argument("--query-limit", type=int, default=25)
    parser.add_argument("--extra-docs-limit", type=int, default=35)
    args = parser.parse_args()

    cfg = Settings()
    out = build_ci_fixture(
        eval_dsn=cfg.eval_database_url.get_secret_value(),
        dev_path=args.dev_path,
        output_path=args.output,
        query_limit=args.query_limit,
        extra_docs_limit=args.extra_docs_limit,
    )
    data = json.loads(out.read_text(encoding="utf-8"))
    print(f"Wrote {out} (docs={data['documents_count']}, chunks={data['chunks_count']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

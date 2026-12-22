"""Batched idempotent PostgreSQL loaders and ingestion funnel report persistence."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg
from pgvector.psycopg import register_vector_async

from gdelt_intel.ingestion.chunker import TextChunk, compute_token_stats
from gdelt_intel.ingestion.parsers import ParsedEvent


@dataclass(frozen=True, slots=True)
class DocumentRecord:
    """Document + chunks bundle ready for idempotent insertion."""

    doc_id: uuid.UUID
    tenant_id: str
    access_role: str
    source_type: str
    source_uri: str
    title: str
    event_date: dt.date | None
    country_iso2: str | None
    content_sha256: str
    untrusted_text: bool
    is_adversarial: bool
    chunks: list[TextChunk]
    cluster_id: str | None = None
    source_licence: str = ""
    writer_model: str = ""
    training_eligible: bool = True


async def _has_v2_schema(conn: psycopg.AsyncConnection[Any]) -> bool:
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'chunks'
                  AND column_name = 'embedding_half'
                """
            )
            return await cur.fetchone() is not None
    except Exception:
        return False


@dataclass(slots=True)
class LoadCounts:
    """Counters returned by batched ingestion loaders."""

    events_inserted: int = 0
    docs_inserted: int = 0
    docs_skipped_existing: int = 0
    chunks_inserted: int = 0
    token_counts: list[int] = field(default_factory=list)


async def filter_new_documents(
    conn: psycopg.AsyncConnection[Any],
    records: list[DocumentRecord],
) -> tuple[list[DocumentRecord], int]:
    """Return only records whose `(tenant_id, content_sha256)` is not yet in `documents`."""
    if not records:
        return [], 0
    by_tenant: dict[str, list[str]] = {}
    for rec in records:
        by_tenant.setdefault(rec.tenant_id, []).append(rec.content_sha256)

    existing: set[tuple[str, str]] = set()
    async with conn.cursor() as cur:
        for tenant_id, hashes in by_tenant.items():
            await cur.execute(
                """
                SELECT tenant_id, content_sha256
                FROM documents
                WHERE tenant_id = %s AND content_sha256 = ANY(%s)
                """,
                (tenant_id, hashes),
            )
            for row in await cur.fetchall():
                existing.add((str(row[0]), str(row[1])))

    new_records = [r for r in records if (r.tenant_id, r.content_sha256) not in existing]
    return new_records, len(records) - len(new_records)


async def upsert_events_batch(
    conn: psycopg.AsyncConnection[Any],
    events: list[ParsedEvent],
) -> int:
    """Idempotently insert `events` rows (`ON CONFLICT (event_id) DO NOTHING`)."""
    if not events:
        return 0
    inserted = 0
    async with conn.transaction():
        async with conn.cursor() as cur:
            for ev in events:
                await cur.execute(
                    """
                    INSERT INTO events (
                        event_id, event_date, date_added,
                        actor1_code, actor1_name, actor1_country_iso2,
                        actor2_code, actor2_name, actor2_country_iso2,
                        is_root_event, event_code, base_code, root_code,
                        quad_class, goldstein, avg_tone,
                        num_mentions, num_sources, num_articles,
                        action_country_iso2, action_geo_name,
                        action_lat, action_lon, source_url
                    ) VALUES (
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s, %s
                    )
                    ON CONFLICT (event_id) DO NOTHING
                    """,
                    (
                        ev.event_id,
                        ev.event_date,
                        ev.date_added,
                        ev.actor1_code,
                        ev.actor1_name,
                        ev.actor1_country_iso2,
                        ev.actor2_code,
                        ev.actor2_name,
                        ev.actor2_country_iso2,
                        ev.is_root_event,
                        ev.event_code,
                        ev.base_code,
                        ev.root_code,
                        ev.quad_class,
                        ev.goldstein,
                        ev.avg_tone,
                        ev.num_mentions,
                        ev.num_sources,
                        ev.num_articles,
                        ev.action_country_iso2,
                        ev.action_geo_name,
                        ev.action_lat,
                        ev.action_lon,
                        ev.source_url,
                    ),
                )
                inserted += cur.rowcount or 0
    return inserted


async def upsert_documents_and_chunks(
    conn: psycopg.AsyncConnection[Any],
    *,
    records: list[DocumentRecord],
    embeddings_by_chunk: list[list[float]],
    embed_model: str,
    embed_version: str,
    batch_size: int = 64,
    embeddings_v2_by_chunk: list[list[float]] | None = None,
    embed_model_v2: str | None = None,
) -> LoadCounts:
    """Insert documents and embedded chunks in batches (`ON CONFLICT DO NOTHING`)."""
    await register_vector_async(conn)
    counts = LoadCounts()
    if not records:
        return counts

    # Map sequential chunk index -> embedding vector (and optional v2 vector for dual-write)
    flat_offset = 0
    chunk_vectors: list[tuple[DocumentRecord, TextChunk, list[float], list[float] | None]] = []
    for rec in records:
        for ch in rec.chunks:
            vec_v2 = embeddings_v2_by_chunk[flat_offset] if embeddings_v2_by_chunk else None
            chunk_vectors.append((rec, ch, embeddings_by_chunk[flat_offset], vec_v2))
            flat_offset += 1

    idx = 0
    has_v2 = await _has_v2_schema(conn)
    while idx < len(records):
        batch_docs = records[idx : idx + batch_size]
        doc_ids_inserted: set[uuid.UUID] = set()
        async with conn.transaction():
            async with conn.cursor() as cur:
                for rec in batch_docs:
                    if has_v2:
                        await cur.execute(
                            """
                            INSERT INTO documents (
                                doc_id, tenant_id, access_role, source_type,
                                source_uri, title, event_date, country_iso2,
                                content_sha256, untrusted_text, is_adversarial,
                                cluster_id, source_licence, writer_model, training_eligible
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s,
                                %s, %s, %s, %s
                            )
                            ON CONFLICT (tenant_id, content_sha256) DO NOTHING
                            RETURNING doc_id
                            """,
                            (
                                rec.doc_id,
                                rec.tenant_id,
                                rec.access_role,
                                rec.source_type,
                                rec.source_uri,
                                rec.title,
                                rec.event_date,
                                rec.country_iso2,
                                rec.content_sha256,
                                rec.untrusted_text,
                                rec.is_adversarial,
                                rec.cluster_id,
                                rec.source_licence,
                                rec.writer_model,
                                rec.training_eligible,
                            ),
                        )
                    else:
                        await cur.execute(
                            """
                            INSERT INTO documents (
                                doc_id, tenant_id, access_role, source_type,
                                source_uri, title, event_date, country_iso2,
                                content_sha256, untrusted_text, is_adversarial
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s
                            )
                            ON CONFLICT (tenant_id, content_sha256) DO NOTHING
                            RETURNING doc_id
                            """,
                            (
                                rec.doc_id,
                                rec.tenant_id,
                                rec.access_role,
                                rec.source_type,
                                rec.source_uri,
                                rec.title,
                                rec.event_date,
                                rec.country_iso2,
                                rec.content_sha256,
                                rec.untrusted_text,
                                rec.is_adversarial,
                            ),
                        )
                    row = await cur.fetchone()
                    if row is not None:
                        doc_ids_inserted.add(rec.doc_id)
                        counts.docs_inserted += 1
                    else:
                        counts.docs_skipped_existing += 1

                for rec, ch, vec, vec_v2 in chunk_vectors:
                    if rec.doc_id not in doc_ids_inserted:
                        continue
                    chunk_id = uuid.uuid5(rec.doc_id, f"chunk:{ch.chunk_index}")
                    if vec_v2 is not None and embed_model_v2 is not None:
                        await cur.execute(
                            """
                            INSERT INTO chunks (
                                chunk_id, doc_id, tenant_id, access_role,
                                event_date, country_iso2, source_type, title,
                                chunk_index, text, token_count, embedding,
                                embed_model, embed_version, embedding_v2, embed_model_v2
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s, %s
                            )
                            ON CONFLICT (doc_id, chunk_index) DO NOTHING
                            """,
                            (
                                chunk_id,
                                rec.doc_id,
                                rec.tenant_id,
                                rec.access_role,
                                rec.event_date,
                                rec.country_iso2,
                                rec.source_type,
                                rec.title,
                                ch.chunk_index,
                                ch.text,
                                ch.token_count,
                                vec,
                                embed_model,
                                embed_version,
                                vec_v2,
                                embed_model_v2,
                            ),
                        )
                    elif has_v2:
                        await cur.execute(
                            """
                            INSERT INTO chunks (
                                chunk_id, doc_id, tenant_id, access_role,
                                event_date, country_iso2, source_type, title,
                                chunk_index, text, token_count, embedding,
                                embedding_half, embed_model, embed_version
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s::halfvec(384), %s, %s
                            )
                            ON CONFLICT (doc_id, chunk_index) DO NOTHING
                            """,
                            (
                                chunk_id,
                                rec.doc_id,
                                rec.tenant_id,
                                rec.access_role,
                                rec.event_date,
                                rec.country_iso2,
                                rec.source_type,
                                rec.title,
                                ch.chunk_index,
                                ch.text,
                                ch.token_count,
                                vec,
                                vec,
                                embed_model,
                                embed_version,
                            ),
                        )
                    else:
                        await cur.execute(
                            """
                            INSERT INTO chunks (
                                chunk_id, doc_id, tenant_id, access_role,
                                event_date, country_iso2, source_type, title,
                                chunk_index, text, token_count, embedding,
                                embed_model, embed_version
                            ) VALUES (
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s, %s, %s,
                                %s, %s
                            )
                            ON CONFLICT (doc_id, chunk_index) DO NOTHING
                            """,
                            (
                                chunk_id,
                                rec.doc_id,
                                rec.tenant_id,
                                rec.access_role,
                                rec.event_date,
                                rec.country_iso2,
                                rec.source_type,
                                rec.title,
                                ch.chunk_index,
                                ch.text,
                                ch.token_count,
                                vec,
                                embed_model,
                                embed_version,
                            ),
                        )
                    counts.chunks_inserted += cur.rowcount or 0
                    counts.token_counts.append(ch.token_count)
        idx += batch_size
    return counts


async def record_ingestion_run(
    conn: psycopg.AsyncConnection[Any],
    *,
    run_id: str,
    started_at: dt.datetime,
    finished_at: dt.datetime,
    funnel: dict[str, Any],
    report_path: Path | None = None,
) -> Path:
    """Persist ingestion run funnel JSON in `ingestion_runs` and `reports/ingest/`."""
    async with conn.transaction():
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO ingestion_runs (run_id, started_at, finished_at, funnel_json)
                VALUES (%s, %s, %s, %s::jsonb)
                ON CONFLICT (run_id) DO UPDATE SET
                    finished_at = EXCLUDED.finished_at,
                    funnel_json = EXCLUDED.funnel_json
                """,
                (run_id, started_at, finished_at, json.dumps(funnel)),
            )

    out_path = report_path or (Path("reports") / "ingest" / f"{run_id}.json")
    await asyncio.to_thread(_write_json_file, out_path, funnel)
    return out_path


def _write_json_file(out_path: Path, payload: dict[str, Any]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_ingest_report(
    *,
    run_id: str,
    mode: str,
    started_at: dt.datetime,
    finished_at: dt.datetime,
    funnel_counts: dict[str, int],
    token_counts: list[int],
    durations_sec: dict[str, float],
    docs_per_sec: float,
    freshness_lag_minutes: float | None = None,
) -> dict[str, Any]:
    """Assemble standardized `kind: ingest_run` JSON payload."""
    return {
        "schema_version": "1.0",
        "kind": "ingest_run",
        "run_id": run_id,
        "mode": mode,
        "started_at": started_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "finished_at": finished_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "funnel": funnel_counts,
        "token_stats": compute_token_stats(token_counts),
        "durations_sec": durations_sec,
        "embed_throughput_docs_per_sec": round(docs_per_sec, 2),
        "freshness_lag_minutes": freshness_lag_minutes,
    }

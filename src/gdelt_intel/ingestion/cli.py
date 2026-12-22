"""CLI for GDELT backfill, live slot ingestion, tenant seeding, and storage inspection."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
import psycopg

from gdelt_intel.config import Settings
from gdelt_intel.governance.retention import enforce_storage_budget
from gdelt_intel.ingestion.cards import render_event_card, select_events
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.ingestion.gdelt_fetcher import FetchMetrics, GdeltFetcher
from gdelt_intel.ingestion.loaders import (
    DocumentRecord,
    build_ingest_report,
    filter_new_documents,
    record_ingestion_run,
    upsert_documents_and_chunks,
    upsert_events_batch,
)
from gdelt_intel.ingestion.parsers import ParsedEvent, parse_events_zip, parse_gkg_titles_zip
from gdelt_intel.ingestion.reference import load_reference_tables
from gdelt_intel.ingestion.slots import PostgresSlotLedger, iter_backfill_slots
from gdelt_intel.ingestion.tenant_docs import load_tenant_document_records


async def _run_gdelt_ingest(
    *,
    settings: Settings,
    mode: str,
    hours: int,
    report_path: Path | None,
) -> dict[str, Any]:
    started_at = dt.datetime.now(dt.UTC)
    run_id = f"gdelt_{mode}_{started_at.strftime('%Y%m%dT%H%M%SZ')}"
    refs = load_reference_tables()
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    chunker = TokenChunker(embedder.get_tokenizer())

    t_fetch_0 = time.perf_counter()
    fetch_metrics = FetchMetrics()
    all_events: list[ParsedEvent] = []
    gkg_titles: dict[str, str] = {}
    rows_parsed = 0
    rows_bad = 0
    invalid_utf8 = 0

    async with await psycopg.AsyncConnection.connect(
        settings.database_url_writer.get_secret_value()
    ) as conn:
        ledger = PostgresSlotLedger(conn)
        async with httpx.AsyncClient(
            follow_redirects=True,
            headers={"User-Agent": settings.gdelt_user_agent},
            timeout=httpx.Timeout(30.0),
        ) as client:
            fetcher = GdeltFetcher(
                client=client,
                base_url=str(settings.gdelt_base_url),
                lastupdate_url=str(settings.gdelt_lastupdate_url),
                concurrency=settings.ingest_concurrency,
            )
            if mode == "live":
                fetch_metrics = await fetcher.fetch_live(ledger=ledger, now=started_at)
            else:
                latest = await fetcher.fetch_lastupdate()
                export_entry = latest.get("export")
                anchor = export_entry.slot_ts if export_entry else started_at
                slots = iter_backfill_slots(anchor, hours=hours)

                async def _fetch_one(slot_ts: dt.datetime) -> None:
                    existing = await ledger.get(slot_ts)
                    if existing is not None and existing.status == "ok":
                        # Still fetch once if events haven't been loaded or skip re-download?
                        # Re-fetch slot zip to prove idempotent upsert on backfill re-run
                        pass
                    await fetcher.fetch_slot_export(
                        slot_ts=slot_ts,
                        ledger=ledger,
                        metrics=fetch_metrics,
                        walk_back_on_miss=False,
                    )

                await asyncio.gather(*(_fetch_one(s) for s in slots))

            fetch_dur = round(time.perf_counter() - t_fetch_0, 3)

            t_parse_0 = time.perf_counter()
            for feed in fetch_metrics.downloaded:
                parsed = parse_events_zip(feed.content, refs)
                rows_parsed += parsed.rows_parsed
                rows_bad += parsed.rows_bad
                invalid_utf8 += parsed.invalid_utf8_count
                slot_selected, _ = select_events(
                    parsed.rows,
                    min_num_sources=settings.ingest_min_num_sources,
                    max_events=settings.ingest_max_events_per_slot,
                )
                all_events.extend(slot_selected)
                if settings.ingest_with_gkg and slot_selected:
                    gkg_feed = await fetcher.fetch_optional_feed(slot_ts=feed.slot_ts, feed="gkg")
                    if gkg_feed is not None:
                        titles, gkg_res = parse_gkg_titles_zip(gkg_feed.content)
                        gkg_titles.update(titles)
                        invalid_utf8 += gkg_res.invalid_utf8_count
            parse_dur = round(time.perf_counter() - t_parse_0, 3)

        t_select_0 = time.perf_counter()
        final_events, sel_stats = select_events(
            all_events,
            min_num_sources=settings.ingest_min_num_sources,
            max_events=settings.ingest_max_events_total,
        )
        doc_records: list[DocumentRecord] = []
        gkg_matched = 0
        for ev in final_events:
            ptitle = gkg_titles.get(ev.source_url)
            if ptitle:
                gkg_matched += 1
            card = render_event_card(ev, refs, page_title=ptitle)
            doc_id = uuid.uuid5(uuid.NAMESPACE_URL, f"gdelt-event:{ev.event_id}")
            doc_records.append(
                DocumentRecord(
                    doc_id=doc_id,
                    tenant_id="global_public",
                    access_role="public",
                    source_type="gdelt_event",
                    source_uri=ev.source_url,
                    title=card.title,
                    event_date=ev.event_date,
                    country_iso2=ev.action_country_iso2,
                    content_sha256=card.content_sha256,
                    untrusted_text=card.untrusted_text,
                    is_adversarial=False,
                    chunks=chunker.chunk_event_card(card.text),
                )
            )
        select_dur = round(time.perf_counter() - t_select_0, 3)

        # Filter already-existing documents before embedding so re-runs skip redundant ONNX work
        new_docs, pre_skipped = await filter_new_documents(conn, doc_records)
        t_embed_0 = time.perf_counter()
        texts_to_embed = [ch.text for rec in new_docs for ch in rec.chunks]
        vectors, embed_dur = await embedder.embed_with_timing(texts_to_embed)
        if not texts_to_embed:
            embed_dur = round(time.perf_counter() - t_embed_0, 4)

        t_load_0 = time.perf_counter()
        events_inserted = await upsert_events_batch(conn, final_events)
        load_counts = await upsert_documents_and_chunks(
            conn,
            records=new_docs,
            embeddings_by_chunk=vectors,
            embed_model=embedder.model_name,
            embed_version=settings.embedding_index_version,
        )
        load_counts.docs_skipped_existing += pre_skipped
        load_dur = round(time.perf_counter() - t_load_0, 3)

        # Freshness lag: finished_at - max(date_added) in events
        async with conn.cursor() as cur:
            await cur.execute("SELECT max(date_added) FROM events")
            max_row = await cur.fetchone()
        finished_at = dt.datetime.now(dt.UTC)
        freshness_min: float | None = None
        if max_row and max_row[0] is not None:
            freshness_min = round((finished_at - max_row[0]).total_seconds() / 60.0, 2)

        docs_per_sec = (len(new_docs) / embed_dur) if embed_dur > 0 and new_docs else 0.0
        funnel = {
            "slots_attempted": fetch_metrics.slots_attempted,
            "slots_ok": fetch_metrics.slots_ok,
            "slots_missing_retry": fetch_metrics.slots_missing_retry,
            "slots_missing_permanent": fetch_metrics.slots_missing_permanent,
            "md5_failures": fetch_metrics.md5_failures,
            "bytes_downloaded": fetch_metrics.bytes_downloaded,
            "rows_parsed": rows_parsed,
            "rows_bad": rows_bad,
            "invalid_utf8_count": invalid_utf8,
            "after_significance": sel_stats.after_significance,
            "after_event_id_dedup": sel_stats.after_event_id_dedup,
            "after_content_dedup": sel_stats.after_content_dedup,
            "selected": sel_stats.selected,
            "events_inserted": events_inserted,
            "inserted": load_counts.docs_inserted,
            "chunks_inserted": load_counts.chunks_inserted,
            "skipped_existing": load_counts.docs_skipped_existing,
            "gkg_titles_found": gkg_matched,
        }
        report = build_ingest_report(
            run_id=run_id,
            mode=mode,
            started_at=started_at,
            finished_at=finished_at,
            funnel_counts=funnel,
            token_counts=load_counts.token_counts,
            durations_sec={
                "fetch": fetch_dur,
                "parse": parse_dur,
                "select_and_render": select_dur,
                "embed": embed_dur,
                "load": load_dur,
            },
            docs_per_sec=docs_per_sec,
            freshness_lag_minutes=freshness_min,
        )
        await record_ingestion_run(
            conn,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            funnel=report,
            report_path=report_path,
        )
    return report


async def _run_seed_tenants(*, settings: Settings, report_path: Path | None) -> dict[str, Any]:
    started_at = dt.datetime.now(dt.UTC)
    run_id = f"tenants_seed_{started_at.strftime('%Y%m%dT%H%M%SZ')}"
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    chunker = TokenChunker(embedder.get_tokenizer())
    records = load_tenant_document_records(Path("data/tenant_docs_v2"), chunker)

    async with await psycopg.AsyncConnection.connect(
        settings.database_url_writer.get_secret_value()
    ) as conn:
        new_docs, pre_skipped = await filter_new_documents(conn, records)
        texts = [ch.text for rec in new_docs for ch in rec.chunks]
        vectors, embed_dur = await embedder.embed_with_timing(texts)
        t_load = time.perf_counter()
        counts = await upsert_documents_and_chunks(
            conn,
            records=new_docs,
            embeddings_by_chunk=vectors,
            embed_model=embedder.model_name,
            embed_version=settings.embedding_index_version,
        )
        counts.docs_skipped_existing += pre_skipped
        load_dur = round(time.perf_counter() - t_load, 3)
        finished_at = dt.datetime.now(dt.UTC)

        docs_per_sec = (len(new_docs) / embed_dur) if embed_dur > 0 and new_docs else 0.0
        report = build_ingest_report(
            run_id=run_id,
            mode="seed_tenants",
            started_at=started_at,
            finished_at=finished_at,
            funnel_counts={
                "selected": len(records),
                "inserted": counts.docs_inserted,
                "chunks_inserted": counts.chunks_inserted,
                "skipped_existing": counts.docs_skipped_existing,
            },
            token_counts=[ch.token_count for r in records for ch in r.chunks],
            durations_sec={"embed": embed_dur, "load": load_dur},
            docs_per_sec=docs_per_sec,
        )
        await record_ingestion_run(
            conn,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            funnel=report,
            report_path=report_path,
        )
    return report


async def _run_storage_stats(*, settings: Settings, report_path: Path) -> dict[str, Any]:
    async with await psycopg.AsyncConnection.connect(
        settings.database_url_owner.get_secret_value()
    ) as conn:
        t0 = time.perf_counter()
        async with conn.cursor() as cur:
            await cur.execute("REINDEX INDEX idx_chunks_embedding_hnsw")
            await cur.execute("ANALYZE documents, chunks, events")
        reindex_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    async with await psycopg.AsyncConnection.connect(
        settings.database_url_maint.get_secret_value()
    ) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    (SELECT count(*) FROM documents WHERE deleted_at IS NULL),
                    (SELECT count(*) FROM chunks WHERE deleted_at IS NULL),
                    (SELECT count(*) FROM events),
                    (SELECT max(date_added) FROM events)
                """
            )
            counts_row = await cur.fetchone()
            await cur.execute(
                """
                SELECT relname, pg_total_relation_size(c.oid), pg_relation_size(c.oid)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public'
                  AND relname IN (
                      'documents', 'chunks', 'events',
                      'idx_chunks_embedding_hnsw', 'idx_chunks_tsv_gin', 'idx_chunks_acl_date'
                  )
                ORDER BY relname
                """
            )
            size_rows = await cur.fetchall()

    now = dt.datetime.now(dt.UTC)
    max_date_added = counts_row[3] if counts_row else None
    freshness_lag_min = (
        round((now - max_date_added).total_seconds() / 60.0, 2)
        if max_date_added is not None
        else None
    )
    relations: dict[str, dict[str, float | int]] = {}
    for name, total_b, rel_b in size_rows:
        relations[str(name)] = {
            "total_bytes": int(total_b),
            "total_mb": round(int(total_b) / (1000 * 1000), 3),
            "relation_bytes": int(rel_b),
        }

    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "ingest_run",
        "mode": "storage_stats",
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "row_counts": {
            "documents": int(counts_row[0]) if counts_row else 0,
            "chunks": int(counts_row[1]) if counts_row else 0,
            "events": int(counts_row[2]) if counts_row else 0,
        },
        "hnsw_reindex_ms": reindex_ms,
        "freshness_lag_minutes": freshness_lag_min,
        "relations": relations,
    }

    def _save() -> None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    await asyncio.to_thread(_save)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GDELT & tenant ingestion CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_backfill = sub.add_parser("backfill", help="Backfill last N hours of 15-min GDELT slots")
    p_backfill.add_argument("--hours", type=int, default=72)
    p_backfill.add_argument("--report", type=Path, default=None)

    p_live = sub.add_parser("live", help="Ingest latest GDELT slot plus recoverable gaps")
    p_live.add_argument("--report", type=Path, default=None)

    p_tenants = sub.add_parser("seed-tenants", help="Load frozen synthetic tenant docs")
    p_tenants.add_argument("--report", type=Path, default=None)

    p_demo = sub.add_parser(
        "seed-demo", help="Load tenant docs + bounded GDELT slice for free-tier demo"
    )
    p_demo.add_argument("--max-events", type=int, default=1500)
    p_demo.add_argument("--hours", type=int, default=24)
    p_demo.add_argument("--tenants-only", action="store_true")
    p_demo.add_argument("--report", type=Path, default=None)

    p_stats = sub.add_parser("storage-stats", help="Measure table/index sizes and HNSW build time")
    p_stats.add_argument(
        "--report", type=Path, default=Path("reports/ingest/phase1_storage_stats.json")
    )

    args = parser.parse_args(argv)
    settings = Settings()

    if args.cmd == "backfill":
        res = asyncio.run(
            _run_gdelt_ingest(
                settings=settings, mode="backfill", hours=args.hours, report_path=args.report
            )
        )
    elif args.cmd == "live":
        res = asyncio.run(
            _run_gdelt_ingest(settings=settings, mode="live", hours=1, report_path=args.report)
        )
        if settings.db_storage_limit_mb > 0:

            async def _enforce() -> dict[str, Any]:
                async with await psycopg.AsyncConnection.connect(
                    settings.database_url_maint.get_secret_value()
                ) as maint_conn:
                    return await enforce_storage_budget(
                        maint_conn,
                        limit_mb=settings.db_storage_limit_mb,
                        alarm_pct=settings.db_storage_alarm_pct,
                        retention_days=settings.retention_days,
                    )

            res["storage_budget"] = asyncio.run(_enforce())
    elif args.cmd == "seed-tenants":
        res = asyncio.run(_run_seed_tenants(settings=settings, report_path=args.report))
    elif args.cmd == "seed-demo":
        demo_cfg = settings.model_copy(update={"ingest_max_events_total": max(1, args.max_events)})
        tenant_res = asyncio.run(_run_seed_tenants(settings=demo_cfg, report_path=None))
        gdelt_res: dict[str, Any] | None = None
        if not args.tenants_only:
            gdelt_res = asyncio.run(
                _run_gdelt_ingest(
                    settings=demo_cfg, mode="backfill", hours=args.hours, report_path=None
                )
            )
        budget_res: dict[str, Any] | None = None
        if demo_cfg.db_storage_limit_mb > 0:

            async def _enforce_demo() -> dict[str, Any]:
                async with await psycopg.AsyncConnection.connect(
                    demo_cfg.database_url_maint.get_secret_value()
                ) as maint_conn:
                    return await enforce_storage_budget(
                        maint_conn,
                        limit_mb=demo_cfg.db_storage_limit_mb,
                        alarm_pct=demo_cfg.db_storage_alarm_pct,
                        retention_days=demo_cfg.retention_days,
                    )

            budget_res = asyncio.run(_enforce_demo())
        res = {
            "kind": "seed_demo",
            "tenants": tenant_res,
            "gdelt": gdelt_res,
            "storage_budget": budget_res,
        }
        if args.report is not None:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    else:
        res = asyncio.run(_run_storage_stats(settings=settings, report_path=args.report))

    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

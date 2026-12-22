"""Retention enforcement for GDELT cards, expired artifacts, and old checkpoints."""

from __future__ import annotations

import datetime as dt
import hashlib
import time
from typing import Any

import psycopg

from gdelt_intel.logging import get_logger

_logger = get_logger("gdelt_intel.governance.retention")


async def run_retention_sweep(
    maint_conn: psycopg.AsyncConnection[Any],
    *,
    retention_days: int = 30,
    checkpoint_ttl_hours: int = 168,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Purge aged `gdelt_event` cards, expired `artifacts`, and expired LangGraph checkpoints."""
    t0 = time.perf_counter()
    cutoff_date = dt.datetime.now(dt.UTC).date() - dt.timedelta(days=retention_days)
    ckpt_cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(hours=checkpoint_ttl_hours)
    now_utc = dt.datetime.now(dt.UTC)

    docs_deleted = 0
    chunks_deleted = 0
    artifacts_deleted = 0
    ckpt_threads_deleted = 0

    async with maint_conn.transaction():
        async with maint_conn.cursor() as cur:
            if dry_run:
                await cur.execute(
                    """
                    SELECT COUNT(*) FROM documents
                    WHERE source_type = 'gdelt_event'
                      AND event_date IS NOT NULL
                      AND event_date < %s
                    """,
                    (cutoff_date,),
                )
                row = await cur.fetchone()
                docs_deleted = int(row[0]) if row else 0

                await cur.execute(
                    "SELECT COUNT(*) FROM artifacts WHERE expires_at < %s",
                    (now_utc,),
                )
                row = await cur.fetchone()
                artifacts_deleted = int(row[0]) if row else 0

                await cur.execute(
                    """
                    SELECT COUNT(*) FROM (
                        SELECT thread_id
                        FROM checkpoints
                        GROUP BY thread_id
                        HAVING MAX(created_at) < %s
                    ) AS expired_threads
                    """,
                    (ckpt_cutoff,),
                )
                row = await cur.fetchone()
                ckpt_threads_deleted = int(row[0]) if row else 0
            else:
                await cur.execute(
                    """
                    SELECT doc_id FROM documents
                    WHERE source_type = 'gdelt_event'
                      AND event_date IS NOT NULL
                      AND event_date < %s
                    """,
                    (cutoff_date,),
                )
                expired_doc_ids = [r[0] for r in await cur.fetchall()]
                if expired_doc_ids:
                    await cur.execute(
                        "DELETE FROM chunks WHERE doc_id = ANY(%s)",
                        (expired_doc_ids,),
                    )
                    chunks_deleted = cur.rowcount or 0
                    await cur.execute(
                        "DELETE FROM documents WHERE doc_id = ANY(%s)",
                        (expired_doc_ids,),
                    )
                    docs_deleted = cur.rowcount or 0

                await cur.execute("DELETE FROM artifacts WHERE expires_at < %s", (now_utc,))
                artifacts_deleted = cur.rowcount or 0

                await cur.execute(
                    """
                    SELECT thread_id
                    FROM checkpoints
                    GROUP BY thread_id
                    HAVING MAX(created_at) < %s
                    """,
                    (ckpt_cutoff,),
                )
                old_threads = [str(r[0]) for r in await cur.fetchall()]
                if old_threads:
                    await cur.execute(
                        "DELETE FROM checkpoint_writes WHERE thread_id = ANY(%s)",
                        (old_threads,),
                    )
                    await cur.execute(
                        "DELETE FROM checkpoint_blobs WHERE thread_id = ANY(%s)",
                        (old_threads,),
                    )
                    await cur.execute(
                        "DELETE FROM checkpoints WHERE thread_id = ANY(%s)",
                        (old_threads,),
                    )
                    ckpt_threads_deleted = cur.rowcount or len(old_threads)
                    await cur.execute(
                        "DELETE FROM threads WHERE thread_id::text = ANY(%s)",
                        (old_threads,),
                    )

                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                await cur.execute(
                    """
                    INSERT INTO audit_log (
                        trace_id, tenant_id, role, user_hash, actor, action,
                        method, tool, args_sha256, decision, reason, latency_ms,
                        result_bytes, offloaded
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        "retention-sweep",
                        "system",
                        "restricted",
                        hashlib.sha256(b"retention_job").hexdigest(),
                        "app_maint",
                        "retention_sweep",
                        "governance/retention",
                        None,
                        hashlib.sha256(
                            f"{retention_days}:{checkpoint_ttl_hours}".encode()
                        ).hexdigest(),
                        "allow",
                        (
                            f"docs={docs_deleted},artifacts={artifacts_deleted},"
                            f"ckpt_threads={ckpt_threads_deleted}"
                        ),
                        elapsed_ms,
                        0,
                        False,
                    ),
                )

    return {
        "retention_days": retention_days,
        "checkpoint_ttl_hours": checkpoint_ttl_hours,
        "dry_run": dry_run,
        "gdelt_documents_deleted": docs_deleted,
        "gdelt_chunks_deleted": chunks_deleted,
        "artifacts_deleted": artifacts_deleted,
        "checkpoint_threads_deleted": ckpt_threads_deleted,
        "events_preserved": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


async def _measure_database_mb(conn: psycopg.AsyncConnection[Any]) -> float:
    async with conn.cursor() as cur:
        await cur.execute("SELECT pg_database_size(current_database())::bigint")
        row = await cur.fetchone()
    byte_count = int(row[0]) if row and row[0] is not None else 0
    return round(byte_count / (1024.0 * 1024.0), 3)


async def enforce_storage_budget(
    maint_conn: psycopg.AsyncConnection[Any],
    *,
    limit_mb: int = 1024,
    alarm_pct: float = 80.0,
    target_pct: float = 70.0,
    retention_days: int = 14,
    batch_size: int = 500,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Check DB size against free-tier limit, alarm at `alarm_pct`, and prune oldest GDELT cards."""
    used_before = await _measure_database_mb(maint_conn)
    retention_summary = await run_retention_sweep(
        maint_conn,
        retention_days=retention_days,
        dry_run=dry_run,
    )
    used_after_retention = await _measure_database_mb(maint_conn)
    usage_pct = round((used_after_retention / limit_mb) * 100.0, 2) if limit_mb > 0 else 0.0
    alarm_triggered = limit_mb > 0 and usage_pct >= alarm_pct
    if alarm_triggered:
        _logger.warning(
            "storage_budget_alarm",
            used_mb=used_after_retention,
            limit_mb=limit_mb,
            usage_pct=usage_pct,
            alarm_pct=alarm_pct,
        )

    pruned_docs = 0
    pruned_chunks = 0
    used_final = used_after_retention
    target_mb = (limit_mb * (target_pct / 100.0)) if limit_mb > 0 else 0.0

    if alarm_triggered and not dry_run:
        for _ in range(200):
            if used_final <= target_mb:
                break
            async with maint_conn.transaction():
                async with maint_conn.cursor() as cur:
                    await cur.execute(
                        """
                        SELECT doc_id FROM documents
                        WHERE source_type = 'gdelt_event'
                        ORDER BY event_date ASC NULLS FIRST, created_at ASC
                        LIMIT %s
                        """,
                        (max(1, batch_size),),
                    )
                    old_doc_ids = [r[0] for r in await cur.fetchall()]
                    if not old_doc_ids:
                        break
                    await cur.execute(
                        "DELETE FROM chunks WHERE doc_id = ANY(%s)",
                        (old_doc_ids,),
                    )
                    pruned_chunks += cur.rowcount or 0
                    await cur.execute(
                        "DELETE FROM documents WHERE doc_id = ANY(%s)",
                        (old_doc_ids,),
                    )
                    pruned_docs += cur.rowcount or len(old_doc_ids)
            used_final = await _measure_database_mb(maint_conn)

    return {
        "limit_mb": limit_mb,
        "alarm_pct": alarm_pct,
        "target_pct": target_pct,
        "used_mb_before": used_before,
        "used_mb_after": used_final,
        "usage_pct": round((used_final / limit_mb) * 100.0, 2) if limit_mb > 0 else 0.0,
        "alarm_triggered": alarm_triggered,
        "pruned_docs": pruned_docs,
        "pruned_chunks": pruned_chunks,
        "tenant_docs_preserved": True,
        "events_preserved": True,
        "dry_run": dry_run,
        "retention_summary": retention_summary,
    }

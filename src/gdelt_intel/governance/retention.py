"""Retention enforcement for GDELT cards, expired artifacts, and old checkpoints (§P7.2)."""

from __future__ import annotations

import datetime as dt
import hashlib
import time
from typing import Any

import psycopg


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
                    "SELECT COUNT(DISTINCT thread_id) FROM checkpoints WHERE created_at < %s",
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
                    "SELECT DISTINCT thread_id FROM checkpoints WHERE created_at < %s",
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

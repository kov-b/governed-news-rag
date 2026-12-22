"""Tenant document upload, soft delete with cache/artifact propagation, and hard delete."""

from __future__ import annotations

import datetime as dt
import hashlib
import time
import uuid
from contextlib import nullcontext
from typing import Any

import psycopg
import redis.asyncio as aioredis

from gdelt_intel.agent.checkpoint import open_checkpointer
from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.config import Settings
from gdelt_intel.governance.pii import PiiPolicy, redact_pii, scan_pii
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks

MAX_UPLOAD_BYTES = 65_536


class DocumentValidationError(ValueError):
    """Raised when an uploaded admin document fails size, ACL, or PII rejection policy."""


async def upload_tenant_document(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    auth_ctx: RequestAuthContext,
    user_hash: str,
    title: str,
    content: str,
    access_role: Role,
    country_iso2: str | None = None,
    event_date: dt.date | None = None,
    source_uri: str = "",
    embedder: EmbedderProtocol,
    dual_write_embedder: EmbedderProtocol | None = None,
    embed_version: str = "v1",
    pii_policy: PiiPolicy = "flag",
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> dict[str, Any]:
    """Chunk, embed, PII-scan, persist, bump cache epoch, and audit a tenant document."""
    t0 = time.perf_counter()
    raw_bytes = content.encode("utf-8")
    if not content.strip() or len(raw_bytes) > max_bytes:
        raise DocumentValidationError(f"Document content must be 1..{max_bytes} UTF-8 bytes")

    findings = scan_pii(content)
    stored_text = content
    if findings and pii_policy == "reject":
        kinds = sorted({f.kind for f in findings})
        raise DocumentValidationError(f"Document rejected due to PII policy ({','.join(kinds)})")
    if findings and pii_policy == "redact":
        stored_text, findings = redact_pii(content)

    clean_title = title.strip()[:200]
    if not clean_title:
        raise DocumentValidationError("Document title must be non-empty")

    content_sha = hashlib.sha256(
        f"{auth_ctx.tenant_id}:{access_role}:{clean_title}:{stored_text}".encode()
    ).hexdigest()
    doc_id = uuid.uuid5(uuid.NAMESPACE_URL, f"admin:{auth_ctx.tenant_id}:{content_sha}")

    text_chunks = TokenChunker(
        tokenizer=embedder.get_tokenizer(),
        max_tokens=512,
        overlap_tokens=64,
    ).chunk_document(stored_text)
    chunk_texts = [c.text for c in text_chunks]
    vecs_v1 = await embedder.embed_texts(chunk_texts)
    vecs_v2 = (
        await dual_write_embedder.embed_texts(chunk_texts)
        if dual_write_embedder is not None
        else None
    )

    record = DocumentRecord(
        doc_id=doc_id,
        tenant_id=auth_ctx.tenant_id,
        access_role=access_role,
        source_type="tenant_doc",
        source_uri=source_uri.strip() or f"admin://{auth_ctx.tenant_id}/{doc_id}",
        title=clean_title,
        event_date=event_date or dt.datetime.now(dt.UTC).date(),
        country_iso2=country_iso2.strip().upper()[:2] if country_iso2 else None,
        content_sha256=content_sha,
        untrusted_text=False,
        is_adversarial=False,
        chunks=text_chunks,
    )

    counts = await upsert_documents_and_chunks(
        writer_conn,
        records=[record],
        embeddings_by_chunk=vecs_v1,
        embed_model=embedder.model_name,
        embed_version=embed_version,
        embeddings_v2_by_chunk=vecs_v2,
        embed_model_v2=dual_write_embedder.model_name if dual_write_embedder is not None else None,
    )

    chunk_ids = [str(uuid.uuid5(doc_id, f"chunk:{c.chunk_index}")) for c in text_chunks]
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE tenants SET cache_epoch = cache_epoch + 1
                WHERE tenant_id = %s
                RETURNING cache_epoch
                """,
                (auth_ctx.tenant_id,),
            )
            epoch_row = await cur.fetchone()
            new_epoch = int(epoch_row[0]) if epoch_row is not None else 1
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
                    f"upload-{doc_id.hex[:12]}",
                    auth_ctx.tenant_id,
                    auth_ctx.role,
                    user_hash,
                    "admin_api",
                    "admin_upload_document",
                    "POST /admin/documents",
                    None,
                    content_sha,
                    "allow",
                    f"chunks={counts.chunks_inserted},pii={len(findings)},policy={pii_policy}",
                    elapsed_ms,
                    len(raw_bytes),
                    False,
                ),
            )

    return {
        "doc_id": str(doc_id),
        "chunk_ids": chunk_ids,
        "tenant_id": auth_ctx.tenant_id,
        "access_role": access_role,
        "docs_inserted": counts.docs_inserted,
        "chunks_inserted": counts.chunks_inserted,
        "pii_findings": [{"kind": f.kind, "masked_preview": f.masked_preview} for f in findings],
        "pii_policy": pii_policy,
        "dual_written_v2": dual_write_embedder is not None,
        "cache_epoch": new_epoch,
        "elapsed_ms": elapsed_ms,
    }


async def purge_deleted_chunks_from_checkpoints(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    tenant_id: str,
    deleted_chunk_ids: list[str],
    checkpoint_settings: Settings | None = None,
    checkpointer: Any | None = None,
) -> int:
    """Purge checkpointed turns and summaries whose cited chunks belong to soft-deleted docs."""
    target_ids = {str(cid) for cid in deleted_chunk_ids if cid}
    if not target_ids:
        return 0
    if checkpointer is None and checkpoint_settings is None:
        return 0

    thread_ids: list[str] = []
    async with writer_conn.cursor() as cur:
        await cur.execute(
            "SELECT thread_id::text FROM threads WHERE tenant_id = %s",
            (tenant_id,),
        )
        thread_ids.extend(str(r[0]) for r in await cur.fetchall())

    purged_total = 0
    saver_cm: Any = (
        nullcontext(checkpointer)
        if checkpointer is not None
        else open_checkpointer(checkpoint_settings)  # type: ignore[arg-type]
    )
    async with saver_cm as saver:
        for tid in thread_ids:
            cfg_dict = {"configurable": {"thread_id": tid, "checkpoint_ns": ""}}
            snap = await saver.aget_tuple(cfg_dict)
            if snap is None:
                continue
            ckpt = dict(snap.checkpoint)
            channel_vals = dict(ckpt.get("channel_values") or {})
            turns = list(channel_vals.get("recent_turns") or [])
            summary = dict(channel_vals.get("history_summary") or {})

            kept_turns: list[dict[str, Any]] = []
            removed = 0
            for turn in turns:
                cited = {str(x) for x in (turn.get("cited_chunk_ids") or [])}
                if cited & target_ids:
                    removed += 1
                    continue
                kept_turns.append(turn)

            summary_cited = {str(x) for x in (summary.get("cited_chunk_ids") or [])}
            summary_dirty = bool(summary_cited & target_ids)
            if removed == 0 and not summary_dirty:
                continue

            purged_total += removed
            channel_vals["recent_turns"] = kept_turns
            if summary_dirty:
                channel_vals["history_summary"] = {}
            ckpt["channel_values"] = channel_vals

            if hasattr(saver, "adelete_thread"):
                await saver.adelete_thread(tid)
            if kept_turns or summary:
                versions = {k: v for k, v in dict(ckpt.get("channel_versions") or {}).items()}
                if kept_turns and "recent_turns" not in versions:
                    versions["recent_turns"] = "purge-1"
                if summary and not summary_dirty and "history_summary" not in versions:
                    versions["history_summary"] = "purge-1"
                ckpt["channel_versions"] = versions
                await saver.aput(
                    {"configurable": {"thread_id": tid, "checkpoint_ns": ""}},
                    ckpt,
                    dict(snap.metadata or {"source": "purge", "step": 0, "parents": {}}),
                    versions,
                )
    return purged_total


async def soft_delete_document(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    doc_id: uuid.UUID,
    auth_ctx: RequestAuthContext,
    user_hash: str,
    redis_client: aioredis.Redis | None = None,
    checkpoint_settings: Settings | None = None,
    checkpointer: Any | None = None,
) -> dict[str, Any]:
    """Soft-delete document/chunks, bump tenant cache epoch, purge cache & derived artifacts."""
    t0 = time.perf_counter()
    found = False
    chunk_ids: list[str] = []
    artifacts_purged = 0
    new_epoch = 1

    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                SELECT doc_id FROM documents
                WHERE doc_id = %s AND tenant_id = %s AND deleted_at IS NULL
                """,
                (doc_id, auth_ctx.tenant_id),
            )
            doc_row = await cur.fetchone()
            if doc_row is not None:
                found = True
                await cur.execute(
                    "SELECT chunk_id::text FROM chunks WHERE doc_id = %s AND tenant_id = %s",
                    (doc_id, auth_ctx.tenant_id),
                )
                chunk_ids = [str(r[0]) for r in await cur.fetchall()]
                await cur.execute(
                    "UPDATE chunks SET deleted_at = now() WHERE doc_id = %s AND tenant_id = %s",
                    (doc_id, auth_ctx.tenant_id),
                )
                await cur.execute(
                    "UPDATE documents SET deleted_at = now() WHERE doc_id = %s AND tenant_id = %s",
                    (doc_id, auth_ctx.tenant_id),
                )
                await cur.execute(
                    """
                    UPDATE tenants SET cache_epoch = cache_epoch + 1
                    WHERE tenant_id = %s
                    RETURNING cache_epoch
                    """,
                    (auth_ctx.tenant_id,),
                )
                ep_row = await cur.fetchone()
                new_epoch = int(ep_row[0]) if ep_row is not None else 1

                needles = [str(doc_id), *chunk_ids]
                await cur.execute(
                    "SELECT artifact_id, payload::text FROM artifacts WHERE tenant_id = %s",
                    (auth_ctx.tenant_id,),
                )
                art_rows = await cur.fetchall()
                to_purge = [
                    r[0] for r in art_rows if any(needle in str(r[1]) for needle in needles)
                ]
                if to_purge:
                    await cur.execute(
                        "DELETE FROM artifacts WHERE artifact_id = ANY(%s)",
                        (to_purge,),
                    )
                    artifacts_purged = cur.rowcount or len(to_purge)

    redis_keys_deleted = 0
    if found and redis_client is not None:
        keys = [k async for k in redis_client.scan_iter(match=f"sc:v1:{auth_ctx.tenant_id}:*")]
        if keys:
            redis_keys_deleted = int(await redis_client.delete(*keys))

    checkpoint_turns_purged = 0
    if found and chunk_ids and (checkpointer is not None or checkpoint_settings is not None):
        checkpoint_turns_purged = await purge_deleted_chunks_from_checkpoints(
            writer_conn,
            tenant_id=auth_ctx.tenant_id,
            deleted_chunk_ids=chunk_ids,
            checkpoint_settings=checkpoint_settings,
            checkpointer=checkpointer,
        )

    invisible_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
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
                    f"del-{doc_id.hex[:12]}",
                    auth_ctx.tenant_id,
                    auth_ctx.role,
                    user_hash,
                    "admin_api",
                    "admin_delete_document",
                    "DELETE /admin/documents",
                    None,
                    hashlib.sha256(str(doc_id).encode("utf-8")).hexdigest(),
                    "allow" if found else "deny",
                    (
                        f"soft_deleted,epoch={new_epoch},artifacts_purged={artifacts_purged}"
                        if found
                        else "not_found_or_forbidden"
                    ),
                    invisible_ms,
                    0,
                    False,
                ),
            )

    return {
        "found": found,
        "doc_id": str(doc_id),
        "tenant_id": auth_ctx.tenant_id,
        "soft_deleted": found,
        "cache_epoch": new_epoch,
        "chunk_ids": chunk_ids,
        "artifacts_purged": artifacts_purged,
        "redis_keys_deleted": redis_keys_deleted,
        "checkpoint_turns_purged": checkpoint_turns_purged,
        "delete_to_invisible_ms": invisible_ms,
    }


async def hard_delete_documents(
    maint_conn: psycopg.AsyncConnection[Any],
    *,
    tenant_id: str | None = None,
    doc_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Permanently purge soft-deleted documents/chunks and verify zero text in checkpoints (S9)."""
    t0 = time.perf_counter()
    where_clauses = ["deleted_at IS NOT NULL"]
    params: list[Any] = []
    if tenant_id is not None:
        where_clauses.append("tenant_id = %s")
        params.append(tenant_id)
    if doc_id is not None:
        where_clauses.append("doc_id = %s")
        params.append(doc_id)
    where_sql = " AND ".join(where_clauses)

    target_texts: list[str] = []
    chunks_deleted = 0
    docs_deleted = 0
    checkpoint_text_leaks = 0

    async with maint_conn.transaction():
        async with maint_conn.cursor() as cur:
            await cur.execute(
                f"SELECT text FROM chunks WHERE {where_sql}",  # noqa: S608
                tuple(params),
            )
            target_texts = [
                str(r[0])[:64] for r in await cur.fetchall() if len(str(r[0]).strip()) >= 16
            ]

            await cur.execute(
                f"DELETE FROM chunks WHERE {where_sql}",  # noqa: S608
                tuple(params),
            )
            chunks_deleted = cur.rowcount or 0

            await cur.execute(
                f"DELETE FROM documents WHERE {where_sql}",  # noqa: S608
                tuple(params),
            )
            docs_deleted = cur.rowcount or 0

            if target_texts:
                await cur.execute("SELECT checkpoint::text FROM checkpoints")
                ckpt_texts = [str(r[0]) for r in await cur.fetchall()]
                await cur.execute("SELECT blob FROM checkpoint_blobs WHERE blob IS NOT NULL")
                blob_bytes = [bytes(r[0]) for r in await cur.fetchall()]
                for probe in target_texts:
                    probe_b = probe.encode("utf-8")
                    if any(probe in ct for ct in ckpt_texts) or any(
                        probe_b in bb for bb in blob_bytes
                    ):
                        checkpoint_text_leaks += 1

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
                    "hard-delete",
                    tenant_id or "system",
                    "restricted",
                    hashlib.sha256(b"hard_delete_job").hexdigest(),
                    "app_maint",
                    "hard_delete_documents",
                    "governance/lifecycle",
                    None,
                    hashlib.sha256(f"{tenant_id}:{doc_id}".encode()).hexdigest(),
                    "allow",
                    f"docs={docs_deleted},chunks={chunks_deleted},ckpt_leaks={checkpoint_text_leaks}",
                    elapsed_ms,
                    0,
                    False,
                ),
            )

    return {
        "documents_deleted": docs_deleted,
        "chunks_deleted": chunks_deleted,
        "checkpoint_text_leaks": checkpoint_text_leaks,
        "hard_delete_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }

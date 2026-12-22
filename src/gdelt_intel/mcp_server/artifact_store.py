"""Tenant-bound artifact offloading (>4 KB) and RLS-enforced retrieval."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Any

import psycopg

from gdelt_intel.auth.context import RequestAuthContext, compute_owner_user_hash
from gdelt_intel.db.rls import tenant_tx

_PREVIEW_MAX_BYTES = 1024
_DEFAULT_TTL_SECONDS = 3600


def _build_valid_json_preview(
    *,
    payload: dict[str, Any],
    handle: str,
    size_bytes: int,
) -> dict[str, Any]:
    """Build a bounded <= 1,024-byte valid JSON offload envelope without slicing JSON text."""
    list_key = (
        "items"
        if isinstance(payload.get("items"), list)
        else ("buckets" if isinstance(payload.get("buckets"), list) else None)
    )
    items: list[Any] = list(payload[list_key]) if list_key is not None else []
    item_count = len(items)

    preview_items: list[Any] = []
    for candidate in items:
        trial_list = [*preview_items, candidate]
        trial_env = {
            "truncated": True,
            "handle": handle,
            "size_bytes": size_bytes,
            "item_count": item_count,
            "preview": trial_list,
        }
        if (
            len(json.dumps(trial_env, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
            <= _PREVIEW_MAX_BYTES
        ):
            preview_items = trial_list
        else:
            break

    envelope: dict[str, Any] = {
        "truncated": True,
        "handle": handle,
        "size_bytes": size_bytes,
        "item_count": item_count,
        "preview": preview_items,
    }
    if (
        len(json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
        > _PREVIEW_MAX_BYTES
    ):
        envelope["preview"] = []
    return envelope


async def maybe_offload_payload(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    payload: dict[str, Any],
    auth_ctx: RequestAuthContext,
    user_hash: str | None = None,
    max_bytes: int = 4096,
    ttl_seconds: int = _DEFAULT_TTL_SECONDS,
    shared: bool = False,
) -> tuple[dict[str, Any], int, bool]:
    """Persist full payload into `artifacts` when serialized size exceeds `max_bytes`."""
    del user_hash  # Always bind owner_user_hash to canonical (tenant_id, user_id) for RLS.
    raw_bytes = json.dumps(
        payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    size_bytes = len(raw_bytes)
    if size_bytes <= max_bytes:
        return payload, size_bytes, False

    artifact_id = uuid.uuid4()
    digest = hashlib.sha256(raw_bytes).hexdigest()
    expires_at = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=ttl_seconds)
    owner_hash = compute_owner_user_hash(auth_ctx)

    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO artifacts (
                    artifact_id,
                    tenant_id,
                    access_role,
                    owner_user_hash,
                    shared,
                    payload,
                    sha256,
                    size_bytes,
                    expires_at
                )
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                """,
                (
                    artifact_id,
                    auth_ctx.tenant_id,
                    auth_ctx.role,
                    owner_hash,
                    shared,
                    raw_bytes.decode("utf-8"),
                    digest,
                    size_bytes,
                    expires_at,
                ),
            )

    handle = f"artifact://{artifact_id}"
    envelope = _build_valid_json_preview(payload=payload, handle=handle, size_bytes=size_bytes)
    envelope_bytes = len(
        json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    return envelope, envelope_bytes, True


async def read_artifact(
    reader_conn: psycopg.AsyncConnection[Any],
    *,
    artifact_id: uuid.UUID,
    auth_ctx: RequestAuthContext,
) -> dict[str, Any] | None:
    """Read owner-bound/shared unexpired artifact under `tenant_tx`; identical None on deny."""
    owner_hash = compute_owner_user_hash(auth_ctx)
    async with tenant_tx(reader_conn, auth_ctx):
        async with reader_conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload, sha256, size_bytes, expires_at
                FROM artifacts
                WHERE artifact_id = %s
                  AND expires_at > now()
                  AND (shared = true OR owner_user_hash = %s)
                """,
                (artifact_id, owner_hash),
            )
            row = await cur.fetchone()

    if row is None:
        return None

    payload_obj = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    return {
        "uri": f"artifact://{artifact_id}",
        "sha256": str(row[1]),
        "size_bytes": int(row[2]),
        "expires_at": row[3].isoformat() if hasattr(row[3], "isoformat") else str(row[3]),
        "payload": payload_obj,
    }


async def cleanup_expired_artifacts(writer_conn: psycopg.AsyncConnection[Any]) -> int:
    """Delete expired artifact rows so temporary offload storage stays bounded."""
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute("DELETE FROM artifacts WHERE expires_at <= now()")
            return max(0, int(cur.rowcount or 0))

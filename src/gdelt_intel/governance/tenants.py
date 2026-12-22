"""Tenant provisioning and full multi-store offboarding helpers."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import psycopg
import redis.asyncio as aioredis

from gdelt_intel.auth.context import Role
from gdelt_intel.auth.tokens import mint_token


async def provision_tenant(
    maint_conn: psycopg.AsyncConnection[Any],
    *,
    tenant_id: str,
    display_name: str,
    sample_role: Role = "analyst",
    sample_user_id: str = "tenant-bootstrap-user",
    issuer: str = "https://auth.local.gdelt-intel.dev",
    audience_api: str = "api://gdelt-intel",
    private_key_path: Path | None = None,
    jwks_path: Path | None = None,
    ttl_sec: int = 900,
) -> dict[str, Any]:
    """Create or update a tenant record and optionally mint a sample API token."""
    clean_id = tenant_id.strip()
    if not clean_id or clean_id in {"global_public", "system"}:
        raise ValueError(f"Reserved or invalid tenant_id: {tenant_id!r}")

    async with maint_conn.transaction():
        async with maint_conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO tenants (tenant_id, display_name, cache_epoch)
                VALUES (%s, %s, 1)
                ON CONFLICT (tenant_id) DO UPDATE SET display_name = EXCLUDED.display_name
                RETURNING cache_epoch
                """,
                (clean_id, display_name.strip() or clean_id),
            )
            row = await cur.fetchone()
            epoch = int(row[0]) if row else 1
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
                    f"prov-{clean_id[:20]}",
                    clean_id,
                    "restricted",
                    hashlib.sha256(clean_id.encode("utf-8")).hexdigest(),
                    "app_maint",
                    "tenant_provision",
                    "scripts/provision_tenant",
                    None,
                    hashlib.sha256(f"{clean_id}:{display_name}".encode()).hexdigest(),
                    "allow",
                    f"cache_epoch={epoch}",
                    0.0,
                    0,
                    False,
                ),
            )

    sample_token: str | None = None
    if private_key_path is not None and jwks_path is not None:
        sample_token = mint_token(
            tenant_id=clean_id,
            role=sample_role,
            user_id=sample_user_id,
            audience=audience_api,
            issuer=issuer,
            private_key_path=private_key_path,
            jwks_path=jwks_path,
            ttl_sec=ttl_sec,
        )

    return {
        "tenant_id": clean_id,
        "display_name": display_name,
        "cache_epoch": epoch,
        "roles": ["public", "analyst", "restricted"],
        "sample_token": sample_token,
    }


async def offboard_tenant(
    maint_conn: psycopg.AsyncConnection[Any],
    *,
    tenant_id: str,
    redis_client: aioredis.Redis | None = None,
    delete_tenant_row: bool = True,
) -> dict[str, Any]:
    """Erase all tenant rows across chunks, documents, artifacts, checkpoints, and Redis."""
    clean_id = tenant_id.strip()
    if not clean_id or clean_id in {"global_public", "system"}:
        raise ValueError(f"Refusing to offboard protected tenant: {tenant_id!r}")

    escaped_tenant = clean_id.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    thread_prefix = f"{escaped_tenant}:%"
    async with maint_conn.transaction():
        async with maint_conn.cursor() as cur:
            await cur.execute(
                "SELECT thread_id::text FROM threads WHERE tenant_id = %s",
                (clean_id,),
            )
            owned_thread_ids = [str(r[0]) for r in await cur.fetchall()]

            await cur.execute("DELETE FROM chunks WHERE tenant_id = %s", (clean_id,))
            chunks_deleted = cur.rowcount or 0
            await cur.execute("DELETE FROM documents WHERE tenant_id = %s", (clean_id,))
            docs_deleted = cur.rowcount or 0
            await cur.execute("DELETE FROM artifacts WHERE tenant_id = %s", (clean_id,))
            artifacts_deleted = cur.rowcount or 0

            await cur.execute(
                "DELETE FROM checkpoint_writes WHERE thread_id LIKE %s ESCAPE '\\'",
                (thread_prefix,),
            )
            await cur.execute(
                "DELETE FROM checkpoint_blobs WHERE thread_id LIKE %s ESCAPE '\\'",
                (thread_prefix,),
            )
            await cur.execute(
                "DELETE FROM checkpoints WHERE thread_id LIKE %s ESCAPE '\\'",
                (thread_prefix,),
            )
            ckpts_deleted = cur.rowcount or 0

            if owned_thread_ids:
                await cur.execute(
                    "DELETE FROM checkpoint_writes WHERE thread_id = ANY(%s)",
                    (owned_thread_ids,),
                )
                await cur.execute(
                    "DELETE FROM checkpoint_blobs WHERE thread_id = ANY(%s)",
                    (owned_thread_ids,),
                )
                await cur.execute(
                    "DELETE FROM checkpoints WHERE thread_id = ANY(%s)",
                    (owned_thread_ids,),
                )
                ckpts_deleted += cur.rowcount or 0
            await cur.execute("DELETE FROM threads WHERE tenant_id = %s", (clean_id,))

            tenant_deleted = False
            if delete_tenant_row:
                await cur.execute("DELETE FROM tenants WHERE tenant_id = %s", (clean_id,))
                tenant_deleted = (cur.rowcount or 0) > 0
            else:
                await cur.execute(
                    "UPDATE tenants SET cache_epoch = cache_epoch + 1 WHERE tenant_id = %s",
                    (clean_id,),
                )

            await cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM documents WHERE tenant_id = %s),
                    (SELECT COUNT(*) FROM chunks WHERE tenant_id = %s),
                    (SELECT COUNT(*) FROM artifacts WHERE tenant_id = %s),
                    (SELECT COUNT(*) FROM threads WHERE tenant_id = %s),
                    (SELECT COUNT(*) FROM checkpoints WHERE thread_id LIKE %s ESCAPE '\\')
                """,
                (clean_id, clean_id, clean_id, clean_id, thread_prefix),
            )
            rem = await cur.fetchone()
            remaining_rows = sum(int(x) for x in rem) if rem else 0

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
                    f"offb-{clean_id[:20]}",
                    clean_id,
                    "restricted",
                    hashlib.sha256(clean_id.encode("utf-8")).hexdigest(),
                    "app_maint",
                    "tenant_offboard",
                    "scripts/offboard_tenant",
                    None,
                    hashlib.sha256(clean_id.encode("utf-8")).hexdigest(),
                    "allow",
                    (
                        f"docs={docs_deleted},chunks={chunks_deleted},"
                        f"artifacts={artifacts_deleted},remaining={remaining_rows}"
                    ),
                    0.0,
                    0,
                    False,
                ),
            )

    redis_keys_deleted = 0
    if redis_client is not None:
        cache_keys = [k async for k in redis_client.scan_iter(match=f"sc:v1:{clean_id}:*")]
        if cache_keys:
            redis_keys_deleted = int(await redis_client.delete(*cache_keys))

    return {
        "tenant_id": clean_id,
        "documents_deleted": docs_deleted,
        "chunks_deleted": chunks_deleted,
        "artifacts_deleted": artifacts_deleted,
        "checkpoints_deleted": ckpts_deleted,
        "tenant_row_deleted": tenant_deleted,
        "redis_keys_deleted": redis_keys_deleted,
        "remaining_rows": remaining_rows,
    }

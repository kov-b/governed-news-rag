"""Tenant- and owner-bound LangGraph Postgres checkpointer with role-aware history (S9, S14)."""

from __future__ import annotations

import hashlib
import os
import uuid
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

import psycopg
import psycopg_pool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.postgres.base import BasePostgresSaver
from langgraph.checkpoint.serde import _msgpack as _lg_msgpack
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row

from gdelt_intel.auth.context import (
    RequestAuthContext,
    Role,
    allowed_roles,
    compute_owner_user_hash,
)
from gdelt_intel.config import Settings
from gdelt_intel.db.rls import tenant_tx

_ROLE_RANK: dict[str, int] = {"public": 0, "analyst": 1, "restricted": 2}


def highest_evidence_role(roles: Iterable[str]) -> Role:
    """Return the highest valid RBAC sensitivity tier among `roles`, defaulting to `public`."""
    best_rank = -1
    best_role: Role = "public"
    for raw in roles:
        rank = _ROLE_RANK.get(str(raw), -1)
        if rank > best_rank:
            best_rank = rank
            if raw == "restricted":
                best_role = "restricted"
            elif raw == "analyst":
                best_role = "analyst"
            else:
                best_role = "public"
    return best_role


def make_thread_id(tenant_id: str, user_hash: str, conversation_id: str) -> str:
    """Format legacy test thread ID as `{tenant}:{user_hash}:{conversation}`."""
    clean_conv = conversation_id.strip() or "default"
    return f"{tenant_id}:{user_hash}:{clean_conv}"


def parse_thread_tenant(thread_id: str) -> str:
    """Extract leading tenant identifier from legacy `{tenant}:{user_hash}:{conversation}`."""
    parts = thread_id.split(":", 2)
    if len(parts) < 3 or not parts[0] or not parts[1]:
        raise PermissionError("Malformed thread_id format; expected tenant:user_hash:conversation")
    return parts[0]


def assert_thread_tenant(thread_id: str, auth_ctx: RequestAuthContext) -> None:
    """Refuse legacy thread resume unless BOTH tenant_id AND caller user_hash match (S14)."""
    parts = thread_id.split(":", 2)
    if len(parts) < 3 or not parts[0] or not parts[1]:
        raise PermissionError("Malformed thread_id format; expected tenant:user_hash:conversation")
    thread_tenant, thread_user_hash = parts[0], parts[1]
    if thread_tenant != auth_ctx.tenant_id:
        raise PermissionError(
            f"Cross-tenant thread access denied ({thread_tenant} != {auth_ctx.tenant_id})"
        )
    owner_hash = compute_owner_user_hash(auth_ctx)
    legacy_user_hash = hashlib.sha256(auth_ctx.user_id.encode()).hexdigest()[:16]
    if thread_user_hash not in {owner_hash, owner_hash[:16], legacy_user_hash}:
        raise PermissionError("Cross-user thread access denied")


async def create_thread(
    writer_conn: psycopg.AsyncConnection[Any],
    auth_ctx: RequestAuthContext,
) -> str:
    """Mint a server-issued UUIDv4 thread bound to `(tenant_id, user_hash)` in `threads` (S14)."""
    tid = uuid.uuid4()
    owner_hash = compute_owner_user_hash(auth_ctx)
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO threads (thread_id, tenant_id, user_hash, created_role)
                VALUES (%s, %s, %s, %s)
                """,
                (tid, auth_ctx.tenant_id, owner_hash, auth_ctx.role),
            )
    return str(tid)


async def verify_and_touch_thread(
    reader_conn: psycopg.AsyncConnection[Any],
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    thread_id: str,
    auth_ctx: RequestAuthContext,
) -> bool:
    """Verify server-issued UUID thread ownership under owner RLS and bump `last_used_at` (S14)."""
    try:
        tid = uuid.UUID(thread_id)
    except ValueError:
        return False

    async with tenant_tx(reader_conn, auth_ctx):
        async with reader_conn.cursor() as cur:
            await cur.execute(
                "SELECT thread_id FROM threads WHERE thread_id = %s AND deleted_at IS NULL",
                (tid,),
            )
            row = await cur.fetchone()

    if row is None:
        return False

    owner_hash = compute_owner_user_hash(auth_ctx)
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE threads
                SET last_used_at = now()
                WHERE thread_id = %s
                  AND tenant_id = %s
                  AND user_hash = %s
                  AND deleted_at IS NULL
                """,
                (tid, auth_ctx.tenant_id, owner_hash),
            )
    return True


def filter_turns_for_role(
    turns: list[dict[str, Any]],
    current_role: Role,
) -> list[dict[str, Any]]:
    """Drop checkpointed turns whose evidence/creation sensitivity exceeds `current_role`."""
    allowed = set(allowed_roles(current_role))

    def _turn_allowed(turn: dict[str, Any]) -> bool:
        ev_role = str(turn.get("max_evidence_role") or "")
        if ev_role:
            return ev_role in allowed
        created_role = str(turn.get("role_at_time") or "")
        if created_role:
            return created_role in allowed
        return True

    kept: list[dict[str, Any]] = []
    for turn in turns:
        if _turn_allowed(turn):
            kept.append(turn)
        elif (
            turn.get("role") == "assistant"
            and kept
            and kept[-1].get("role") == "user"
            and str(kept[-1].get("role_at_time") or "") not in allowed
        ):
            kept.pop()
    return kept


def filter_history_summary_for_role(
    summary: dict[str, Any],
    current_role: Role,
) -> dict[str, Any]:
    """Redact compacted history summary if its max evidence role exceeds `current_role`."""
    if not summary:
        return {}
    ev_role = str(summary.get("max_evidence_role") or "public")
    if ev_role not in set(allowed_roles(current_role)):
        return {}
    return dict(summary)


def build_strict_msgpack_serializer(settings: Settings) -> JsonPlusSerializer:
    """Build `JsonPlusSerializer` strictly disallowing unregistered msgpack callables.

    Note: `langgraph.checkpoint.serde._msgpack.STRICT_MSGPACK_ENABLED` caches `os.getenv` at module
    import time, so we pass `allowed_msgpack_modules=None` explicitly alongside setting the env
    var to guarantee RCE protection regardless of import order.
    """
    if settings.langgraph_strict_msgpack:
        os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"
        _lg_msgpack.STRICT_MSGPACK_ENABLED = True
        return JsonPlusSerializer(allowed_msgpack_modules=None, pickle_fallback=False)
    return JsonPlusSerializer(allowed_msgpack_modules=True, pickle_fallback=False)


@asynccontextmanager
async def open_checkpointer(settings: Settings) -> AsyncIterator[AsyncPostgresSaver]:
    """Open least-privilege `app_checkpoint` Postgres checkpointer and verify schema readiness."""
    serde = build_strict_msgpack_serializer(settings)
    dsn = settings.checkpoint_database_url.get_secret_value()
    async with AsyncPostgresSaver.from_conn_string(dsn, serde=serde) as saver:
        expected_v = len(BasePostgresSaver.MIGRATIONS) - 1
        async with saver._cursor() as cur:
            await cur.execute("SELECT COALESCE(MAX(v), -1) AS v FROM checkpoint_migrations")
            row = await cur.fetchone()
        current_v = int(row["v"]) if row is not None else -1
        if current_v < expected_v:
            raise RuntimeError(
                f"LangGraph checkpoint schema at version {current_v}, expected >= {expected_v}; "
                "run `python -m gdelt_intel.db.migrate` as app_owner first."
            )
        yield saver


@asynccontextmanager
async def open_pooled_checkpointer(settings: Settings) -> AsyncIterator[AsyncPostgresSaver]:
    """Open a pooled least-privilege Postgres checkpointer for long-lived FastAPI lifespan."""
    serde = build_strict_msgpack_serializer(settings)
    dsn = settings.checkpoint_database_url.get_secret_value()
    pool: psycopg_pool.AsyncConnectionPool[Any] = psycopg_pool.AsyncConnectionPool(
        dsn,
        min_size=1,
        max_size=max(2, settings.db_pool_max),
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    await pool.open(wait=True, timeout=5.0)
    try:
        saver = AsyncPostgresSaver(conn=pool, serde=serde)
        expected_v = len(BasePostgresSaver.MIGRATIONS) - 1
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT COALESCE(MAX(v), -1) AS v FROM checkpoint_migrations")
                row = await cur.fetchone()
        current_v = int(row["v"]) if row is not None else -1
        if current_v < expected_v:
            raise RuntimeError(
                f"LangGraph checkpoint schema at version {current_v}, expected >= {expected_v}; "
                "run `python -m gdelt_intel.db.migrate` as app_owner first."
            )
        yield saver
    finally:
        await pool.close()

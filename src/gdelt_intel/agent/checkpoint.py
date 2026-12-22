"""Tenant-bound LangGraph Postgres checkpointer with strict msgpack enforcement (§P5.3, S9)."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.postgres.base import BasePostgresSaver
from langgraph.checkpoint.serde import _msgpack as _lg_msgpack
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings


def make_thread_id(tenant_id: str, user_hash: str, conversation_id: str) -> str:
    """Format tenant-bound thread ID as `{tenant}:{user_hash}:{conversation}`."""
    clean_conv = conversation_id.strip() or "default"
    return f"{tenant_id}:{user_hash}:{clean_conv}"


def parse_thread_tenant(thread_id: str) -> str:
    """Extract leading tenant identifier from `{tenant}:{user_hash}:{conversation}`."""
    parts = thread_id.split(":", 2)
    if len(parts) < 3 or not parts[0]:
        raise PermissionError("Malformed thread_id format; expected tenant:user_hash:conversation")
    return parts[0]


def assert_thread_tenant(thread_id: str, auth_ctx: RequestAuthContext) -> None:
    """Refuse checkpoint resume if thread tenant differs from verified bearer token tenant."""
    thread_tenant = parse_thread_tenant(thread_id)
    if thread_tenant != auth_ctx.tenant_id:
        raise PermissionError(
            f"Cross-tenant thread access denied ({thread_tenant} != {auth_ctx.tenant_id})"
        )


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

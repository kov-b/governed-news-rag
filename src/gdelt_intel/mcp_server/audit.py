"""Append-only MCP security and usage audit logging (never stores raw args/queries)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import psycopg


def hash_user_id(user_id: str, *, salt: str) -> str:
    """Return salted SHA-256 hex digest of caller identity (never raw user_id)."""
    return hashlib.sha256(f"{salt}:{user_id}".encode()).hexdigest()


def hash_canonical_args(args: Any) -> str:
    """Return deterministic SHA-256 hex digest of canonicalized arguments (never raw query text)."""
    try:
        raw = json.dumps(
            args, separators=(",", ":"), sort_keys=True, default=str, ensure_ascii=False
        ).encode("utf-8")
    except Exception:
        raw = repr(args).encode("utf-8", errors="replace")
    return hashlib.sha256(raw).hexdigest()


async def write_audit_entry(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    trace_id: str,
    tenant_id: str,
    role: str,
    user_hash: str,
    action: str,
    method: str,
    tool: str | None,
    args_sha256: str,
    decision: str,
    reason: str,
    latency_ms: float,
    result_bytes: int,
    offloaded: bool,
    actor: str = "mcp_server",
) -> None:
    """Append one immutable audit event into `audit_log` via `app_writer`."""
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO audit_log (
                    trace_id,
                    tenant_id,
                    role,
                    user_hash,
                    actor,
                    action,
                    method,
                    tool,
                    args_sha256,
                    decision,
                    reason,
                    latency_ms,
                    result_bytes,
                    offloaded
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    trace_id[:64],
                    tenant_id[:64],
                    role[:32],
                    user_hash,
                    actor[:64],
                    action[:64],
                    method[:64],
                    tool[:64] if tool else None,
                    args_sha256,
                    decision[:16],
                    reason[:128],
                    round(float(latency_ms), 2),
                    max(0, int(result_bytes)),
                    bool(offloaded),
                ),
            )


async def write_auth_failure(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    source_hash: str,
    reason: str,
    count: int = 1,
) -> None:
    """Record rate-limited unauthenticated/malformed requests outside hash-chained audit_log."""
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO auth_failures (source_hash, reason, count)
                VALUES (%s, %s, %s)
                """,
                (source_hash[:64], reason[:128], max(1, int(count))),
            )

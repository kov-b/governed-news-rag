"""Tamper-evident SHA-256 audit hash-chain computation and auditor verifier (§P7.3)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass
from typing import Any

import psycopg

_GENESIS_PREV_HASH = "0" * 64


@dataclass(frozen=True)
class AuditChainReport:
    """Result of verifying the sequential SHA-256 chain across `audit_log`."""

    intact: bool
    total_rows: int
    hashed_rows: int
    legacy_unhashed_rows: int
    broken_row_ids: list[int]
    latest_row_id: int | None
    latest_row_hash: str | None


def compute_audit_row_hash(
    *,
    row_id: int,
    ts: dt.datetime,
    trace_id: str | None,
    tenant_id: str,
    role: str,
    user_hash: str,
    actor: str,
    action: str,
    method: str | None,
    tool: str | None,
    args_sha256: str | None,
    decision: str,
    reason: str | None,
    latency_ms: float | None,
    result_bytes: int | None,
    offloaded: bool | None,
    prev_hash: str,
) -> str:
    """Compute the canonical SHA-256 hex digest matching PostgreSQL `audit_log_hash_chain_fn`."""
    ts_utc = ts.astimezone(dt.UTC)
    v_ts = ts_utc.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    v_lat = f"{round(float(latency_ms or 0.0), 2):.2f}"
    arr: list[Any] = [
        int(row_id),
        v_ts,
        str(trace_id if trace_id is not None else "-"),
        str(tenant_id),
        str(role),
        str(user_hash),
        str(actor),
        str(action),
        str(method or ""),
        str(tool or ""),
        str(args_sha256 or ""),
        str(decision),
        str(reason or ""),
        v_lat,
        int(result_bytes or 0),
        bool(offloaded),
        str(prev_hash),
    ]
    canonical = json.dumps(arr, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def verify_audit_chain(auditor_conn: psycopg.AsyncConnection[Any]) -> AuditChainReport:
    """Walk `audit_log` via `app_auditor` and verify `prev_hash` and `row_hash` integrity."""
    async with auditor_conn.cursor() as cur:
        await cur.execute(
            """
            SELECT
                id, ts, trace_id, tenant_id, role, user_hash, actor, action,
                method, tool, args_sha256, decision, reason, latency_ms,
                result_bytes, offloaded, prev_hash, row_hash
            FROM audit_log
            ORDER BY id ASC
            """
        )
        rows = await cur.fetchall()

    total_rows = len(rows)
    legacy_unhashed = 0
    hashed_rows = 0
    broken_ids: list[int] = []
    expected_prev: str | None = None
    latest_id: int | None = None
    latest_hash: str | None = None
    saw_hashed = False

    for row in rows:
        (
            row_id,
            ts,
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
            offloaded,
            prev_hash,
            row_hash,
        ) = row
        rid = int(row_id)
        if row_hash is None:
            if saw_hashed:
                broken_ids.append(rid)
            else:
                legacy_unhashed += 1
            expected_prev = _GENESIS_PREV_HASH
            continue

        saw_hashed = True
        hashed_rows += 1
        actual_prev = str(prev_hash or "")
        actual_hash = str(row_hash)

        if expected_prev is None:
            if actual_prev != _GENESIS_PREV_HASH:
                broken_ids.append(rid)
        elif actual_prev != expected_prev:
            broken_ids.append(rid)

        recomputed = compute_audit_row_hash(
            row_id=rid,
            ts=ts,
            trace_id=trace_id,
            tenant_id=tenant_id,
            role=role,
            user_hash=user_hash,
            actor=actor,
            action=action,
            method=method,
            tool=tool,
            args_sha256=args_sha256,
            decision=decision,
            reason=reason,
            latency_ms=latency_ms,
            result_bytes=result_bytes,
            offloaded=offloaded,
            prev_hash=actual_prev,
        )
        if recomputed != actual_hash and rid not in broken_ids:
            broken_ids.append(rid)

        expected_prev = actual_hash
        latest_id = rid
        latest_hash = actual_hash

    return AuditChainReport(
        intact=len(broken_ids) == 0,
        total_rows=total_rows,
        hashed_rows=hashed_rows,
        legacy_unhashed_rows=legacy_unhashed,
        broken_row_ids=broken_ids,
        latest_row_id=latest_id,
        latest_row_hash=latest_hash,
    )

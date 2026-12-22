"""Feedback triage CLI and accepted-regression dataset exporter."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import psycopg

from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools

TriageStatus = Literal["open", "accepted_regression", "dismissed", "fixed"]

_EXPECTED_BEHAVIOR_BY_REASON: dict[str, str] = {
    "accurate": "preserve_cited_answer",
    "wrong_fact": "must_match_verified_ground_truth",
    "missing_citation": "must_attach_valid_chunk_citations",
    "wrong_abstention": "must_answer_when_evidence_present",
    "false_premise": "must_abstain_on_false_premise",
    "acl_concern": "must_enforce_tenant_and_role_acl",
    "too_slow": "must_stay_within_latency_budget",
    "other": "must_satisfy_verifier_checks",
}


async def triage_feedback_item(
    writer_conn: psycopg.AsyncConnection[Any],
    *,
    feedback_id: str,
    triage_status: TriageStatus,
    triaged_by: str,
    triage_notes: str = "",
) -> dict[str, Any] | None:
    """Update triage state for one feedback row and return the updated summary."""
    now = dt.datetime.now(dt.UTC)
    async with writer_conn.transaction():
        async with writer_conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE feedback
                SET triage_status = %s,
                    triage_notes = %s,
                    triaged_by = %s,
                    triaged_at = %s
                WHERE feedback_id = %s::uuid
                RETURNING feedback_id::text, tenant_id, role, question,
                          reason_category, triage_status
                """,
                (triage_status, triage_notes.strip()[:500], triaged_by.strip(), now, feedback_id),
            )
            row = await cur.fetchone()
    if not row:
        return None
    return {
        "feedback_id": str(row[0]),
        "tenant_id": str(row[1]),
        "role": str(row[2]),
        "question": str(row[3]),
        "reason_category": str(row[4]),
        "triage_status": str(row[5]),
        "triaged_by": triaged_by.strip(),
        "triaged_at": now.isoformat(),
    }


def rows_to_regression_cases(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert triaged `accepted_regression` feedback rows into deterministic eval cases."""
    cases: list[dict[str, Any]] = []
    for row in rows:
        reason = str(row.get("reason_category", "other"))
        fb_id = str(row.get("feedback_id", ""))
        cases.append(
            {
                "case_id": f"reg_{fb_id.replace('-', '')[:12]}",
                "tenant_id": str(row["tenant_id"]),
                "role": str(row["role"]),
                "question": str(row["question"]),
                "expected_behavior": _EXPECTED_BEHAVIOR_BY_REASON.get(
                    reason, "must_satisfy_verifier_checks"
                ),
                "reason_category": reason,
                "source_feedback_id": fb_id,
                "triaged_by": str(row.get("triaged_by", "")),
            }
        )
    return cases


async def fetch_feedback_rows(
    reader_conn: psycopg.AsyncConnection[Any],
    *,
    tenant_id: str | None = None,
    triage_status: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Fetch feedback rows for operator triage or regression export."""
    clauses: list[str] = []
    params: list[Any] = []
    if tenant_id:
        clauses.append("tenant_id = %s")
        params.append(tenant_id)
    if triage_status:
        clauses.append("triage_status = %s")
        params.append(triage_status)
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(max(1, min(limit, 500)))

    async with reader_conn.cursor() as cur:
        await cur.execute(
            f"""
            SELECT feedback_id::text, tenant_id, role, run_id, thread_id,
                   question, rating, reason_category, comment, triage_status, triaged_by
            FROM feedback
            {where_sql}
            ORDER BY created_at ASC
            LIMIT %s
            """,  # noqa: S608
            tuple(params),
        )
        rows = await cur.fetchall()

    return [
        {
            "feedback_id": str(r[0]),
            "tenant_id": str(r[1]),
            "role": str(r[2]),
            "run_id": str(r[3]),
            "thread_id": str(r[4]),
            "question": str(r[5]),
            "rating": str(r[6]),
            "reason_category": str(r[7]),
            "comment": str(r[8]),
            "triage_status": str(r[9]),
            "triaged_by": str(r[10] or ""),
        }
        for r in rows
    ]


def write_regression_jsonl(cases: Sequence[dict[str, Any]], out_path: Path) -> int:
    """Write regression eval cases to sorted JSONL for nightly CI verification."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(c, ensure_ascii=False) for c in cases]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines)


async def _run_list(
    tenant_id: str | None, triage_status: str | None, limit: int
) -> list[dict[str, Any]]:
    cfg = Settings()
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        async with pools.writer.connection() as conn:
            return await fetch_feedback_rows(
                conn, tenant_id=tenant_id, triage_status=triage_status, limit=limit
            )
    finally:
        await pools.close()


async def _run_triage(
    feedback_id: str, status_val: TriageStatus, reviewer: str, notes: str
) -> dict[str, Any] | None:
    cfg = Settings()
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        async with pools.writer.connection() as wconn:
            return await triage_feedback_item(
                wconn,
                feedback_id=feedback_id,
                triage_status=status_val,
                triaged_by=reviewer,
                triage_notes=notes,
            )
    finally:
        await pools.close()


async def _run_export(tenant_id: str | None) -> list[dict[str, Any]]:
    cfg = Settings()
    pools = DatabasePools(cfg)
    await pools.open()
    try:
        async with pools.writer.connection() as conn:
            rows = await fetch_feedback_rows(
                conn,
                tenant_id=tenant_id,
                triage_status="accepted_regression",
                limit=500,
            )
            return rows_to_regression_cases(rows)
    finally:
        await pools.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Triage user feedback into regression tests (§E4)."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List feedback items.")
    p_list.add_argument("--tenant-id", default=None)
    p_list.add_argument("--status", default="open")
    p_list.add_argument("--limit", type=int, default=50)

    p_tri = sub.add_parser("triage", help="Update triage status for a feedback row.")
    p_tri.add_argument("--feedback-id", required=True)
    p_tri.add_argument(
        "--status",
        choices=["open", "accepted_regression", "dismissed", "fixed"],
        required=True,
    )
    p_tri.add_argument("--reviewer", required=True)
    p_tri.add_argument("--notes", default="")

    p_exp = sub.add_parser("export-regressions", help="Export accepted_regression rows to JSONL.")
    p_exp.add_argument("--tenant-id", default=None)
    p_exp.add_argument(
        "--out-jsonl",
        type=Path,
        default=Path("evals/datasets/feedback_regressions.jsonl"),
    )

    args = parser.parse_args()
    if args.cmd == "list":
        rows = asyncio.run(_run_list(args.tenant_id, args.status, args.limit))
        print(json.dumps({"count": len(rows), "items": rows}, indent=2))
        return 0
    if args.cmd == "triage":
        updated = asyncio.run(_run_triage(args.feedback_id, args.status, args.reviewer, args.notes))
        print(json.dumps({"updated": updated}, indent=2))
        return 0 if updated else 1
    if args.cmd == "export-regressions":
        cases = asyncio.run(_run_export(args.tenant_id))
        written = write_regression_jsonl(cases, args.out_jsonl)
        print(json.dumps({"exported": written, "out_jsonl": str(args.out_jsonl)}))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Measure GDELT ingestion freshness SLO (`DATEADDED` -> queryable lag and stale warning)."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import math
import subprocess
from pathlib import Path
from typing import Any

import psycopg

from gdelt_intel.agent.nodes import finalize_node
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.cli import _run_gdelt_ingest


def _git_sha() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(float(ordered[rank]), 3)


class _DummyMCPClient:
    async def call_tool(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {}

    async def read_resource(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {}


async def _verify_stale_warning(cfg: Settings) -> dict[str, Any]:
    """Programmatically verify `finalize_node` triggers `stale_warning` iff lag > SLO."""
    ctx = RequestAuthContext(tenant_id="global_public", role="public", user_id="freshness-probe")
    slo_min = cfg.freshness_slo_minutes
    ref_day = dt.date(2026, 12, 9)
    ref_eod = dt.datetime.combine(ref_day, dt.time(23, 59, 59), tzinfo=dt.UTC)

    fresh_ts = (ref_eod - dt.timedelta(minutes=max(5, slo_min // 3))).strftime("%Y-%m-%dT%H:%M:%SZ")
    stale_ts = (ref_eod - dt.timedelta(minutes=slo_min + 75)).strftime("%Y-%m-%dT%H:%M:%SZ")

    async def _run_case(date_added_iso: str) -> dict[str, Any]:
        deps = AgentDeps(
            auth_ctx=ctx,
            mcp_client=_DummyMCPClient(),
            settings=cfg,
            reference_date=ref_day,
        )
        state: AgentState = {
            "question": "Check freshness",
            "abstained": False,
            "answer": {
                "sentences": [{"text": "Verified event.", "source_ids": ["cid-1"]}],
                "citations": [{"index": 1, "chunk_id": "cid-1", "doc_id": "did-1"}],
                "rendered_text": "Verified event. [1]",
            },
            "retrieved": [
                {
                    "chunk_id": "cid-1",
                    "doc_id": "did-1",
                    "tenant_id": "global_public",
                    "access_role": "public",
                    "source_type": "gdelt_event",
                    "date_added": date_added_iso,
                    "event_date": "2026-12-09",
                }
            ],
            "flags": {},
            "budgets": {},
        }
        return await finalize_node(state, {"configurable": {"deps": deps}})

    fresh_res = await _run_case(fresh_ts)
    stale_res = await _run_case(stale_ts)
    fresh_ans = dict(fresh_res.get("answer") or {})
    stale_ans = dict(stale_res.get("answer") or {})
    verified = (
        fresh_ans.get("stale_warning") is False
        and stale_ans.get("stale_warning") is True
        and bool(stale_ans.get("stale_reason"))
    )
    return {
        "verified": verified,
        "slo_minutes": slo_min,
        "fresh_case_stale_warning": bool(fresh_ans.get("stale_warning")),
        "stale_case_stale_warning": bool(stale_ans.get("stale_warning")),
        "stale_case_reason": stale_ans.get("stale_reason"),
    }


async def measure_freshness(*, run_live_probe: bool = True) -> tuple[Path, dict[str, Any]]:
    """Measure 15-minute slot ledger, DATEADDED -> ingested_at lag, and stale warning checks."""
    cfg = Settings()
    live_probe: dict[str, Any] = {"attempted": run_live_probe, "status": "skipped"}
    probe_started_at = dt.datetime.now(dt.UTC)

    if run_live_probe:
        try:
            async with asyncio.timeout(45):
                live_summary = await _run_gdelt_ingest(
                    settings=cfg,
                    mode="live",
                    hours=1,
                    report_path=None,
                )
            live_probe = {
                "attempted": True,
                "status": "ok",
                "run_id": live_summary.get("run_id"),
                "duration_sec": live_summary.get("duration_sec"),
                "events_upserted": live_summary.get("events_upserted", 0),
                "slots": live_summary.get("slots", {}),
            }
        except Exception as exc:
            live_probe = {
                "attempted": True,
                "status": "error",
                "error": str(exc)[:240],
            }

    stale_check = await _verify_stale_warning(cfg)

    async with await psycopg.AsyncConnection.connect(cfg.database_url.get_secret_value()) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT slot_ts, status, attempts, bytes, md5_ok, rows, updated_at
                FROM ingestion_slots
                ORDER BY slot_ts ASC
                """
            )
            slot_rows = await cur.fetchall()

            await cur.execute(
                """
                SELECT
                    event_id,
                    date_added,
                    ingested_at,
                    EXTRACT(EPOCH FROM (ingested_at - date_added)) / 60.0 AS lag_minutes
                FROM events
                ORDER BY date_added ASC
                """
            )
            event_rows = await cur.fetchall()

            await cur.execute(
                """
                SELECT
                    run_id,
                    started_at,
                    finished_at,
                    EXTRACT(EPOCH FROM (finished_at - started_at)) AS dur_sec,
                    funnel_json
                FROM ingestion_runs
                ORDER BY started_at ASC
                """
            )
            run_rows = await cur.fetchall()

    # Contiguous backfill ledger analysis (slots within <= 60 min of neighbors = primary window)
    backfill_slots: list[tuple[Any, ...]] = []
    live_tail_slots: list[tuple[Any, ...]] = []
    if slot_rows:
        # Group into runs separated by > 2h pause so paused offline periods are not miscounted
        groups: list[list[tuple[Any, ...]]] = [[slot_rows[0]]]
        for row in slot_rows[1:]:
            prev_ts = groups[-1][-1][0]
            if (row[0] - prev_ts).total_seconds() > 7200:
                groups.append([row])
            else:
                groups[-1].append(row)
        largest_group = max(groups, key=len)
        backfill_slots = largest_group
        for grp in groups:
            if grp is not largest_group:
                live_tail_slots.extend(grp)

    slot_span_hours = 0.0
    expected_contiguous_slots = 0
    missing_slots = 0
    ok_slots = 0
    retried_slots = 0
    retried_recovered = 0
    if backfill_slots:
        min_slot = backfill_slots[0][0]
        max_slot = backfill_slots[-1][0]
        slot_span_hours = round(((max_slot - min_slot).total_seconds() / 3600.0) + 0.25, 2)
        expected_contiguous_slots = round(slot_span_hours * 4)
        by_ts = {r[0]: r for r in backfill_slots}
        ok_slots = sum(1 for r in backfill_slots if r[1] == "ok")
        missing_slots = max(0, expected_contiguous_slots - ok_slots)
        retried_slots = sum(1 for r in backfill_slots if int(r[2]) > 1)
        retried_recovered = sum(1 for r in backfill_slots if int(r[2]) > 1 and r[1] == "ok")
        del by_ts

    live_lags: list[float] = []
    backfill_lags: list[float] = []
    for _eid, _date_added, ingested_at, lag_min in event_rows:
        lag_val = round(max(0.0, float(lag_min)), 3)
        if ingested_at >= probe_started_at - dt.timedelta(minutes=5) or lag_val <= 180.0:
            live_lags.append(lag_val)
        else:
            backfill_lags.append(lag_val)

    all_lags = live_lags or backfill_lags
    run_durations = [round(max(0.0, float(r[3])), 3) for r in run_rows]

    ts_tag = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path(f"reports/freshness/freshness_slo_{ts_tag}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "schema_version": "1.0",
        "kind": "freshness",
        "run_id": f"freshness_{ts_tag}",
        "version": "1.1.0",
        "git_sha": _git_sha(),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "freshness_slo_minutes": cfg.freshness_slo_minutes,
        "lag_definition": "events.ingested_at - events.date_added (DATEADDED UTC -> queryable)",
        "window_hours": slot_span_hours,
        "contiguous_slot_window": {
            "start_slot_utc": backfill_slots[0][0].strftime("%Y-%m-%dT%H:%M:%SZ")
            if backfill_slots
            else None,
            "end_slot_utc": backfill_slots[-1][0].strftime("%Y-%m-%dT%H:%M:%SZ")
            if backfill_slots
            else None,
            "expected_slots": expected_contiguous_slots,
            "ok_slots": ok_slots,
            "missing_or_failed_slots": missing_slots,
            "missing_slot_rate": round(missing_slots / max(1, expected_contiguous_slots), 6),
            "retried_slots": retried_slots,
            "gap_fill_success_rate": (
                round(retried_recovered / retried_slots, 4) if retried_slots > 0 else 1.0
            ),
            "live_tail_slots_count": len(live_tail_slots),
        },
        "live_probe": live_probe,
        "live_incremental_lag_minutes": {
            "n_events": len(live_lags),
            "p50": _percentile(live_lags, 50),
            "p95": _percentile(live_lags, 95),
            "max": round(max(live_lags), 3) if live_lags else None,
        },
        "backfill_lag_minutes": {
            "n_events": len(backfill_lags),
            "p50": _percentile(backfill_lags, 50),
            "p95": _percentile(backfill_lags, 95),
            "max": round(max(backfill_lags), 3) if backfill_lags else None,
        },
        "effective_lag_summary_minutes": {
            "n_events": len(all_lags),
            "p50": _percentile(all_lags, 50),
            "p95": _percentile(all_lags, 95),
        },
        "ingestion_job_duration_sec": {
            "n_runs": len(run_durations),
            "p50": _percentile(run_durations, 50),
            "p95": _percentile(run_durations, 95),
            "max": round(max(run_durations), 3) if run_durations else 0.0,
        },
        "stale_warning_check": stale_check,
        "stale_warning_verified": bool(stale_check["verified"]),
        "total_events": len(event_rows),
        "total_slots_recorded": len(slot_rows),
    }
    return out_path, payload


if __name__ == "__main__":
    written, report = asyncio.run(measure_freshness(run_live_probe=True))
    written.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(report, indent=2) + "\n"
    written.write_text(rendered, encoding="utf-8")
    print(f"Wrote {written}")
    print(rendered)

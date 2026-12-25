"""An optional file with one line for each question, for one's own computer. Off by default."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from gdelt_intel.agent.state import AgentState
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings


def _write_trace_line(trace_path: Path, payload: dict[str, Any]) -> None:
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    with trace_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n")


_CANARY_SCRUB_RE = re.compile(r"CNRY-[A-Za-z0-9_:-]+")


async def append_redacted_usage_trace(
    cfg: Settings,
    *,
    run_id: str,
    session_tag: str | None,
    ctx: RequestAuthContext,
    question: str,
    result: AgentState,
) -> None:
    if cfg.query_trace_log_path is None:
        return
    answer = dict(result.get("answer") or {})
    intent = dict(result.get("intent") or {})
    budgets = dict(result.get("budgets") or {})
    flags = dict(result.get("flags") or {})
    rendered_preview = _CANARY_SCRUB_RE.sub(
        "[REDACTED]", str(answer.get("rendered_text", ""))[:320]
    )
    record = {
        "run_id": run_id,
        "ts": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "session_tag": session_tag or "untagged",
        "tenant_id": ctx.tenant_id,
        "role": ctx.role,
        "task": str(intent.get("task", "lookup")),
        "question": _CANARY_SCRUB_RE.sub("[REDACTED]", question[:240]),
        "abstained": bool(result.get("abstained", False)),
        "abstain_reason": str(result.get("abstain_reason", "")),
        "stale_warning": bool(answer.get("stale_warning", False)),
        "citation_count": len(answer.get("citations") or []),
        "timeline_entry_count": len(answer.get("timeline_entries") or []),
        "retrieved_count": len(result.get("retrieved") or []),
        "latency_ms": budgets.get("latency_ms", 0.0),
        "tokens_used": budgets.get("tokens_used", 0),
        "answer_preview": rendered_preview,
        "flags": {
            "canary_redacted": bool(flags.get("canary_redacted", False)),
            "injection_flagged_count": len(flags.get("injection_flagged_ids") or []),
            "dropped_sentences": int(flags.get("dropped_sentences", 0)),
            "dropped_timeline_entries": int(flags.get("dropped_timeline_entries", 0)),
            "cache_hit": bool(flags.get("cache_hit", False)),
        },
    }
    try:
        await asyncio.to_thread(_write_trace_line, cfg.query_trace_log_path, record)
    except OSError:
        pass

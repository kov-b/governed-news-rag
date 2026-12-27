"""One real question, with the time that every part of it took. Calls Claude, a tenth of a cent.

    uv run python -m evals.trace "What does record ACM-2032 say, and what happened in Singapore?"

The app writes OpenTelemetry traces. This keeps the one of a single question as a file, so that it
can be read without a server for traces. Names, times and counts are in it, and neither the
question's words nor the answer's (rule S10, and a check below that stops otherwise).
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
from typing import Any

from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from evals.run import SNAPSHOT, open_systems
from evals.saving import save_result, uncommitted
from evals.schemas import ItemAuth
from evals.systems import Agent, as_user
from evals.visitors import as_on_the_page
from gdelt_intel.config import Settings
from gdelt_intel.observability.telemetry import assert_no_content_captured, attach_span_exporter

ASKED = (
    "What ceiling does record ACM-2032 set, and what was in the news in Singapore on 1 December?"
)
#: What of a span is worth reading. Everything else stays out.
_KEPT = (
    "gen_ai.operation.name",
    "gen_ai.request.model",
    "gen_ai.usage.input_tokens",
    "gen_ai.usage.output_tokens",
    "gen_ai.tool.name",
    "gen_ai.data_source.id",
    "gdelt.returned_count",
    "db.system",
)
#: Plumbing that says little: counters in Redis, the parts of a web request, and the same call to
#: Claude or to the tool server a second time, as a library sees it.
_SMALL = re.compile(
    r"connect|SET|EVAL|INCRBY|SELECT$|fastapi\.|anthropic\.|POST /mcp|.* http (?:send|receive)$"
)


def as_rows(spans: list[ReadableSpan]) -> list[dict[str, Any]]:
    """The spans in the order they began, each with its depth, its start and how long it took."""
    timed = [s for s in spans if s.start_time and s.end_time and s.context]
    if not timed:
        return []
    began = min(s.start_time or 0 for s in timed)
    parent = {s.context.span_id: s.parent.span_id if s.parent else None for s in timed if s.context}

    def depth(span_id: int | None) -> int:
        up = parent.get(span_id) if span_id is not None else None
        return 0 if up is None or up not in parent else 1 + depth(up)

    rows = []
    for s in sorted(timed, key=lambda s: (s.start_time or 0, -(s.end_time or 0))):
        if _SMALL.match(s.name):
            continue
        rows.append(
            {
                "name": s.name,
                "depth": depth(s.context.span_id if s.context else None),
                "at_ms": round(((s.start_time or 0) - began) / 1e6),
                "took_ms": round(((s.end_time or 0) - (s.start_time or 0)) / 1e6),
                **{k: v for k, v in (s.attributes or {}).items() if k in _KEPT},
            }
        )
    return rows


async def trace(question: str) -> dict[str, Any]:
    settings = as_on_the_page(Settings())
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    today = dt.date.fromisoformat(snapshot["windows"]["full_window"]["to"])
    async with open_systems(["agent"], settings, today, search_only=False) as systems:
        app = next(s for s in systems if isinstance(s, Agent))
        user = as_user(ItemAuth(tenant_id="acme_corp", role="analyst"), "trace")
        await app.say("What was in the news in Japan?", user, {})  # models load on the first one
        memory = InMemorySpanExporter()
        with attach_span_exporter(memory):
            reply, body = await app.say(question, user, {})
        spans = list(memory.get_finished_spans())
    assert_no_content_captured(spans, [question, reply.text[:60]])
    return {
        "answered_by": str(settings.llm_model),
        "seconds": reply.seconds,
        "cost_usd": reply.cost_usd,
        "steps_ms": (body.get("budgets") or {}).get("steps_ms") or {},
        "spans": as_rows(spans),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("question", nargs="?", default=ASKED)
    args = parser.parse_args(argv)
    if changed := uncommitted():
        raise SystemExit(f"Commit first: {', '.join(changed[:5])}")
    save_result("trace", asyncio.run(trace(args.question)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

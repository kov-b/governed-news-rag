"""A question about all limits of a site or a company: code compares them, without Claude.

It reads the files itself and not through a tool, so it writes into the audit log itself. Without
that line there is no answer from here.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Literal

import structlog
from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import limits
from gdelt_intel.agent.state import AgentState, extract_deps
from gdelt_intel.agent.steps.common import emit
from gdelt_intel.agent.steps.freely import FREE
from gdelt_intel.logging import trace_id_now
from gdelt_intel.mcp_server.audit import hash_canonical_args, hash_user_id, write_audit_entry

logger = structlog.get_logger("gdelt_intel.agent")


async def compare_limits_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Answers it, or changes nothing: then the search goes on as before."""
    deps = extract_deps(config)
    question = str(state.get("question", ""))
    flags = dict(state.get("flags") or {})
    if (
        deps.pools is None
        or deps.own_document is not None
        or deps.auth_ctx.tenant_id == "global_public"
        or flags.get("asked_in_their_language")
        or not limits.might_be(question)
    ):
        return {}
    started = time.perf_counter()
    try:
        async with deps.pools.reader.connection() as conn:
            open_to_them = await limits.limits_open_to(conn, deps.auth_ctx)
        async with deps.pools.writer.connection() as conn:
            await write_audit_entry(
                conn,
                trace_id=known if (known := trace_id_now()) != "-" else uuid.uuid4().hex,
                tenant_id=deps.auth_ctx.tenant_id,
                role=deps.auth_ctx.role,
                user_hash=hash_user_id(deps.auth_ctx.user_id, salt=deps.settings.auth_issuer),
                actor="agent",
                action="limits_read",
                method="compare_limits",
                tool=None,
                args_sha256=hash_canonical_args({"question": question}),
                decision="allow",
                reason="",
                latency_ms=(time.perf_counter() - started) * 1000,
                result_bytes=sum(len(str(x.row["text"]).encode()) for x in open_to_them),
                offloaded=False,
            )
    except Exception as exc:  # the search can still answer
        logger.warning("limits_skipped", error_type=type(exc).__name__)
        return {}
    said = limits.is_it_within(question, open_to_them)
    if not said and (asked := limits.read(question, open_to_them)):
        said = limits.answer(asked, open_to_them)
    if not said:
        return {}
    await emit(deps, "STEP_STARTED", stepName="compare_limits")
    text, those = said
    used = {str(x.row["chunk_id"]): x for x in those}
    number = {chunk: n for n, chunk in enumerate(used, start=1)}
    items = []
    for chunk, x in used.items():
        deps.text_cache[chunk] = str(x.row["text"])
        items.append(
            {
                "chunk_id": chunk,
                "doc_id": str(x.row["doc_id"]),
                "tenant_id": str(x.row["tenant_id"]),
                "access_role": str(x.row["access_role"]),
                "source_type": "tenant_doc",
                "source_uri": str(x.row["source_uri"] or ""),
                "title": str(x.row["title"]),
                "event_date": str(x.row["event_date"] or ""),
                "country": x.row["country_iso2"],
                "score": 1.0,
                "exact_match": True,
            }
        )
    shown = ("chunk_id", "doc_id", "title", "event_date", "country", "source_type", "source_uri")
    await emit(deps, "STEP_FINISHED", stepName="compare_limits")
    return {
        "retrieved": items,
        "answer": {
            "sentences": [{"text": text, "source_ids": list(used)}],
            "timeline_entries": [],
            "citations": [
                {
                    "index": number[i["chunk_id"]],
                    **{k: i[k] for k in shown},
                    "access_role": i["access_role"],
                }
                for i in items
            ],
            "rendered_text": f"{text} {''.join(f'[{n}]' for n in number.values())}",
        },
        "flags": flags | {"answered_by": "code", "citation_support_ratio": 1.0},
    }


def route_after_limits(
    state: AgentState,
) -> Literal["sanitize_output", "plan_tools", "search_freely"]:
    flags = state.get("flags") or {}
    if flags.get("answered_by") == "code":
        return "sanitize_output"
    return "search_freely" if flags.get("lane") == FREE else "plan_tools"

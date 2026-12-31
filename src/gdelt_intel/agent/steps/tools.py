"""Runs the plan: a fixed list of read-only tools, each call checked and logged."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import uuid
from typing import Any, Literal

import httpx
from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from gdelt_intel.agent.guardrails import is_chunk_authorized
from gdelt_intel.agent.state import AgentDeps, AgentState, extract_deps
from gdelt_intel.agent.steps.common import check_budget, elapsed_ms, emit, logger, sigmoid
from gdelt_intel.mcp_client.client import MCPError
from gdelt_intel.observability.telemetry import get_tracer
from gdelt_intel.own_document import DOC_ID, OWN_DOCUMENT, TITLE, OwnPiece

#: Whoever wants every event gets every event. Anybody else gets the most important ones.
_WANTS_ALL_RE = re.compile(r"\b(?:all|every|each|complete|list)\b", re.IGNORECASE)


_LIMIT = ("limit", "place", "record")
_OF_A_LIMIT = ("doc_id", "tenant_id", "access_role", "title", "event_date", "country")


def _call_signature(name: str, arguments: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"name": name, "arguments": arguments},
        separators=(",", ":"),
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _snippet_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def _execute_single_tool(
    deps: AgentDeps,
    *,
    call_spec: dict[str, Any],
) -> tuple[str, dict[str, Any], list[str], bool, dict[str, Any]]:
    name = str(call_spec["name"])
    args = dict(call_spec.get("arguments") or {})
    tc_id = f"tc_{uuid.uuid4().hex[:12]}"
    await emit(deps, "TOOL_CALL_START", toolCallId=tc_id, toolCallName=name)
    await emit(
        deps,
        "TOOL_CALL_ARGS",
        toolCallId=tc_id,
        delta=json.dumps(args, separators=(",", ":"), ensure_ascii=False),
    )

    tracer = get_tracer("gdelt_intel.agent.tools")
    with tracer.start_as_current_span(f"execute_tool {name}") as span:
        span.set_attribute("gen_ai.operation.name", "execute_tool")
        span.set_attribute("gen_ai.tool.name", name)
        # A visitor's own document goes beside the arguments, and these stay as they were planned.
        beside: dict[str, Any] = (
            {"own_document": deps.own_document}
            if deps.own_document is not None and name == "hybrid_search"
            else {}
        )
        raw = await deps.mcp_client.call_tool(
            name, args, verify_lock=True, resolve_offload=False, **beside
        )
        own_pieces = raw.pop("own_pieces", [])
        handles: list[str] = []
        offloaded = False
        payload = raw
        if raw.get("truncated") and isinstance(raw.get("handle"), str):
            handle = raw["handle"]
            handles.append(handle)
            offloaded = True
            resource = await deps.mcp_client.read_resource(handle)
            resolved = resource.get("payload")
            if isinstance(resolved, dict):
                payload = resolved
        if own_pieces:
            payload = {**payload, "own_pieces": own_pieces}
        span.set_attribute("gdelt.offloaded", offloaded)

    summary_content = json.dumps(
        {
            "tool": name,
            "offloaded": offloaded,
            "handles": handles,
            "returned_count": payload.get("returned_count", payload.get("total_events", 0))
            + len(own_pieces),
        },
        separators=(",", ":"),
        ensure_ascii=False,
    )
    await emit(deps, "TOOL_CALL_END", toolCallId=tc_id)
    await emit(deps, "TOOL_CALL_RESULT", toolCallId=tc_id, content=summary_content)
    return name, payload, handles, offloaded, call_spec


def _ingest_tool_results(
    results: list[tuple[str, dict[str, Any], list[str], bool, dict[str, Any]]],
    *,
    deps: AgentDeps,
    retrieved_by_id: dict[str, dict[str, Any]],
    metrics_results: list[dict[str, Any]],
    handles: list[str],
    flags: dict[str, Any],
    listing: Literal["none", "some", "all"] = "none",
) -> None:
    """`listing`: whether the question asks for the events themselves, and for all of them."""
    for name, payload, call_handles, offloaded, call_spec in results:
        for h in call_handles:
            if h not in handles:
                handles.append(h)
        if offloaded:
            flags["offload_used"] = True

        hop_id = str(call_spec.get("hop_id") or "")
        sub_query = str(call_spec.get("sub_query") or "")
        if name == "hybrid_search":
            _take_own_pieces(payload, deps, retrieved_by_id, hop_id=hop_id, sub_query=sub_query)
            for item in payload.get("items", []):
                cid = str(item.get("source_id", ""))
                if not cid:
                    continue
                snippet = str(item.get("snippet", ""))
                # keep MCP snippets in `snippet_cache` only so `hydrate_missing_texts`
                # always hydrates full Postgres chunks under `tenant_tx` before generation.
                deps.snippet_cache[cid] = snippet
                score = float(item.get("score", 0.0))
                rerank_raw = item.get("rerank_score")
                existing = retrieved_by_id.get(cid)
                hop_ids = list(existing.get("hop_ids") or []) if existing else []
                hop_tag = hop_id or sub_query
                if hop_tag and hop_tag not in hop_ids:
                    hop_ids.append(hop_tag)
                if existing and existing.get("reported"):
                    continue  # the count tool named it, so it stays, whatever its score
                retrieved_by_id[cid] = {
                    "chunk_id": cid,
                    "doc_id": str(item.get("doc_id", "")),
                    "score": max(score, float(existing.get("score", 0.0))) if existing else score,
                    "rerank_score": float(rerank_raw) if rerank_raw is not None else None,
                    "rerank_prob": sigmoid(float(rerank_raw))
                    if rerank_raw is not None
                    else min(1.0, max(0.0, score * 10.0 if score < 0.1 else score)),
                    "tenant_id": str(item.get("tenant_id") or ""),
                    "access_role": str(item.get("access_role") or ""),
                    "title": str(item.get("title", "")),
                    "event_date": item.get("event_date"),
                    "date_added": item.get("date_added"),
                    "country": item.get("country"),
                    "source_type": str(item.get("source_type", "gdelt_event")),
                    "source_uri": str(item.get("source_uri", "")),
                    "exact_match": bool(item.get("exact_match"))
                    or bool(existing and existing.get("exact_match")),
                    "snippet_hash": _snippet_sha256(snippet),
                    "hop_id": (existing.get("hop_id") if existing else None) or hop_id or None,
                    "sub_query": (existing.get("sub_query") if existing else None)
                    or sub_query
                    or None,
                    "hop_ids": hop_ids,
                    **{k: existing[k] for k in _LIMIT if existing and k in existing},
                }
        elif name == "list_limits":
            for item in payload.get("items", []):
                cid, known = str(item["source_id"]), retrieved_by_id.get(str(item["source_id"]))
                line = f"{item['title']}\n{item['record']}: {item['limit']:,.10g} {item['unit']}"
                deps.snippet_cache.setdefault(cid, line)
                retrieved_by_id[cid] = {
                    "score": 1.0,
                    "rerank_score": None,
                    "rerank_prob": 1.0,
                    "exact_match": True,
                    "source_uri": "",
                    "snippet_hash": _snippet_sha256(line),
                    **(known or {}),
                    "chunk_id": cid,
                    "source_type": "tenant_doc",
                    # what the check needs: the row itself proves this one figure, for this place
                    **{k: item[k] for k in _LIMIT},
                    **{k: item[k] for k in _OF_A_LIMIT},
                }
        elif name == "query_event_metrics":
            metrics_results.append(payload)
            metric_cid = f"metrics:{len(metrics_results)}"
            # The events it names are passages of their own (below), not part of the numbers.
            # And where the stories are asked for, the counts of every day only take their room.
            apart = {"events", "most_reported", "most_articles"} | (
                {"buckets"} if listing != "none" else set()
            )
            numbers = {k: v for k, v in payload.items() if k not in apart}
            metric_text = json.dumps(numbers, separators=(",", ":"), ensure_ascii=False)
            named = payload.get("events") or payload.get("most_reported") or []
            if flags.get("asks_for_the_biggest") and (loudest := payload.get("most_articles")):
                named = [*named, loudest]
            for event in named if listing != "none" else []:
                cid = str(event["source_id"])
                retrieved_by_id[cid] = {
                    "chunk_id": cid,
                    "doc_id": str(event["doc_id"]),
                    "score": 1.0,
                    "rerank_score": None,
                    "rerank_prob": 1.0,
                    "tenant_id": str(event["tenant_id"]),
                    "access_role": str(event["access_role"]),
                    "title": str(event["title"]),
                    "event_date": event["event_date"],
                    "country": None,
                    "source_type": "gdelt_event",
                    "source_uri": "",
                    "exact_match": True,
                    # "listed": all of them belong to the answer. Otherwise Claude picks.
                    "listed": listing == "all" and bool(payload.get("events")),
                    "reported": True,
                    "counted_in": metric_cid,
                    "snippet_hash": _snippet_sha256(str(event["title"])),
                }
            deps.text_cache[metric_cid] = metric_text
            metric_dates = sorted(
                {str(b.get("bucket", "")) for b in payload.get("buckets", []) if b.get("bucket")}
            )
            retrieved_by_id[metric_cid] = {
                "chunk_id": metric_cid,
                "doc_id": metric_cid,
                "score": 1.0,
                "rerank_score": 1.0,
                "rerank_prob": 1.0,
                "tenant_id": "global_public",
                "access_role": "public",
                "title": f"GDELT Event Metrics ({payload.get('group_by', 'day')})",
                "event_date": None,
                "metric_dates": metric_dates,
                "country": None,
                "source_type": "gdelt_metrics",
                "source_uri": "",
                "snippet_hash": _snippet_sha256(metric_text),
            }


def _take_own_pieces(
    payload: dict[str, Any],
    deps: AgentDeps,
    retrieved_by_id: dict[str, dict[str, Any]],
    *,
    hop_id: str,
    sub_query: str,
) -> None:
    """Fill in what the references to the visitor's own document mean. The text is here already.

    Only the database decides who may read it, and only what it let through has a reference. For a
    document in a table, row security checks that a second time. Here that can't be, so the check of
    the sources (`guardrails.py`) does it, before Claude gets a word. If it ever has something to
    object to, the first check is broken, and the log says so.
    """
    document = deps.own_document
    if document is None:
        return
    for sent in payload.get("own_pieces", []):
        try:
            piece = OwnPiece.model_validate(sent)
        except ValidationError:
            continue
        cid, text = str(piece.id), document.text_of(piece)
        source: dict[str, Any] = {
            "chunk_id": cid,
            "doc_id": str(DOC_ID),
            "score": piece.score,
            "rerank_score": None,
            "rerank_prob": min(1.0, max(0.0, piece.score)),
            "tenant_id": document.company,
            "access_role": document.role,
            "title": TITLE.format(document.title),
            "event_date": None,
            "country": None,
            "source_type": OWN_DOCUMENT,
            "source_uri": "",
            "exact_match": False,
        }
        if text is None or not is_chunk_authorized(source, deps.auth_ctx):
            logger.error("own_document_reference_refused", known=text is not None)
            continue
        deps.text_cache.setdefault(cid, text)
        known = retrieved_by_id.get(cid)
        hops = [*(known or {}).get("hop_ids", []), *filter(None, [hop_id or sub_query])]
        if known is None or piece.score > known["score"]:
            # Every part of a question looks into it. A piece belongs to the part it is closest to.
            known = source | {"hop_id": hop_id or None, "sub_query": sub_query or None}
        retrieved_by_id[cid] = known | {"hop_ids": list(dict.fromkeys(hops))}


def _search_beside_the_count(state: AgentState, plan: list[dict[str, Any]]) -> dict[str, Any]:
    """The same place and time as the count, with the words of the question."""
    intent = state.get("intent") or {}
    counted = dict(plan[0]["arguments"])
    args: dict[str, Any] = {
        "query": str(intent.get("query_rewrite") or state.get("question", ""))[:512],
        "date_from": counted["date_from"],
        "date_to": counted["date_to"],
        "source_types": ["gdelt_event"],
        "top_k": 10,
    }
    if intent.get("countries"):
        args["countries"] = list(intent["countries"])[:5]
    return {"name": "hybrid_search", "arguments": args}


async def call_mcp_tools_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Execute planned MCP tool calls (plus bounded Round-2 timeline bucket retrieval)."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="call_mcp_tools")

    budget_err = check_budget(state, deps)
    if budget_err is not None:
        await emit(deps, "STEP_FINISHED", stepName="call_mcp_tools")
        return {"abstained": True, "abstain_reason": budget_err}

    rounds = int(state.get("rounds", 0))
    if rounds >= deps.settings.harness_max_tool_rounds:
        await emit(deps, "STEP_FINISHED", stepName="call_mcp_tools")
        return {"abstained": True, "abstain_reason": "max_rounds_exceeded"}

    plan = list(state.get("plan") or [])
    executed_calls = list(state.get("executed_calls") or [])
    pending_specs: list[dict[str, Any]] = []
    new_sigs: list[str] = []
    for spec in plan:
        sig = _call_signature(str(spec["name"]), dict(spec.get("arguments") or {}))
        if sig not in executed_calls and sig not in new_sigs:
            pending_specs.append(spec)
            new_sigs.append(sig)

    if not pending_specs:
        # The same search would find the same again. Nothing is broken, there just is no more.
        await emit(deps, "STEP_FINISHED", stepName="call_mcp_tools")
        something = any(
            it.get("source_type") != "gdelt_metrics" for it in state.get("retrieved") or []
        )
        return {
            "abstained": True,
            "abstain_reason": "repeated_action_below_threshold" if something else "repeated_action",
        }

    try:
        results = await asyncio.gather(
            *[_execute_single_tool(deps, call_spec=spec) for spec in pending_specs]
        )
    except (MCPError, httpx.TransportError, TimeoutError, OSError) as exc:
        logger.warning("mcp_tool_server_unavailable", error=str(exc))
        await emit(deps, "STEP_FINISHED", stepName="call_mcp_tools")
        return {"abstained": True, "abstain_reason": "tool_server_unavailable"}

    retrieved_by_id: dict[str, dict[str, Any]] = {
        str(it["chunk_id"]): dict(it) for it in (state.get("retrieved") or []) if it.get("chunk_id")
    }
    metrics_results = list(state.get("metrics_results") or [])
    handles = list(state.get("artifact_handles") or [])
    flags = dict(state.get("flags") or {})
    intent_task = str((state.get("intent") or {}).get("task", ""))
    _ingest_tool_results(
        results,
        deps=deps,
        retrieved_by_id=retrieved_by_id,
        metrics_results=metrics_results,
        handles=handles,
        flags=flags,
        listing="none"
        if intent_task != "timeline"
        else "all"
        if _WANTS_ALL_RE.search(str(state.get("question", "")))
        else "some",
    )
    has_full_list = any(it.get("listed") for it in retrieved_by_id.values())
    rounds_used = rounds + 1
    next_plan = plan

    # What happened somewhere: the count tool names the stories that most news sites had, and one
    # search adds those that fit the words of the question. Together they are what Claude picks
    # from. When every matching event is listed already, there is nothing left to search for.
    metric_payloads = [p for name, p, _, _, _ in results if name == "query_event_metrics"]
    if (
        intent_task == "timeline"
        and not flags.get("asks_for_the_biggest")
        and metric_payloads
        and not has_full_list
        and rounds_used < deps.settings.harness_max_tool_rounds
        and check_budget(state, deps) is None
    ):
        follow_specs = [_search_beside_the_count(state, plan)]
        follow_sigs = [_call_signature(str(s["name"]), dict(s["arguments"])) for s in follow_specs]
        if follow_sigs[0] not in executed_calls:
            try:
                follow_results = await asyncio.gather(
                    *[_execute_single_tool(deps, call_spec=spec) for spec in follow_specs]
                )
            except (MCPError, httpx.TransportError, TimeoutError, OSError) as exc:
                logger.warning("mcp_timeline_followup_unavailable", error=str(exc))
                await emit(deps, "STEP_FINISHED", stepName="call_mcp_tools")
                return {"abstained": True, "abstain_reason": "tool_server_unavailable"}
            _ingest_tool_results(
                follow_results,
                deps=deps,
                retrieved_by_id=retrieved_by_id,
                metrics_results=metrics_results,
                handles=handles,
                flags=flags,
            )
            new_sigs.extend(follow_sigs)
            rounds_used += 1
            next_plan = follow_specs
            flags["planned_tools"] = list(flags.get("planned_tools") or []) + [
                str(s["name"]) for s in follow_specs
            ]

    budgets = dict(state.get("budgets") or {})
    budgets["rounds_used"] = rounds_used
    budgets["latency_ms"] = elapsed_ms(deps)
    await emit(deps, "STEP_FINISHED", stepName="call_mcp_tools")
    return {
        "plan": next_plan,
        "rounds": rounds_used,
        "executed_calls": executed_calls + new_sigs,
        "retrieved": list(retrieved_by_id.values()),
        "metrics_results": metrics_results,
        "artifact_handles": handles,
        "flags": flags,
        "budgets": budgets,
    }

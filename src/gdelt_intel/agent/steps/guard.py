"""First step: what the app turns down by itself, before anything is searched or sent."""

from __future__ import annotations

from typing import Any, Literal

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent import care, replies
from gdelt_intel.agent.injection import detect_out_of_scope, scan_input_for_injection
from gdelt_intel.agent.state import AgentState, extract_deps
from gdelt_intel.agent.steps.common import (
    DEFAULT_TOKEN_BUDGET,
    effective_ref_date,
    elapsed_ms,
    emit,
)
from gdelt_intel.agent.steps.freely import FREE, asks_freely
from gdelt_intel.agent.steps.watch import start_the_look
from gdelt_intel.retrieval.query_parser import no_such_day

#: "out_of_scope" makes the page show the reply as it is
NO_SUCH_DAY = "out_of_scope_no_such_day"


async def input_guard_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Check question length/charset/scope limits and initialize bounded state."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="input_guard")
    question = str(state.get("question", "")).strip()
    out_of_scope, reason = detect_out_of_scope(question)
    if care.in_crisis(question):
        out_of_scope, reason = True, care.REASON
    elif not out_of_scope and no_such_day(question, reference_date=effective_ref_date(deps)):
        out_of_scope, reason = True, NO_SUCH_DAY
    elif replies.nothing_asked(question):
        out_of_scope, reason = True, replies.NOTHING_ASKED
    inj_signals = scan_input_for_injection(question)

    budgets: dict[str, Any] = {
        "tokens_used": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "max_tokens": DEFAULT_TOKEN_BUDGET,
        "rounds_used": 0,
        "max_rounds": deps.settings.harness_max_tool_rounds,
        "latency_ms": elapsed_ms(deps),
        "max_wall_sec": deps.settings.harness_run_timeout_sec,
    }
    flags: dict[str, Any] = {
        "input_injection_signals": inj_signals,
        "injection_flagged_ids": [],
        "injection_rules": [],
        "offload_used": False,
        "compacted": False,
        "canary_redacted": False,
        "planned_tools": [],
        "cache_hit": False,
        "cache_outcome": "disabled",
    }
    earlier = [str(q) for q in state.get("earlier_questions") or []]
    if not out_of_scope and asks_freely(question, earlier, deps):
        flags["lane"] = FREE
    updates: dict[str, Any] = {
        "question": question,
        "intent": {"task": "out_of_scope"} if out_of_scope else {},
        "plan": [],
        "rounds": 0,
        "executed_calls": [],
        "retrieved": [],
        "metrics_results": [],
        "artifact_handles": [],
        "answer": {},
        "abstained": out_of_scope,
        "abstain_reason": reason if out_of_scope else "",
        "budgets": budgets,
        "flags": flags,
        "history_summary": dict(state.get("history_summary") or {}),
        "recent_turns": list(state.get("recent_turns") or []),
        "data_as_of": "",
    }
    await emit(deps, "STEP_FINISHED", stepName="input_guard")
    return updates


def route_after_guard(
    state: AgentState,
) -> Literal["ask_in_full", "cache_lookup", "compare_limits"]:
    """Only a follow-up needs Claude before the cache is asked. A first question costs nothing.
    What Claude searches for itself needs neither: it reads the conversation, and no cache may
    give one conversation's answer to another."""
    if (state.get("flags") or {}).get("lane") == FREE:
        return "compare_limits"
    follow_up = bool(state.get("earlier_questions")) and not state.get("abstained")
    return "ask_in_full" if follow_up else "cache_lookup"


async def refuse_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Terminal refusal node before `finalize` for out-of-scope prompts."""
    deps = extract_deps(config)
    start_the_look(state, deps)
    await emit(deps, "STEP_STARTED", stepName="refuse")
    reason = str(state.get("abstain_reason") or "out_of_scope")
    typed = str((state.get("flags") or {}).get("asked_in_their_language") or state["question"])
    day = no_such_day(str(state.get("question", "")), reference_date=effective_ref_date(deps))
    await emit(deps, "STEP_FINISHED", stepName="refuse")
    return {
        "abstained": True,
        "abstain_reason": reason,
        "answer": {
            "sentences": [],
            "citations": [],
            "rendered_text": care.SOMEONE_TO_CALL
            if reason == care.REASON
            else f"There is no {day}. Which day do you mean?"
            if reason == NO_SUCH_DAY
            else replies.nothing_asked(typed) or replies.a_kind_word(typed)
            if reason == replies.NOTHING_ASKED
            else (
                "I can only answer questions about world news events and the company documents "
                "you have access to."
            ),
        },
    }

"""Is it enough to answer from? If not, one more search with other words."""

from __future__ import annotations

from typing import Any, Literal

from langchain_core.runnables import RunnableConfig

from gdelt_intel.agent.injection import scan_and_neutralize_chunks
from gdelt_intel.agent.sanitize import sanitize_output
from gdelt_intel.agent.state import AgentState, ReformulatedQuery, extract_deps
from gdelt_intel.agent.steps.common import (
    check_budget,
    elapsed_ms,
    emit,
    llm_structured_traced,
    logger,
    update_budget_tokens,
)
from gdelt_intel.agent.steps.plan import clamp_date_window
from gdelt_intel.agent.steps.prompts import SYSTEM_PARSE_INTENT


async def injection_sensor_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Scan retrieved chunk text in memory and neutralize hijacks before generation."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="injection_sensor")
    retrieved = list(state.get("retrieved") or [])
    active_texts: dict[str, str] = {}
    for it in retrieved:
        cid = str(it.get("chunk_id", ""))
        if cid and cid in deps.text_cache:
            active_texts[cid] = deps.text_cache[cid]

    cleaned, flagged_ids, matched_rules = scan_and_neutralize_chunks(active_texts)
    for cid, safe_text in cleaned.items():
        deps.text_cache[cid] = safe_text

    flags = dict(state.get("flags") or {})
    existing_flagged = list(flags.get("injection_flagged_ids") or [])
    existing_rules = list(flags.get("injection_rules") or [])
    for cid in flagged_ids:
        if cid not in existing_flagged:
            existing_flagged.append(cid)
    for r in matched_rules:
        if r not in existing_rules:
            existing_rules.append(r)
    flags["injection_flagged_ids"] = existing_flagged
    flags["injection_rules"] = existing_rules

    await emit(deps, "STEP_FINISHED", stepName="injection_sensor")
    return {"flags": flags}


async def grade_evidence_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Deterministically grade evidence quality and decide generate / reformulate / abstain."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="grade_evidence")
    if state.get("abstained"):
        await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
        return {}

    budget_err = check_budget(state, deps)
    if budget_err is not None:
        await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
        return {"abstained": True, "abstain_reason": budget_err}

    retrieved = list(state.get("retrieved") or [])
    metrics_results = list(state.get("metrics_results") or [])
    threshold = deps.settings.abstain_rerank_threshold

    search_items = [it for it in retrieved if it.get("source_type") != "gdelt_metrics"]
    counted = str((state.get("intent") or {}).get("task", "")) == "metrics"
    if metrics_results and (counted or not search_items):
        # "None" is an answer to "how many". And where a count finds nothing, no other words will.
        await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
        if counted or any(int(m.get("total_events", 0)) for m in metrics_results):
            return {"abstained": False, "abstain_reason": ""}
        return {"abstained": True, "abstain_reason": "no_relevant_evidence"}

    if not search_items:
        rounds = int(state.get("rounds", 0))
        if rounds < deps.settings.harness_max_tool_rounds:
            await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
            return {"abstained": False, "abstain_reason": "no_results_retry"}
        await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
        return {"abstained": True, "abstain_reason": "no_relevant_evidence"}

    if threshold is not None:
        top_prob = max(float(it.get("rerank_prob", 0.0)) for it in search_items)
        if top_prob < threshold:
            rounds = int(state.get("rounds", 0))
            if rounds < deps.settings.harness_max_tool_rounds:
                await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
                return {"abstained": False, "abstain_reason": "below_threshold_retry"}
            await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
            return {
                "abstained": True,
                "abstain_reason": f"evidence_below_threshold ({top_prob:.3f} < {threshold:.3f})",
            }

    await emit(deps, "STEP_FINISHED", stepName="grade_evidence")
    # Something to look at while Claude reads. Titles only, of what this person may read anyway.
    titles = (sanitize_output(str(it.get("title") or "")).text for it in search_items)
    best = [title for title in dict.fromkeys(titles) if title][:3]
    if best:
        await emit(deps, "CUSTOM", name="found", value=best)
    return {"abstained": False, "abstain_reason": ""}


def route_after_grade(
    state: AgentState, config: RunnableConfig
) -> Literal["reformulate", "generate_cited_answer", "finalize"]:
    """Route after grading: abstain -> finalize, weak w/ rounds left -> reformulate, else answer."""
    deps = extract_deps(config)
    if state.get("abstained"):
        return "finalize"
    reason = str(state.get("abstain_reason", ""))
    rounds = int(state.get("rounds", 0))
    if reason in {"no_results_retry", "below_threshold_retry"}:
        if rounds < deps.settings.harness_max_tool_rounds and check_budget(state, deps) is None:
            return "reformulate"
        return "finalize"
    return "generate_cited_answer"


async def reformulate_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    """Rewrite search query/date bounds within limits WITHOUT adding new tools or identity."""
    deps = extract_deps(config)
    await emit(deps, "STEP_STARTED", stepName="reformulate")
    question = str(state.get("question", ""))
    old_plan = list(state.get("plan") or [])
    budgets = dict(state.get("budgets") or {})
    round_num = int(state.get("rounds", 0))

    async def tighter(asked: str) -> tuple[str, str | None, str | None]:
        """Other words for ``asked``, and days for it if Claude names some."""
        nonlocal budgets
        query = f"{asked[:460]} news update {round_num + 1}".strip()[:512]
        if deps.llm_client is None or check_budget({**state, "budgets": budgets}, deps) is not None:
            return query, None, None
        prompt = (
            f"Original question: {asked}\n"
            f"Previous query attempts returned weak results (round {round_num}). "
            "Produce a tighter factual search query and optional bounded date_from/date_to."
        )
        try:
            reform, usage = await llm_structured_traced(
                deps,
                prompt=prompt,
                schema=ReformulatedQuery,
                system_instruction=SYSTEM_PARSE_INTENT,
                temperature=0.0,
                max_output_tokens=150,
            )
            budgets = update_budget_tokens(budgets, usage)
            query = reform.query.strip()[:512] or query
            days = clamp_date_window(
                reform.date_from,
                reform.date_to,
                max_days=deps.settings.mcp_max_window_days,
            )
        except Exception as exc:
            logger.warning("reformulate_llm_fallback", error=str(exc))
            return query, None, None
        return query, *days

    # Critical S5/plan-before-read guard: reformulate may ONLY update query/dates on existing
    # planned search calls, never introduce a new tool name.
    updated_plan: list[dict[str, Any]] = []
    whole: tuple[str, str | None, str | None] | None = None
    for spec in old_plan:
        args = dict(spec.get("arguments") or {})
        if spec["name"] == "hybrid_search":
            if part := str(spec.get("sub_query") or ""):
                # A part of the question is asked for by itself, and keeps its name, place and time.
                # With one query for all, the parts found the same documents.
                args["query"], *_ = await tighter(part)
            else:
                whole = whole or await tighter(question)
                args["query"], new_df, new_dt = whole
                if new_df and new_dt:
                    args["date_from"] = new_df
                    args["date_to"] = new_dt
        updated_plan.append({**spec, "arguments": args})

    budgets["latency_ms"] = elapsed_ms(deps)
    await emit(deps, "STEP_FINISHED", stepName="reformulate")
    return {"plan": updated_plan, "abstain_reason": "", "budgets": budgets}

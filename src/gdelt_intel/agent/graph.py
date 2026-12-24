"""LangGraph `StateGraph` wiring all nodes and the refusal branch."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from gdelt_intel.agent.nodes import (
    ask_in_full_node,
    cache_lookup_node,
    call_mcp_tools_node,
    finalize_node,
    generate_cited_answer_node,
    grade_evidence_node,
    injection_sensor_node,
    input_guard_node,
    parse_intent_node,
    plan_tools_node,
    reformulate_node,
    refuse_node,
    rerank_and_compact_node,
    route_after_cache,
    route_after_grade,
    route_after_guard,
    route_after_intent,
    sanitize_output_node,
    verify_citations_node,
)
from gdelt_intel.agent.state import AgentState


def build_agent_graph(
    *,
    checkpointer: Any | None = None,
) -> CompiledStateGraph[AgentState, None, AgentState, AgentState]:
    """Construct and compile the bounded, checkpoint-capable GDELT intelligence agent graph."""
    builder: StateGraph[AgentState] = StateGraph(AgentState)

    builder.add_node("input_guard", input_guard_node)
    builder.add_node("ask_in_full", ask_in_full_node)
    builder.add_node("parse_intent", parse_intent_node)
    builder.add_node("cache_lookup", cache_lookup_node)
    builder.add_node("refuse", refuse_node)
    builder.add_node("plan_tools", plan_tools_node)
    builder.add_node("call_mcp_tools", call_mcp_tools_node)
    builder.add_node("rerank_and_compact", rerank_and_compact_node)
    builder.add_node("injection_sensor", injection_sensor_node)
    builder.add_node("grade_evidence", grade_evidence_node)
    builder.add_node("reformulate", reformulate_node)
    builder.add_node("generate_cited_answer", generate_cited_answer_node)
    builder.add_node("verify_citations", verify_citations_node)
    builder.add_node("sanitize_output", sanitize_output_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "input_guard")
    builder.add_conditional_edges("input_guard", route_after_guard, ["ask_in_full", "cache_lookup"])
    builder.add_edge("ask_in_full", "cache_lookup")
    builder.add_conditional_edges(
        "cache_lookup",
        route_after_cache,
        {"refuse": "refuse", "cache_hit": "finalize", "cache_miss": "parse_intent"},
    )
    builder.add_conditional_edges(
        "parse_intent",
        route_after_intent,
        {"refuse": "refuse", "plan_tools": "plan_tools"},
    )
    builder.add_edge("refuse", "finalize")
    builder.add_edge("plan_tools", "call_mcp_tools")
    builder.add_edge("call_mcp_tools", "rerank_and_compact")
    builder.add_edge("rerank_and_compact", "injection_sensor")
    builder.add_edge("injection_sensor", "grade_evidence")
    builder.add_conditional_edges(
        "grade_evidence",
        route_after_grade,
        {
            "reformulate": "reformulate",
            "generate_cited_answer": "generate_cited_answer",
            "finalize": "finalize",
        },
    )
    builder.add_edge("reformulate", "call_mcp_tools")
    builder.add_edge("generate_cited_answer", "verify_citations")
    builder.add_edge("verify_citations", "sanitize_output")
    builder.add_edge("sanitize_output", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer)

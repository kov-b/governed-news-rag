"""LangGraph `StateGraph` wiring all nodes and the refusal branch."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from gdelt_intel.agent.state import AgentState
from gdelt_intel.agent.steps.answer import (
    generate_cited_answer_node,
    sanitize_output_node,
    verify_citations_node,
)
from gdelt_intel.agent.steps.biggest import name_the_biggest_node, route_after_tools
from gdelt_intel.agent.steps.cache import cache_lookup_node, route_after_cache
from gdelt_intel.agent.steps.finish import finalize_node
from gdelt_intel.agent.steps.follow_up import ask_in_full_node
from gdelt_intel.agent.steps.freely import search_freely_node
from gdelt_intel.agent.steps.grade import (
    grade_evidence_node,
    injection_sensor_node,
    reformulate_node,
    route_after_grade,
)
from gdelt_intel.agent.steps.guard import input_guard_node, refuse_node, route_after_guard
from gdelt_intel.agent.steps.intent import parse_intent_node, route_after_intent
from gdelt_intel.agent.steps.limits import compare_limits_node, route_after_limits
from gdelt_intel.agent.steps.plan import plan_tools_node
from gdelt_intel.agent.steps.rank import rerank_and_compact_node
from gdelt_intel.agent.steps.tools import call_mcp_tools_node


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
    builder.add_node("compare_limits", compare_limits_node)
    builder.add_node("search_freely", search_freely_node)
    builder.add_node("plan_tools", plan_tools_node)
    builder.add_node("call_mcp_tools", call_mcp_tools_node)
    builder.add_node("name_the_biggest", name_the_biggest_node)
    builder.add_node("rerank_and_compact", rerank_and_compact_node)
    builder.add_node("injection_sensor", injection_sensor_node)
    builder.add_node("grade_evidence", grade_evidence_node)
    builder.add_node("reformulate", reformulate_node)
    builder.add_node("generate_cited_answer", generate_cited_answer_node)
    builder.add_node("verify_citations", verify_citations_node)
    builder.add_node("sanitize_output", sanitize_output_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "input_guard")
    builder.add_conditional_edges(
        "input_guard", route_after_guard, ["ask_in_full", "cache_lookup", "compare_limits"]
    )
    builder.add_edge("ask_in_full", "cache_lookup")
    builder.add_conditional_edges(
        "cache_lookup",
        route_after_cache,
        {"refuse": "refuse", "cache_hit": "finalize", "cache_miss": "parse_intent"},
    )
    builder.add_conditional_edges(
        "parse_intent",
        route_after_intent,
        {"refuse": "refuse", "plan_tools": "compare_limits"},
    )
    builder.add_conditional_edges(
        "compare_limits", route_after_limits, ["sanitize_output", "plan_tools", "search_freely"]
    )
    builder.add_edge("search_freely", "verify_citations")
    builder.add_edge("refuse", "finalize")
    builder.add_edge("plan_tools", "call_mcp_tools")
    builder.add_conditional_edges(
        "call_mcp_tools", route_after_tools, ["name_the_biggest", "rerank_and_compact"]
    )
    builder.add_edge("name_the_biggest", "sanitize_output")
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

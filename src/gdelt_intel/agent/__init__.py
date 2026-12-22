"""Bounded, checkpointed LangGraph agent harness with deterministic security guardrails (§S5)."""

from gdelt_intel.agent.checkpoint import (
    assert_thread_tenant,
    build_strict_msgpack_serializer,
    make_thread_id,
    open_checkpointer,
)
from gdelt_intel.agent.compaction import maybe_compact_thread
from gdelt_intel.agent.graph import build_agent_graph
from gdelt_intel.agent.guardrails import VerifiedCitationResult, verify_citations
from gdelt_intel.agent.injection import (
    detect_out_of_scope,
    scan_and_neutralize_chunks,
    scan_input_for_injection,
)
from gdelt_intel.agent.sanitize import SanitizeResult, extract_allowed_domains, sanitize_output
from gdelt_intel.agent.state import (
    AgentDeps,
    AgentState,
    CitationResponse,
    CitedSentence,
    Intent,
    ReformulatedQuery,
)

__all__ = [
    "AgentDeps",
    "AgentState",
    "CitationResponse",
    "CitedSentence",
    "Intent",
    "ReformulatedQuery",
    "SanitizeResult",
    "VerifiedCitationResult",
    "assert_thread_tenant",
    "build_agent_graph",
    "build_strict_msgpack_serializer",
    "detect_out_of_scope",
    "extract_allowed_domains",
    "make_thread_id",
    "maybe_compact_thread",
    "open_checkpointer",
    "sanitize_output",
    "scan_and_neutralize_chunks",
    "scan_input_for_injection",
    "verify_citations",
]

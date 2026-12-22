"""The plain-search baseline the agent has to beat."""

from gdelt_intel.pipelines.naive import (
    NaivePipelineOutput,
    NaiveRAGPipeline,
    detect_abstention,
    extract_cited_uuids,
    format_context_documents,
)

__all__ = [
    "NaivePipelineOutput",
    "NaiveRAGPipeline",
    "detect_abstention",
    "extract_cited_uuids",
    "format_context_documents",
]

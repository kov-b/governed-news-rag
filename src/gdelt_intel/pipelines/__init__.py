"""End-to-end RAG pipelines (v0.1 dense baseline and v0.2x hybrid pipelines)."""

from gdelt_intel.pipelines.hybrid_rag import HybridRAGPipeline
from gdelt_intel.pipelines.naive import (
    NaivePipelineOutput,
    NaiveRAGPipeline,
    detect_abstention,
    extract_cited_uuids,
    format_context_documents,
)

__all__ = [
    "HybridRAGPipeline",
    "NaivePipelineOutput",
    "NaiveRAGPipeline",
    "detect_abstention",
    "extract_cited_uuids",
    "format_context_documents",
]

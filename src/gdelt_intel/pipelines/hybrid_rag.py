"""Hybrid RAG pipeline supporting v0.2a (RRF) and v0.2b/c (cross-encoder rerank + budget)."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any, Protocol

import psycopg
from pydantic import BaseModel, Field

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.llm.base import LLMClient, LLMUsage
from gdelt_intel.pipelines.naive import (
    _SYSTEM_PROMPT,
    NaivePipelineOutput,
    detect_abstention,
    extract_cited_uuids,
    format_context_documents,
)
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.hybrid import hybrid_retrieve


class SingleQueryRewrite(BaseModel):
    """Structured single-query rewrite produced before hybrid retrieval (Arm C1)."""

    rewritten_query: str = Field(min_length=3, max_length=300)


class RerankerProtocol(Protocol):
    """Protocol satisfied by CPU `CrossEncoderReranker` and test fakes."""

    async def rerank(
        self,
        *,
        query: str,
        chunks: Sequence[RetrievedChunk],
        top_k: int = 5,
    ) -> tuple[list[RetrievedChunk], float]: ...


class BudgetPackerProtocol(Protocol):
    """Protocol satisfied by token-budget `ContextBudgetPacker`."""

    def pack(
        self,
        chunks: Sequence[RetrievedChunk],
        *,
        max_tokens: int | None = None,
    ) -> list[RetrievedChunk]: ...


class HybridRAGPipeline:
    """Configurable v0.2a / v0.2b / v0.2c hybrid retrieval + reranking + generation pipeline."""

    def __init__(
        self,
        *,
        embedder: EmbedderProtocol,
        llm: LLMClient,
        version: str = "v0.2a",
        top_k: int = 5,
        candidate_top_k: int = 20,
        rrf_k: int = 60,
        use_query_parser: bool = True,
        query_prefix: str = "",
        ef_search: int = 40,
        iterative_scan: str = "relaxed_order",
        embed_column: str = "embedding",
        tsv_column: str = "tsv",
        enable_query_rewrite: bool = False,
        reranker: RerankerProtocol | None = None,
        budget_packer: BudgetPackerProtocol | None = None,
        max_context_tokens: int = 2500,
    ) -> None:
        self.version = version
        self._embedder = embedder
        self._llm = llm
        self._top_k = top_k
        self._candidate_top_k = max(top_k, candidate_top_k)
        self._rrf_k = rrf_k
        self._use_query_parser = use_query_parser
        self._query_prefix = query_prefix
        self._ef_search = ef_search
        self._iterative_scan = iterative_scan
        self._embed_column = embed_column
        self._tsv_column = tsv_column
        self._enable_query_rewrite = enable_query_rewrite
        self._reranker = reranker
        self._budget_packer = budget_packer
        self._max_context_tokens = max_context_tokens

    async def _rewrite_query(self, question: str) -> tuple[str, LLMUsage | None, float]:
        t0 = time.perf_counter()
        prompt = (
            "Rewrite the geopolitical intelligence search query into one concise, high-signal "
            "search query preserving all entities, countries, organizations, CAMEO event terms, "
            "and dates.\n\n"
            f"Original query: {question}"
        )
        try:
            out, usage = await self._llm.generate_structured(
                prompt=prompt,
                schema=SingleQueryRewrite,
                temperature=0.0,
                max_output_tokens=120,
            )
            rewritten = out.rewritten_query.strip() or question
        except Exception:
            rewritten = question
            usage = None
        rewrite_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return rewritten, usage, rewrite_ms

    async def run(
        self,
        *,
        conn: psycopg.AsyncConnection[Any],
        question: str,
        auth_ctx: RequestAuthContext,
    ) -> NaivePipelineOutput:
        """Run ACL-filtered hybrid retrieval, optional rewrite/rerank, and cited generation."""
        t_total_0 = time.perf_counter()
        effective_query = question
        rewrite_usage: LLMUsage | None = None
        rewrite_ms = 0.0
        if self._enable_query_rewrite:
            effective_query, rewrite_usage, rewrite_ms = await self._rewrite_query(question)

        fused, stage_ms = await hybrid_retrieve(
            conn,
            query=effective_query,
            embedder=self._embedder,
            auth_ctx=auth_ctx,
            top_k=self._candidate_top_k,
            candidate_k=self._candidate_top_k,
            rrf_k=self._rrf_k,
            use_query_parser=self._use_query_parser,
            query_prefix=self._query_prefix,
            ef_search=self._ef_search,
            iterative_scan=self._iterative_scan,
            embed_column=self._embed_column,
            tsv_column=self._tsv_column,
        )

        ordered = fused
        rerank_ms = 0.0
        if self._reranker is not None and fused:
            reranked_top, rerank_ms = await self._reranker.rerank(
                query=question,
                chunks=fused,
                top_k=self._candidate_top_k,
            )
            ordered = reranked_top

        top_context = ordered[: self._top_k]
        if self._budget_packer is not None and top_context:
            top_context = self._budget_packer.pack(top_context, max_tokens=self._max_context_tokens)

        context_block = format_context_documents(top_context)
        prompt = (
            f"Documents:\n{context_block}\n\nQuestion: {question}\n\n"
            "Answer (with [<uuid>] citations or CANNOT_ANSWER:):"
        )

        t_llm_0 = time.perf_counter()
        answer_text, gen_usage = await self._llm.generate_text(
            prompt=prompt,
            system_instruction=_SYSTEM_PROMPT,
            max_output_tokens=220,
        )
        llm_ms = round((time.perf_counter() - t_llm_0) * 1000.0, 2)
        total_ms = round((time.perf_counter() - t_total_0) * 1000.0, 2)

        usage = (
            LLMUsage(
                model=gen_usage.model,
                input_tokens=gen_usage.input_tokens + rewrite_usage.input_tokens,
                output_tokens=gen_usage.output_tokens + rewrite_usage.output_tokens,
                cached=gen_usage.cached and rewrite_usage.cached,
                latency_ms=round(gen_usage.latency_ms + rewrite_usage.latency_ms, 2),
            )
            if rewrite_usage is not None
            else gen_usage
        )
        latencies: dict[str, float] = {
            **stage_ms,
            "rerank": rerank_ms,
            "llm": llm_ms,
            "total": total_ms,
        }
        if self._enable_query_rewrite:
            latencies["rewrite"] = rewrite_ms
        return NaivePipelineOutput(
            answer=answer_text,
            cited_chunk_ids=extract_cited_uuids(answer_text),
            abstained=detect_abstention(answer_text),
            retrieved=ordered,
            stage_latency_ms=latencies,
            usage=usage,
        )

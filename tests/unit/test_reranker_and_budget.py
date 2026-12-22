"""Unit tests for CPU cross-encoder reranker and sentence-boundary budget packer (§P3.3)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.pipelines.hybrid_rag import HybridRAGPipeline, SingleQueryRewrite
from gdelt_intel.retrieval.budget import ContextBudgetPacker
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


class _FakeCrossEncoder:
    def rerank(
        self, query: str, documents: Iterable[str], batch_size: int = 64, **kwargs: Any
    ) -> list[float]:
        del batch_size, kwargs
        q_words = set(query.lower().split())
        scores: list[float] = []
        for doc in documents:
            overlap = sum(1 for w in doc.lower().split() if w in q_words)
            scores.append(float(overlap))
        return scores


def _mk_chunk(seed: str, text: str, *, title: str = "Brief") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid5(uuid.NAMESPACE_DNS, seed),
        doc_id=uuid.uuid5(uuid.NAMESPACE_URL, f"doc/{seed}"),
        tenant_id="acme_corp",
        access_role="analyst",
        source_type="tenant_doc",
        title=title,
        text=text,
        cosine_similarity=0.5,
    )


@pytest.mark.unit
async def test_cross_encoder_reranker_sorts_top_k_with_deterministic_tiebreak() -> None:
    reranker = CrossEncoderReranker(model=_FakeCrossEncoder())
    c1 = _mk_chunk("c1", "Unrelated meteorological bulletin from northern sea.")
    c2 = _mk_chunk("c2", "Spain port dwell customs threshold reached 43 hours")
    c3 = _mk_chunk("c3", "Spain customs alert.")

    top2, latency_ms = await reranker.rerank(
        query="Spain customs port dwell hours",
        chunks=[c1, c2, c3],
        top_k=2,
    )
    assert latency_ms >= 0.0
    assert len(top2) == 2
    assert top2[0].chunk_id == c2.chunk_id
    assert top2[0].rerank_score == 5.0
    assert top2[1].chunk_id == c3.chunk_id

    empty_out, zero_ms = await reranker.rerank(query="anything", chunks=[], top_k=5)
    assert empty_out == []
    assert zero_ms == 0.0


@pytest.mark.unit
def test_context_budget_packer_truncates_at_sentence_boundary() -> None:
    packer = ContextBudgetPacker(
        max_tokens=85,
        tokenizer_cache_dir=Path(".cache/fastembed"),
    )
    first = _mk_chunk(
        "p1",
        "First sentence documents Poland Gdansk port alerts in December 2026.",
    )
    second = _mk_chunk(
        "p2",
        "Sentence one fits cleanly within the remaining context budget. "
        "Sentence two pushes well past the remaining budget limit because it adds lots of "
        "extra descriptive clauses about secondary freight carriers and rail bottlenecks "
        "across multiple European corridors and coastal shipping lanes.",
    )
    third = _mk_chunk("p3", "Third chunk should never fit once budget exhausted.")

    packed = packer.pack([first, second, third])
    assert len(packed) == 2
    assert packed[0].chunk_id == first.chunk_id
    assert packed[1].chunk_id == second.chunk_id
    assert packed[1].text.startswith("Sentence one fits cleanly")
    assert "coastal shipping lanes" not in packed[1].text
    assert packed[1].text.endswith(".")
    assert packer.count_tokens(packed[0].text) + packer.count_tokens(packed[1].text) < 85


@pytest.mark.unit
async def test_hybrid_pipeline_rewrite_sums_tokens_and_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_retrieve_queries: list[str] = []
    captured_rerank_queries: list[str] = []
    fake_chunk = _mk_chunk("rw1", "Ukraine diplomatic ceasefire talks held in Geneva.")

    async def _fake_hybrid_retrieve(conn: Any, *, query: str, **kwargs: Any) -> Any:
        del conn, kwargs
        captured_retrieve_queries.append(query)
        return [fake_chunk], {"embed": 1.0, "dense": 2.0, "fts": 1.0, "rrf": 0.1}

    class _RecordingReranker:
        async def rerank(
            self, *, query: str, chunks: Any, top_k: int = 5
        ) -> tuple[list[RetrievedChunk], float]:
            del top_k
            captured_rerank_queries.append(query)
            return list(chunks), 3.0

    class _FakeEmbedder:
        model_name = "fake"
        dim = 384

        def get_tokenizer(self) -> Any:
            raise NotImplementedError

        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[0.1] * 384 for _ in texts]

    class _FakeLLM:
        model_name = "fake-gemini"

        def __init__(self, *, fail_rewrite: bool = False) -> None:
            self._fail = fail_rewrite

        async def generate_structured(self, **kwargs: Any) -> tuple[Any, LLMUsage]:
            del kwargs
            if self._fail:
                raise RuntimeError("rewrite timeout")
            return (
                SingleQueryRewrite(rewritten_query="Ukraine Geneva talks 2026"),
                LLMUsage(model="fake-gemini", input_tokens=25, output_tokens=10, latency_ms=12.0),
            )

        async def generate_text(self, **kwargs: Any) -> tuple[str, LLMUsage]:
            del kwargs
            return (
                f"Talks held in Geneva [{fake_chunk.chunk_id}].",
                LLMUsage(model="fake-gemini", input_tokens=100, output_tokens=20, latency_ms=40.0),
            )

    monkeypatch.setattr("gdelt_intel.pipelines.hybrid_rag.hybrid_retrieve", _fake_hybrid_retrieve)
    auth_ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u1")

    pipe_ok = HybridRAGPipeline(
        embedder=_FakeEmbedder(),
        llm=_FakeLLM(fail_rewrite=False),
        version="v0.2c",
        enable_query_rewrite=True,
        reranker=_RecordingReranker(),
    )
    out_ok = await pipe_ok.run(
        conn=None,
        question="Where were Ukraine talks?",
        auth_ctx=auth_ctx,  # type: ignore[arg-type]
    )
    assert captured_retrieve_queries[-1] == "Ukraine Geneva talks 2026"
    assert captured_rerank_queries[-1] == "Where were Ukraine talks?"
    assert out_ok.usage.input_tokens == 125
    assert out_ok.usage.output_tokens == 30
    assert "rewrite" in out_ok.stage_latency_ms

    pipe_fb = HybridRAGPipeline(
        embedder=_FakeEmbedder(),
        llm=_FakeLLM(fail_rewrite=True),
        version="v0.2c",
        enable_query_rewrite=True,
        reranker=_RecordingReranker(),
    )
    out_fb = await pipe_fb.run(
        conn=None,
        question="Where were Ukraine talks?",
        auth_ctx=auth_ctx,  # type: ignore[arg-type]
    )
    assert captured_retrieve_queries[-1] == "Where were Ukraine talks?"
    assert out_fb.usage.input_tokens == 100
    assert out_fb.usage.output_tokens == 20

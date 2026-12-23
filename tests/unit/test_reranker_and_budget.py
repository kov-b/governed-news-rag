"""Unit tests for CPU cross-encoder reranker and sentence-boundary budget packer."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest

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
async def test_the_same_ranking_is_done_once_where_that_is_switched_on() -> None:
    ranked: list[int] = []

    class Counting(_FakeCrossEncoder):
        def rerank(self, query: str, documents: Iterable[str], **kwargs: Any) -> list[float]:
            texts = list(documents)
            ranked.append(len(texts))
            return super().rerank(query, texts, **kwargs)

    chunks = [_mk_chunk(f"m{i}", "Spain " + "customs " * i) for i in range(4)]
    thrifty = CrossEncoderReranker(model=Counting(), remember=5)
    first, _ = await thrifty.rerank(query="Spain customs", chunks=chunks, top_k=4)
    again, _ = await thrifty.rerank(query="Spain customs", chunks=chunks[::-1], top_k=4)
    assert ranked == [4] and first == again
    more = [*chunks, _mk_chunk("new", "Spain port")]  # only the new passage is left to do
    await thrifty.rerank(query="Spain customs", chunks=more, top_k=4)
    await thrifty.rerank(query="Spain", chunks=chunks[:3], top_k=3)  # and another question
    assert ranked == [4, 1, 3]
    assert len(thrifty._known) == 5

    ranked.clear()
    usual = CrossEncoderReranker(model=Counting())  # off, unless somebody switches it on
    for _ in range(2):
        await usual.rerank(query="Spain", chunks=chunks, top_k=4)
    assert ranked == [4, 4]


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
async def test_only_one_ranking_runs_at_a_time() -> None:
    """Six at once needed more memory than the container has, and it was killed for everybody."""
    running: list[int] = []
    most = 0

    class SlowModel:
        def rerank(
            self, query: str, documents: Iterable[str], batch_size: int = 64, **kwargs: Any
        ) -> list[float]:
            nonlocal most
            running.append(1)
            most = max(most, len(running))
            time.sleep(0.02)
            running.pop()
            return [0.5 for _ in documents]

    ranker = CrossEncoderReranker(model=SlowModel())
    chunk = _mk_chunk("one", "A single passage.")
    await asyncio.gather(*(ranker.rerank(query="q", chunks=[chunk]) for _ in range(5)))
    assert most == 1

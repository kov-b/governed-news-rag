"""Cross-encoder reranker that runs on the CPU and is loaded once at startup."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol

from fastembed.rerank.cross_encoder import TextCrossEncoder

from gdelt_intel.retrieval.dense import RetrievedChunk


class _CrossEncoderModelProtocol(Protocol):
    def rerank(
        self, query: str, documents: Iterable[str], batch_size: int = 64, **kwargs: Any
    ) -> Iterable[float]: ...


class CrossEncoderReranker:
    """Thread-offloaded cross-encoder rescorer over top-N hybrid candidates."""

    def __init__(
        self,
        *,
        model_name: str = "Xenova/ms-marco-MiniLM-L-12-v2",
        cache_dir: Path | None = None,
        batch_size: int = 16,
        model: _CrossEncoderModelProtocol | None = None,
    ) -> None:
        self.model_name = model_name
        self._batch_size = batch_size
        if model is not None:
            self._model: _CrossEncoderModelProtocol = model
        else:
            self._model = TextCrossEncoder(
                model_name=model_name,
                cache_dir=str(cache_dir) if cache_dir is not None else None,
                providers=["CPUExecutionProvider"],
            )

    def _score_sync(self, query: str, docs: list[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, docs, batch_size=self._batch_size)]

    async def rerank(
        self,
        *,
        query: str,
        chunks: Sequence[RetrievedChunk],
        top_k: int = 5,
    ) -> tuple[list[RetrievedChunk], float]:
        """Score candidates in a worker thread and return the best `top_k`, plus the time taken.

        A passage that contains the record number the question asked for stays ahead of the rest:
        the model scores by topic, and to it "ACM-2048" and "ACM-2046" look the same.
        """
        if top_k <= 0:
            raise ValueError("top_k must be >= 1")
        if not chunks:
            return [], 0.0

        docs = [f"{ch.title}\n{ch.text}" if ch.title else ch.text for ch in chunks]
        t0 = time.perf_counter()
        scores = await asyncio.to_thread(self._score_sync, query, docs)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        scored: list[RetrievedChunk] = [
            ch.model_copy(update={"rerank_score": round(float(sc), 6)})
            for ch, sc in zip(chunks, scores, strict=True)
        ]
        scored.sort(
            key=lambda c: (
                not c.exact_match,
                -(c.rerank_score if c.rerank_score is not None else -1e9),
                str(c.chunk_id),
            )
        )
        return scored[:top_k], latency_ms

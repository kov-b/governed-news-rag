"""Cross-encoder reranker that runs on the CPU and is loaded once at startup."""

from __future__ import annotations

import asyncio
import hashlib
import time
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Protocol

from fastembed.rerank.cross_encoder import TextCrossEncoder

from gdelt_intel.own_document import OWN_DOCUMENT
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
        batch_size: int = 4,
        remember: int = 0,
        model: _CrossEncoderModelProtocol | None = None,
    ) -> None:
        """`remember` is how many scores to keep, so that the same question isn't computed twice."""
        self.model_name = model_name
        self._batch_size = batch_size
        self._remember = remember
        self._known: dict[bytes, float] = {}
        # One ranking at a time. The model uses every core as it is, and each ranking needs some
        # hundred megabytes: six at once needed more than 2 GB, and the whole container was killed.
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rerank")
        if model is not None:
            self._model: _CrossEncoderModelProtocol = model
        else:
            self._model = TextCrossEncoder(
                model_name=model_name,
                cache_dir=str(cache_dir) if cache_dir is not None else None,
                providers=["CPUExecutionProvider"],
                # Give memory back after each ranking. Kept for next time, together with batches
                # of 16, it was 800 MB more. The scores are the same.
                enable_cpu_mem_arena=False,
            )

    def _score_sync(
        self, query: str, docs: list[str], forget: frozenset[int] = frozenset()
    ) -> list[float]:
        keys = [
            hashlib.blake2b(f"{query}\0{doc}".encode(), digest_size=16).digest() for doc in docs
        ]
        known = {key: self._known[key] for key in keys if key in self._known}
        new = [i for i, key in enumerate(keys) if key not in known]
        if new:
            scores = self._model.rerank(query, [docs[i] for i in new], batch_size=self._batch_size)
            known |= {keys[i]: float(score) for i, score in zip(new, scores, strict=True)}
        if self._remember:
            self._known |= {key: known[key] for i, key in enumerate(keys) if i not in forget}
            while len(self._known) > self._remember:
                del self._known[next(iter(self._known))]  # the oldest
        return [known[key] for key in keys]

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
        # Of what a visitor brought along nothing stays behind, not even its fingerprint.
        forget = frozenset(i for i, ch in enumerate(chunks) if ch.source_type == OWN_DOCUMENT)
        t0 = time.perf_counter()
        scores = await asyncio.get_running_loop().run_in_executor(
            self._worker, self._score_sync, query, docs, forget
        )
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

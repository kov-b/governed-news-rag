"""CPU-only ONNX text embedding via `fastembed` running off the asyncio event loop."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, cast

import numpy as np
from fastembed import TextEmbedding
from tokenizers import Tokenizer

from gdelt_intel.ingestion.chunker import TokenizerProtocol


class EmbedderProtocol(Protocol):
    """Abstract embedder interface enabling deterministic fakes in unit tests."""

    @property
    def model_name(self) -> str: ...

    @property
    def dim(self) -> int: ...

    def get_tokenizer(self) -> TokenizerProtocol: ...

    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class FastEmbedder:
    """Batched CPU ONNX embedder (`BAAI/bge-small-en-v1.5`, 384-d L2-normalized)."""

    def __init__(
        self,
        *,
        model_name: str = "BAAI/bge-small-en-v1.5",
        cache_dir: Path = Path(".cache/fastembed"),
        batch_size: int = 64,
        dim: int = 384,
        providers: Sequence[str] | None = None,
    ) -> None:
        self._model_name = model_name
        self._cache_dir = cache_dir
        self._batch_size = batch_size
        self._dim = dim
        self._providers = tuple(providers) if providers is not None else None
        self._model: Any | None = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dim(self) -> int:
        return self._dim

    def _ensure_loaded(self) -> Any:
        if self._model is None:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            kwargs: dict[str, Any] = {
                "model_name": self._model_name,
                "cache_dir": str(self._cache_dir),
            }
            if self._providers is not None:
                kwargs["providers"] = list(self._providers)
            self._model = TextEmbedding(**kwargs)
        return self._model

    def get_tokenizer(self) -> TokenizerProtocol:
        """Return an untruncated clone of `tokenizers.Tokenizer` for exact multi-chunking."""
        model = self._ensure_loaded()
        raw_tok = model.model.tokenizer
        if hasattr(raw_tok, "to_str"):
            cloned = Tokenizer.from_str(raw_tok.to_str())
            cloned.no_truncation()
            return cast("TokenizerProtocol", cloned)
        return cast("TokenizerProtocol", raw_tok)

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._ensure_loaded()
        vectors: list[list[float]] = []
        for vec in model.embed(texts, batch_size=self._batch_size):
            arr = np.asarray(vec, dtype=np.float32)
            norm = float(np.linalg.norm(arr))
            if norm > 0.0:
                arr = arr / norm
            vectors.append(arr.tolist())
        return vectors

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Compute normalized embeddings in a worker thread so the event loop stays non-blocking."""
        return await asyncio.to_thread(self._embed_sync, texts)

    async def embed_with_timing(self, texts: list[str]) -> tuple[list[list[float]], float]:
        """Embed texts and return `(vectors, elapsed_seconds)`."""
        t0 = time.perf_counter()
        vectors = await self.embed_texts(texts)
        return vectors, round(time.perf_counter() - t0, 4)

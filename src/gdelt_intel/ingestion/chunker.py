"""Token-aware chunking (`512` tokens / `64` overlap for tenant docs; 1 chunk per event card)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Protocol


class TokenizerProtocol(Protocol):
    """Minimal tokenizer interface matching HuggingFace `tokenizers.Tokenizer`."""

    def encode(self, sequence: str, add_special_tokens: bool = False) -> Any: ...

    def decode(self, ids: list[int], skip_special_tokens: bool = True) -> str: ...


class WhitespaceFallbackTokenizer:
    """Deterministic unit-test tokenizer mapping whitespace-delimited words to integer IDs."""

    def __init__(self) -> None:
        self._vocab: dict[str, int] = {}
        self._inv: dict[int, str] = {}

    def encode(self, sequence: str, add_special_tokens: bool = False) -> Any:
        del add_special_tokens
        ids: list[int] = []
        for word in sequence.split():
            if word not in self._vocab:
                idx = len(self._vocab) + 1
                self._vocab[word] = idx
                self._inv[idx] = word
            ids.append(self._vocab[word])

        class _Enc:
            def __init__(self, tok_ids: list[int]) -> None:
                self.ids = tok_ids

        return _Enc(ids)

    def decode(self, ids: list[int], skip_special_tokens: bool = True) -> str:
        del skip_special_tokens
        return " ".join(self._inv[i] for i in ids if i in self._inv)


@dataclass(frozen=True, slots=True)
class TextChunk:
    """Single text chunk ready for embedding and insertion."""

    chunk_index: int
    text: str
    token_count: int


def compute_token_stats(counts: list[int]) -> dict[str, int | float]:
    """Compute min, p50, p95, and max token counts."""
    if not counts:
        return {"count": 0, "min": 0, "p50": 0.0, "p95": 0.0, "max": 0}
    ordered = sorted(counts)

    def _pct(p: float) -> float:
        idx = (len(ordered) - 1) * p
        lo = math.floor(idx)
        hi = math.ceil(idx)
        if lo == hi:
            return float(ordered[lo])
        return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo), 2)

    return {
        "count": len(ordered),
        "min": ordered[0],
        "p50": _pct(0.50),
        "p95": _pct(0.95),
        "max": ordered[-1],
    }


class TokenChunker:
    """Splits tenant docs into 512-token chunks (64 overlap) and keeps event cards whole."""

    def __init__(
        self,
        tokenizer: TokenizerProtocol,
        *,
        max_tokens: int = 512,
        overlap_tokens: int = 64,
    ) -> None:
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        if overlap_tokens < 0 or overlap_tokens >= max_tokens:
            raise ValueError("overlap_tokens must satisfy 0 <= overlap < max_tokens")
        self._tokenizer = tokenizer
        self._max_tokens = max_tokens
        self._overlap = overlap_tokens

    def count_tokens(self, text: str) -> int:
        """Return exact token count under the embedding tokenizer."""
        if not text.strip():
            return 0
        encoded = self._tokenizer.encode(text, add_special_tokens=False)
        return len(encoded.ids)

    def chunk_event_card(self, text: str) -> list[TextChunk]:
        """Keep each rendered GDELT event card as a single chunk."""
        return [TextChunk(chunk_index=0, text=text, token_count=self.count_tokens(text))]

    def chunk_document(self, text: str) -> list[TextChunk]:
        """Split a tenant document into sliding token windows with `overlap_tokens` overlap."""
        cleaned = text.strip()
        if not cleaned:
            return []
        encoded = self._tokenizer.encode(cleaned, add_special_tokens=False)
        ids = list(encoded.ids)
        if len(ids) <= self._max_tokens:
            return [TextChunk(chunk_index=0, text=cleaned, token_count=len(ids))]

        raw_offsets = getattr(encoded, "offsets", None)
        offsets: list[tuple[int, int]] | None = (
            list(raw_offsets) if raw_offsets is not None and len(raw_offsets) == len(ids) else None
        )

        step = self._max_tokens - self._overlap
        chunks: list[TextChunk] = []
        idx = 0
        pos = 0
        while pos < len(ids):
            end_pos = min(pos + self._max_tokens, len(ids))
            window = ids[pos:end_pos]
            chunk_text = ""
            if offsets is not None:
                win_offsets = [pair for pair in offsets[pos:end_pos] if pair[1] > pair[0]]
                if win_offsets:
                    chunk_text = cleaned[win_offsets[0][0] : win_offsets[-1][1]].strip()
            if not chunk_text:
                chunk_text = self._tokenizer.decode(window, skip_special_tokens=True).strip()
            if chunk_text:
                chunks.append(
                    TextChunk(
                        chunk_index=idx,
                        text=chunk_text,
                        token_count=len(window),
                    )
                )
                idx += 1
            if end_pos >= len(ids):
                break
            pos += step
        return chunks

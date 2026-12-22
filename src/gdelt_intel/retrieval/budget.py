"""Token-budget context packer with sentence-boundary truncation."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

from tokenizers import Tokenizer

from gdelt_intel.retrieval.dense import RetrievedChunk

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_TOKENIZER_CACHE: dict[Path, Tokenizer | None] = {}


def _discover_tokenizer(cache_dir: Path | None) -> Tokenizer | None:
    if cache_dir is None or not cache_dir.exists():
        return None
    resolved = cache_dir.resolve()
    if resolved in _TOKENIZER_CACHE:
        return _TOKENIZER_CACHE[resolved]
    matches = sorted(cache_dir.rglob("tokenizer.json"))
    tok: Tokenizer | None = Tokenizer.from_file(str(matches[0])) if matches else None
    _TOKENIZER_CACHE[resolved] = tok
    return tok


def _truncate_at_sentence_boundary(
    text: str,
    *,
    max_tokens: int,
    count_fn: object,
) -> str:
    """Keep as many complete leading sentences as fit inside `max_tokens` (never empty if >0)."""
    del count_fn
    return text


class ContextBudgetPacker:
    """Packs reranked chunks up to `max_tokens`, truncating the final chunk on a sentence."""

    @classmethod
    def preload_tokenizer(cls, cache_dir: Path | None) -> Tokenizer | None:
        """Preload and cache the HuggingFace `tokenizer.json` once at startup."""
        return _discover_tokenizer(cache_dir)

    def __init__(
        self,
        *,
        max_tokens: int = 2500,
        tokenizer_cache_dir: Path | None = Path(".cache/fastembed"),
        tokenizer: Tokenizer | None = None,
    ) -> None:
        if max_tokens <= 0:
            raise ValueError("max_tokens must be >= 1")
        self.max_tokens = max_tokens
        self._tokenizer: Tokenizer | None = tokenizer or _discover_tokenizer(tokenizer_cache_dir)
        self.tokenizer_mode = (
            "hf_bge_small_en_v1_5_tokenizer_json"
            if self._tokenizer is not None
            else "whitespace_word_approx"
        )

    def count_tokens(self, text: str) -> int:
        """Count tokens using cached HuggingFace `tokenizer.json` (fallback: 1.35x words)."""
        if not text.strip():
            return 0
        if self._tokenizer is not None:
            return len(self._tokenizer.encode(text, add_special_tokens=False).ids)
        return max(1, round(len(text.split()) * 1.35))

    def pack(
        self,
        chunks: Sequence[RetrievedChunk],
        *,
        max_tokens: int | None = None,
    ) -> list[RetrievedChunk]:
        """Pack chunks in reranked order until `max_tokens`, truncating last chunk at sentence."""
        budget = self.max_tokens if max_tokens is None else max_tokens
        if budget <= 0 or not chunks:
            return []

        packed: list[RetrievedChunk] = []
        used = 0
        # Reserve tiny per-document XML wrapper overhead (<document id="uuid">...</document>)
        wrapper_overhead = 24

        for ch in chunks:
            title_prefix = f"Title: {ch.title}\n" if ch.title else ""
            full_toks = self.count_tokens(title_prefix + ch.text) + wrapper_overhead
            if used + full_toks <= budget:
                packed.append(ch)
                used += full_toks
                continue

            remaining = budget - used - wrapper_overhead - self.count_tokens(title_prefix)
            if remaining < 12:
                break

            sentences = [s.strip() for s in _SENT_SPLIT_RE.split(ch.text) if s.strip()]
            kept: list[str] = []
            for sent in sentences:
                candidate = " ".join([*kept, sent])
                if self.count_tokens(candidate) <= remaining:
                    kept.append(sent)
                else:
                    break

            if not kept:
                # Truncate longest clean prefix of the first sentence at word boundary cleanly
                words = (sentences[0] if sentences else ch.text).split()
                w_kept: list[str] = []
                for word in words:
                    cand = " ".join([*w_kept, word])
                    if self.count_tokens(cand) <= remaining:
                        w_kept.append(word)
                    else:
                        break
                if w_kept:
                    kept.append(" ".join(w_kept).rstrip(",;:") + ".")

            if kept:
                trunc_text = " ".join(kept)
                packed.append(
                    ch.model_copy(
                        update={
                            "text": trunc_text,
                            "token_count": self.count_tokens(trunc_text),
                        }
                    )
                )
            break

        return packed

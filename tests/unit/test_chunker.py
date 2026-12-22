"""Unit tests for token-aware chunking and optional BigQuery loader cost guard."""

from __future__ import annotations

import pytest

from gdelt_intel.ingestion.chunker import (
    TokenChunker,
    WhitespaceFallbackTokenizer,
    compute_token_stats,
)


@pytest.mark.unit
def test_token_chunker_splits_with_overlap_and_computes_stats() -> None:
    tok = WhitespaceFallbackTokenizer()
    chunker = TokenChunker(tok, max_tokens=10, overlap_tokens=3)

    short_chunks = chunker.chunk_event_card("one two three four five")
    assert len(short_chunks) == 1
    assert short_chunks[0].token_count == 5

    long_text = " ".join(f"w{i}" for i in range(22))
    chunks = chunker.chunk_document(long_text)
    assert len(chunks) == 3
    assert chunks[0].token_count == 10
    assert chunks[1].text.split()[:3] == chunks[0].text.split()[-3:]
    assert chunks[2].text.split()[-1] == "w21"

    stats = compute_token_stats([5, 10, 10, 20])
    assert stats["min"] == 5
    assert stats["max"] == 20
    assert stats["p50"] == 10.0

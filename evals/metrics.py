"""Small pure functions behind the scores."""

from __future__ import annotations

import math
from collections.abc import Sequence

from evals.schemas import GoldSpan, Passage


def span_char_coverage(chunk_text: str, span_text: str) -> float:
    """Compute fraction of `span_text` characters covered continuously by `chunk_text`."""
    if not span_text or not chunk_text:
        return 0.0
    if span_text in chunk_text:
        return 1.0
    if chunk_text in span_text:
        return len(chunk_text) / len(span_text)

    max_k = min(len(chunk_text), len(span_text))
    best = 0
    for k in range(max_k, 0, -1):
        if chunk_text.endswith(span_text[:k]) or chunk_text.startswith(span_text[-k:]):
            best = k
            break
    return best / len(span_text)


def found_at_k(
    passages: Sequence[Passage], spans: Sequence[GoldSpan], *, k: int = 5
) -> float | None:
    """Share of the passages that prove the answer which are among the first k (recall@k).

    A passage counts when it comes from the right document and holds at least half of the proof.
    """
    if not spans:
        return None
    top = passages[:k]
    hit = sum(
        any(
            p.doc_id == str(span.doc_id) and span_char_coverage(p.text, span.text) >= 0.5
            for p in top
        )
        for span in spans
    )
    return hit / len(spans)


def percentile_linear(values: Sequence[float], q: float) -> float:
    """Compute quantile `q` in [0, 1] using linear interpolation (`(n - 1) * q`)."""
    if not values:
        return 0.0
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return ordered[0]
    pos = max(0.0, min(1.0, q)) * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return ordered[lo]
    frac = pos - lo
    return ordered[lo] + frac * (ordered[hi] - ordered[lo])

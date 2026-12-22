"""Unit and property tests for Reciprocal Rank Fusion (`rrf_fuse`) (§P3.2)."""

from __future__ import annotations

import uuid

import pytest

from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.hybrid import rrf_fuse


def _chunk(seed: str, *, cos: float = 0.0, fts: float | None = None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid5(uuid.NAMESPACE_DNS, seed),
        doc_id=uuid.uuid5(uuid.NAMESPACE_URL, f"doc/{seed}"),
        tenant_id="global_public",
        access_role="public",
        source_type="gdelt_event",
        text=f"text for {seed}",
        cosine_similarity=cos,
        fts_score=fts,
    )


@pytest.mark.unit
def test_rrf_order_invariance_and_input_immutability() -> None:
    a = _chunk("a", cos=0.9)
    b = _chunk("b", cos=0.8)
    c = _chunk("c", fts=0.7)
    d = _chunk("d", cos=0.6, fts=0.9)

    dense_list = [a, b, d]
    fts_list = [c, d]

    fused_1 = rrf_fuse([dense_list, fts_list], k=60)
    fused_2 = rrf_fuse([fts_list, dense_list], k=60)

    assert [x.chunk_id for x in fused_1] == [x.chunk_id for x in fused_2]
    assert [x.rrf_score for x in fused_1] == [x.rrf_score for x in fused_2]
    # Inputs remain unmutated (`rrf_score` still None)
    assert all(x.rrf_score is None for x in dense_list + fts_list)


@pytest.mark.unit
def test_rrf_monotonicity_duplicates_merged_and_tiebreak() -> None:
    # Shared item appears in both lists, strictly outranking single-list rank-2 item
    shared = _chunk("shared", cos=0.5, fts=None)
    shared_fts = _chunk("shared", cos=0.0, fts=0.8)
    only_r1 = _chunk("only_r1", cos=0.95)
    only_r2 = _chunk("only_r2", fts=0.95)

    # Duplicate inside same list is ignored on 2nd appearance
    fused = rrf_fuse([[only_r1, shared, shared], [only_r2, shared_fts]], k=60)
    by_id = {c.chunk_id: c for c in fused}
    assert len(fused) == 3
    assert by_id[shared.chunk_id].cosine_similarity == pytest.approx(0.5)
    assert by_id[shared.chunk_id].fts_score == pytest.approx(0.8)
    # 1/(60+2) + 1/(60+2) = 2/62 > 1/61
    assert fused[0].chunk_id == shared.chunk_id

    # Deterministic tie-breaking by str(chunk_id) when identical single-list ranks occur
    x = _chunk("item-alpha", cos=0.7)
    y = _chunk("item-beta", fts=0.7)
    tie_fused = rrf_fuse([[x], [y]], k=60)
    expected_ids = sorted([str(x.chunk_id), str(y.chunk_id)])
    assert [str(c.chunk_id) for c in tie_fused] == expected_ids
    assert tie_fused[0].rrf_score == tie_fused[1].rrf_score

    # Lower rank strictly increases RRF contribution
    for i in range(len(fused) - 1):
        assert (fused[i].rrf_score or 0.0) >= (fused[i + 1].rrf_score or 0.0)

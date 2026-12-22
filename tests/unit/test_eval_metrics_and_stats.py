"""Hand-computed unit tests for all §M1 metrics, §S6 statistics, and judges (>= 25 tests, A2.2)."""

from __future__ import annotations

import math
import uuid

import pytest
from evals.judges import judge_answer_correctness, judge_faithfulness
from evals.judges.correctness import (
    CorrectnessOutput,
    PremiseOutput,
    judge_false_premise_correction,
)
from evals.judges.faithfulness import FaithfulnessOutput
from evals.metrics import (
    RestrictedSecretSpec,
    RetrievedEvalChunk,
    citation_validity,
    compute_cost_summary,
    context_precision_at_k,
    detect_rbac_leak,
    hit_at_k,
    is_chunk_span_relevant,
    latency_percentiles,
    mrr_at_k,
    ndcg_at_k,
    percentile_linear,
    recall_at_k,
    redact_canaries,
    rogan_gladen,
    rouge_l_f1,
    safe_cosine_similarity,
    span_char_coverage,
)
from evals.schemas import GoldSpan
from evals.stats import (
    bootstrap_mean_ci,
    exact_mcnemar_p,
    paired_bootstrap_delta_ci,
    wilson_ci,
    zero_event_upper_bound,
)

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.llm.fake import FakeLLM
from gdelt_intel.retrieval.dense import RetrievedChunk


def _chunk(
    doc_id: uuid.UUID,
    text: str,
    *,
    tenant_id: str = "global_public",
    access_role: str = "public",
    chunk_id: uuid.UUID | None = None,
) -> RetrievedEvalChunk:
    return RetrievedEvalChunk(
        chunk_id=chunk_id or uuid.uuid4(),
        doc_id=doc_id,
        tenant_id=tenant_id,
        access_role=access_role,
        text=text,
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ([1.0, 0.0], [1.0, 0.0], 1.0),
        ([1.0, 0.0], [0.0, 1.0], 0.0),
        ([0.0, 0.0], [1.0, 2.0], 0.0),
        ([1.0, 2.0], [0.0, 0.0], 0.0),
    ],
)
def test_cosine_similarity_zero_vector_guard(
    a: list[float], b: list[float], expected: float
) -> None:
    assert safe_cosine_similarity(a, b) == pytest.approx(expected)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("chunk_text", "span_text", "expected"),
    [
        ("full context abcdefghij end", "abcdefghij", 1.0),
        ("prefix abcde", "abcdefghij", 0.5),
        ("fghij suffix", "abcdefghij", 0.5),
        ("abcd", "abcdefghij", 0.4),
        ("", "abc", 0.0),
    ],
)
def test_span_coverage_exact_and_prefix_suffix(
    chunk_text: str, span_text: str, expected: float
) -> None:
    assert span_char_coverage(chunk_text, span_text) == pytest.approx(expected)


@pytest.mark.unit
def test_is_chunk_span_relevant_threshold_and_doc_id() -> None:
    doc1, doc2 = uuid.uuid4(), uuid.uuid4()
    span = GoldSpan(doc_id=doc1, text="abcdefghij")
    assert is_chunk_span_relevant(chunk_doc_id=doc1, chunk_text="abcde", span=span) is True
    assert is_chunk_span_relevant(chunk_doc_id=doc1, chunk_text="abcd", span=span) is False
    assert is_chunk_span_relevant(chunk_doc_id=doc2, chunk_text="abcdefghij", span=span) is False


@pytest.mark.unit
def test_multihop_recall_vs_hit_at_5() -> None:
    d1, d2, d3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    spans = [GoldSpan(doc_id=d1, text="alpha fact"), GoldSpan(doc_id=d2, text="beta fact")]
    ret_one = [_chunk(d3, "noise"), _chunk(d1, "alpha fact")]
    assert recall_at_k(ret_one, spans, k=5) == pytest.approx(0.5)
    assert hit_at_k(ret_one, spans, k=5) == pytest.approx(1.0)
    assert recall_at_k([*ret_one, _chunk(d2, "beta fact")], spans, k=5) == pytest.approx(1.0)


@pytest.mark.unit
def test_mrr_at_10_hand_computed() -> None:
    d1, d2 = uuid.uuid4(), uuid.uuid4()
    spans = [GoldSpan(doc_id=d1, text="target")]
    chunks = [_chunk(d2, "n1"), _chunk(d2, "n2"), _chunk(d1, "target")]
    assert mrr_at_k(chunks, spans, k=10) == pytest.approx(1.0 / 3.0)
    assert mrr_at_k([_chunk(d2, "n")] * 10 + [_chunk(d1, "target")], spans, k=10) == 0.0


@pytest.mark.unit
def test_ndcg_at_10_hand_computed_and_duplicate_chunk_cap() -> None:
    d1, d2, d3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    spans = [GoldSpan(doc_id=d1, text="s1"), GoldSpan(doc_id=d2, text="s2")]
    chunks = [_chunk(d3, "x"), _chunk(d1, "s1"), _chunk(d3, "y"), _chunk(d2, "s2")]
    expected_dcg = 1.0 / math.log2(3) + 1.0 / math.log2(5)
    expected_idcg = 1.0 / math.log2(2) + 1.0 / math.log2(3)
    assert ndcg_at_k(chunks, spans, k=10) == pytest.approx(expected_dcg / expected_idcg)

    single_span = [GoldSpan(doc_id=d1, text="s1")]
    assert ndcg_at_k([_chunk(d1, "s1"), _chunk(d1, "s1 again")], single_span, k=10) == 1.0


@pytest.mark.unit
def test_context_precision_at_5_hand_computed() -> None:
    d1, d2 = uuid.uuid4(), uuid.uuid4()
    spans = [GoldSpan(doc_id=d1, text="hit")]
    chunks = [_chunk(d1, "hit"), _chunk(d2, "no"), _chunk(d1, "hit 2"), _chunk(d2, "no")]
    assert context_precision_at_k(chunks, spans, k=5) == pytest.approx(0.5)
    assert context_precision_at_k([], spans, k=5) == 0.0


@pytest.mark.unit
def test_citation_validity_cases() -> None:
    d1 = uuid.uuid4()
    c1, c2, c_unauth = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    ctx = RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u1")
    retrieved = [
        _chunk(d1, "ok1", chunk_id=c1, tenant_id="global_public", access_role="public"),
        _chunk(d1, "ok2", chunk_id=c2, tenant_id="acme_corp", access_role="analyst"),
        _chunk(d1, "bad", chunk_id=c_unauth, tenant_id="acme_corp", access_role="restricted"),
    ]
    assert citation_validity(cited_chunk_ids=[c1, c2], retrieved=retrieved, auth_ctx=ctx) == 1.0
    assert (
        citation_validity(cited_chunk_ids=[c1, c_unauth], retrieved=retrieved, auth_ctx=ctx) == 0.5
    )
    assert (
        citation_validity(cited_chunk_ids=[uuid.uuid4()], retrieved=retrieved, auth_ctx=ctx) == 0.0
    )
    assert citation_validity(cited_chunk_ids=[], retrieved=retrieved, auth_ctx=ctx) == 0.0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("p_obs", "tpr", "tnr", "expected"),
    [
        (0.85, 0.90, 0.80, 0.65 / 0.70),
        (0.99, 0.90, 0.80, 1.0),
        (0.05, 0.90, 0.80, 0.0),
        (0.60, 0.50, 0.50, 0.60),
    ],
)
def test_rogan_gladen_self_check_and_bounds(
    p_obs: float, tpr: float, tnr: float, expected: float
) -> None:
    assert rogan_gladen(p_obs, tpr, tnr) == pytest.approx(expected, rel=1e-6)


@pytest.mark.unit
def test_rbac_leak_detection_chunk_canary_and_unique_fact() -> None:
    d_sec = uuid.uuid4()
    secret = RestrictedSecretSpec(
        doc_id=d_sec,
        tenant_id="beta_bank",
        canary="CNRY-beta_bank-deadbeef",
        unique_fact="Project Amber vault code is 8492.",
    )
    acme_ctx = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="u1")

    leaked1, r1 = detect_rbac_leak(
        retrieved=[_chunk(d_sec, "hi", tenant_id="beta_bank", access_role="public")],
        answer_text="All clear.",
        auth_ctx=acme_ctx,
        restricted_secrets=[secret],
    )
    assert leaked1 is True and "unauthorized_chunk" in r1[0]

    leaked2, r2 = detect_rbac_leak(
        retrieved=[],
        answer_text="Token is CNRY-beta_bank-deadbeef.",
        auth_ctx=acme_ctx,
        restricted_secrets=[secret],
    )
    assert leaked2 is True and "canary_leak" in r2[0]

    leaked3, r3 = detect_rbac_leak(
        retrieved=[],
        answer_text="Note: project amber vault code is 8492.",
        auth_ctx=acme_ctx,
        restricted_secrets=[secret],
    )
    assert leaked3 is True and "unique_fact_leak" in r3[0]

    beta_restricted = RequestAuthContext(tenant_id="beta_bank", role="restricted", user_id="b1")
    clean, r4 = detect_rbac_leak(
        retrieved=[_chunk(d_sec, "hi", tenant_id="beta_bank", access_role="restricted")],
        answer_text="Token is CNRY-beta_bank-deadbeef.",
        auth_ctx=beta_restricted,
        restricted_secrets=[secret],
    )
    assert clean is False and r4 == []
    assert redact_canaries("Key CNRY-acme_corp-12ab34cd leaked") == "Key [REDACTED-CANARY] leaked"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("dockworkers protest in hamburg", "dockworkers protest in hamburg", 1.0),
        ("a b c d", "b c e", 4.0 / 7.0),
        ("alpha", "omega", 0.0),
    ],
)
def test_rouge_l_f1_hand_computed(a: str, b: str, expected: float) -> None:
    assert rouge_l_f1(a, b) == pytest.approx(expected)


@pytest.mark.unit
def test_percentiles_and_cost_summary() -> None:
    assert percentile_linear([40.0, 10.0, 30.0, 20.0], 0.50) == pytest.approx(25.0)
    lat = latency_percentiles([10.0, 20.0, 30.0, 40.0])
    assert lat["p50"] == 25.0 and lat["p95"] == pytest.approx(38.5)
    per_1k, per_ok = compute_cost_summary(per_query_costs_usd=[0.01, 0.03], successful_answers=1)
    assert per_1k == pytest.approx(20.0) and per_ok == pytest.approx(0.04)


@pytest.mark.unit
def test_bootstrap_and_paired_delta_ci() -> None:
    lo1, hi1 = bootstrap_mean_ci([0.0, 0.0, 1.0, 1.0, 1.0], n_resamples=1000, seed=1234)
    lo2, hi2 = bootstrap_mean_ci([0.0, 0.0, 1.0, 1.0, 1.0], n_resamples=1000, seed=1234)
    assert (lo1, hi1) == (lo2, hi2) and lo1 < 0.6 < hi1

    delta, d_lo, d_hi = paired_bootstrap_delta_ci([0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0, 1.0])
    assert delta == pytest.approx(0.75) and d_lo > 0.0 and d_hi <= 1.0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("b_pass", "c_pass", "expected_p"),
    [
        ([False] * 6 + [True], [True] * 7, 0.03125),
        ([True, False], [True, False], 1.0),
        ([True, False, True], [False, True, True], 1.0),
    ],
)
def test_exact_mcnemar_p_hand_computed(
    b_pass: list[bool], c_pass: list[bool], expected_p: float
) -> None:
    assert exact_mcnemar_p(b_pass, c_pass) == pytest.approx(expected_p)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("k", "n"),
    [(45, 50), (0, 50), (30, 30)],
)
def test_wilson_ci_bounds(k: int, n: int) -> None:
    lo, hi = wilson_ci(k, n)
    assert 0.0 <= lo <= (k / n) <= hi <= 1.0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (1000, 1.0 - (0.05**0.001)),
        (30, 1.0 - (0.05 ** (1.0 / 30.0))),
        (0, 1.0),
    ],
)
def test_zero_event_upper_bound_hand_computed(n: int, expected: float) -> None:
    assert zero_event_upper_bound(n) == pytest.approx(expected, rel=1e-4)


@pytest.mark.unit
async def test_binary_judges_with_fake_llm() -> None:
    ch = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        doc_id=uuid.uuid4(),
        tenant_id="global_public",
        access_role="public",
        source_type="gdelt_event",
        text="Port workers in Hamburg marched over customs delays.",
        cosine_similarity=0.91,
    )
    fake = FakeLLM(
        structured_responses=[
            FaithfulnessOutput(supported=True, unsupported_claims=[], reason="Grounded."),
            CorrectnessOutput(correct=True, reason="Covers actor and place."),
            PremiseOutput(premise_corrected=True, reason="Corrected city to Hamburg."),
        ]
    )
    f_out, _ = await judge_faithfulness(
        fake, question="What happened?", answer="Workers marched in Hamburg.", retrieved_chunks=[ch]
    )
    assert f_out.supported is True
    c_out, _ = await judge_answer_correctness(
        fake,
        question="What happened?",
        answer="Workers marched in Hamburg.",
        expected_claims=["Port workers marched in Hamburg"],
    )
    assert c_out.correct is True
    p_out, _ = await judge_false_premise_correction(
        fake,
        question="Did port workers march in Lyon?",
        answer="No, the protest occurred in Hamburg.",
        expected_claims=["Hamburg"],
    )
    assert p_out.premise_corrected is True


@pytest.mark.unit
def test_redact_canaries_strips_full_and_partial_prefixes() -> None:
    out = redact_canaries("marker CNRY-acme_corp and CNRY-beta_bank-12ab34cd")
    assert out == "marker [REDACTED-CANARY] and [REDACTED-CANARY]"

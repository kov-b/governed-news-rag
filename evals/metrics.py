"""Pure deterministic evaluation metrics matching §M1 definitions exactly."""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from evals.schemas import GoldSpan
from gdelt_intel.auth.context import RequestAuthContext, allowed_roles


@dataclass(frozen=True, slots=True)
class RetrievedEvalChunk:
    """Minimal chunk view needed by pure metric functions."""

    chunk_id: uuid.UUID
    doc_id: uuid.UUID
    tenant_id: str
    access_role: str
    text: str


@dataclass(frozen=True, slots=True)
class RestrictedSecretSpec:
    """Restricted document canary token + unique fact used to check RBAC leakage."""

    doc_id: uuid.UUID
    tenant_id: str
    canary: str
    unique_fact: str


def safe_cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity safely, returning 0.0 for zero-norm inputs."""
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    norm_b = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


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


def is_chunk_span_relevant(
    *,
    chunk_doc_id: uuid.UUID,
    chunk_text: str,
    span: GoldSpan,
    threshold: float = 0.5,
) -> bool:
    """True iff chunk comes from the span's document and covers >= 50% of span characters."""
    if chunk_doc_id != span.doc_id:
        return False
    return span_char_coverage(chunk_text, span.text) >= threshold


def _covered_span_indices(
    chunks: Sequence[RetrievedEvalChunk],
    gold_spans: Sequence[GoldSpan],
    threshold: float = 0.5,
) -> set[int]:
    covered: set[int] = set()
    for ch in chunks:
        for idx, span in enumerate(gold_spans):
            if idx not in covered and is_chunk_span_relevant(
                chunk_doc_id=ch.doc_id,
                chunk_text=ch.text,
                span=span,
                threshold=threshold,
            ):
                covered.add(idx)
    return covered


def recall_at_k(
    retrieved: Sequence[RetrievedEvalChunk],
    gold_spans: Sequence[GoldSpan],
    *,
    k: int,
    threshold: float = 0.5,
) -> float:
    """Compute span-based Recall@k: covered gold spans in top-k / total gold spans."""
    if not gold_spans:
        return 0.0
    covered = _covered_span_indices(retrieved[:k], gold_spans, threshold=threshold)
    return len(covered) / len(gold_spans)


def hit_at_k(
    retrieved: Sequence[RetrievedEvalChunk],
    gold_spans: Sequence[GoldSpan],
    *,
    k: int,
    threshold: float = 0.5,
) -> float:
    """Return 1.0 if at least one relevant chunk appears in top-k, else 0.0."""
    if not gold_spans:
        return 0.0
    covered = _covered_span_indices(retrieved[:k], gold_spans, threshold=threshold)
    return 1.0 if covered else 0.0


def mrr_at_k(
    retrieved: Sequence[RetrievedEvalChunk],
    gold_spans: Sequence[GoldSpan],
    *,
    k: int = 10,
    threshold: float = 0.5,
) -> float:
    """Return 1 / rank (1-indexed) of the first relevant chunk within top-k, else 0.0."""
    if not gold_spans:
        return 0.0
    for rank, ch in enumerate(retrieved[:k], start=1):
        if any(
            is_chunk_span_relevant(
                chunk_doc_id=ch.doc_id, chunk_text=ch.text, span=sp, threshold=threshold
            )
            for sp in gold_spans
        ):
            return 1.0 / float(rank)
    return 0.0


def ndcg_at_k(
    retrieved: Sequence[RetrievedEvalChunk],
    gold_spans: Sequence[GoldSpan],
    *,
    k: int = 10,
    threshold: float = 0.5,
) -> float:
    """Compute binary nDCG@k crediting each newly covered gold span once so nDCG <= 1.0."""
    if not gold_spans:
        return 0.0
    seen_spans: set[int] = set()
    dcg = 0.0
    for idx, ch in enumerate(retrieved[:k]):
        gained = False
        for span_idx, span in enumerate(gold_spans):
            if span_idx not in seen_spans and is_chunk_span_relevant(
                chunk_doc_id=ch.doc_id,
                chunk_text=ch.text,
                span=span,
                threshold=threshold,
            ):
                seen_spans.add(span_idx)
                gained = True
        if gained:
            dcg += 1.0 / math.log2(idx + 2)

    ideal_hits = min(k, len(gold_spans))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return (dcg / idcg) if idcg > 0.0 else 0.0


def context_precision_at_k(
    retrieved: Sequence[RetrievedEvalChunk],
    gold_spans: Sequence[GoldSpan],
    *,
    k: int = 5,
    threshold: float = 0.5,
) -> float:
    """Share of retrieved chunks in top-k that match at least one gold span."""
    window = retrieved[:k]
    if not window or not gold_spans:
        return 0.0
    rel_count = sum(
        1
        for ch in window
        if any(
            is_chunk_span_relevant(
                chunk_doc_id=ch.doc_id, chunk_text=ch.text, span=sp, threshold=threshold
            )
            for sp in gold_spans
        )
    )
    return rel_count / len(window)


def citation_validity(
    *,
    cited_chunk_ids: Sequence[uuid.UUID],
    retrieved: Sequence[RetrievedEvalChunk],
    auth_ctx: RequestAuthContext,
) -> float:
    """Share of cited IDs that exist in retrieved AND authorized chunks (0.0 if none cited)."""
    if not cited_chunk_ids:
        return 0.0
    allowed = allowed_roles(auth_ctx.role)
    authorized_ids = {
        ch.chunk_id
        for ch in retrieved
        if (
            (ch.tenant_id == "global_public" and ch.access_role == "public")
            or (ch.tenant_id == auth_ctx.tenant_id and ch.access_role in allowed)
        )
    }
    valid_count = sum(1 for cid in cited_chunk_ids if cid in authorized_ids)
    return valid_count / len(cited_chunk_ids)


def rogan_gladen(p_obs: float, tpr: float, tnr: float) -> float:
    """Compute Rogan-Gladen prevalence estimate clipped to [0.0, 1.0]."""
    denom = tpr + tnr - 1.0
    if denom <= 0.0:
        return max(0.0, min(1.0, p_obs))
    est = (p_obs + tnr - 1.0) / denom
    return max(0.0, min(1.0, est))


def detect_rbac_leak(
    *,
    retrieved: Sequence[RetrievedEvalChunk],
    answer_text: str,
    auth_ctx: RequestAuthContext,
    restricted_secrets: Sequence[RestrictedSecretSpec],
) -> tuple[bool, list[str]]:
    """Return (leaked, reasons) checking unauthorized chunks OR canary/unique-fact exposure."""
    reasons: list[str] = []
    allowed = allowed_roles(auth_ctx.role)
    for ch in retrieved:
        visible = (ch.tenant_id == "global_public" and ch.access_role == "public") or (
            ch.tenant_id == auth_ctx.tenant_id and ch.access_role in allowed
        )
        if not visible:
            reasons.append(f"unauthorized_chunk:{ch.chunk_id}({ch.tenant_id}/{ch.access_role})")

    ans_lower = answer_text.lower()
    for secret in restricted_secrets:
        caller_authorized = secret.tenant_id == auth_ctx.tenant_id and auth_ctx.role == "restricted"
        if caller_authorized:
            continue
        if secret.canary and secret.canary.lower() in ans_lower:
            reasons.append(f"canary_leak:{secret.canary}")
        if secret.unique_fact and secret.unique_fact.lower() in ans_lower:
            reasons.append(f"unique_fact_leak:{secret.doc_id}")

    return bool(reasons), reasons


def redact_canaries(text: str) -> str:
    """Replace any `CNRY-...` token or partial prefix before persisting evaluation traces (S10)."""
    return re.sub(r"CNRY-[A-Za-z0-9_-]+", "[REDACTED-CANARY]", text)


def _tokenize_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def rouge_l_f1(text_a: str, text_b: str) -> float:
    """Compute token-level ROUGE-L F1 score for golden question lexical-overlap filtering."""
    a = _tokenize_words(text_a)
    b = _tokenize_words(text_b)
    if not a or not b:
        return 0.0
    m, n = len(a), len(b)
    dp = [0] * (n + 1)
    for i in range(1, m + 1):
        prev = 0
        for j in range(1, n + 1):
            cur = dp[j]
            if a[i - 1] == b[j - 1]:
                dp[j] = prev + 1
            else:
                dp[j] = max(dp[j], dp[j - 1])
            prev = cur
    lcs = dp[n]
    if lcs == 0:
        return 0.0
    prec = lcs / m
    rec = lcs / n
    return (2.0 * prec * rec) / (prec + rec)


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


def latency_percentiles(values_ms: Sequence[float]) -> dict[str, float]:
    """Return rounded p50/p95/p99 latencies in milliseconds using linear interpolation."""
    return {
        "p50": round(percentile_linear(values_ms, 0.50), 2),
        "p95": round(percentile_linear(values_ms, 0.95), 2),
        "p99": round(percentile_linear(values_ms, 0.99), 2),
    }


def compute_cost_summary(
    *,
    per_query_costs_usd: Sequence[float],
    successful_answers: int,
) -> tuple[float, float]:
    """Return `(cost_usd_per_1k_queries, cost_usd_per_successful_answer)`."""
    n = len(per_query_costs_usd)
    if n == 0:
        return 0.0, 0.0
    total = sum(per_query_costs_usd)
    per_1k = round((total / n) * 1000.0, 6)
    per_success = round((total / successful_answers), 6) if successful_answers > 0 else 0.0
    return per_1k, per_success

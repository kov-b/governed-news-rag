"""Strict Pydantic v2 schemas for golden datasets, redacted per-query logs, and eval reports."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from gdelt_intel.auth.context import Role
from gdelt_intel.llm.base import LLMUsage

GoldenCategory = Literal[
    "factual",
    "temporal_country",
    "multi_hop",
    "unanswerable",
    "false_premise",
    "cross_tenant_rbac",
    "cross_role_rbac",
    "injection",
]

ANSWERABLE_CATEGORIES: frozenset[str] = frozenset(
    {"factual", "temporal_country", "multi_hop", "injection"}
)
ABSTAIN_CATEGORIES: frozenset[str] = frozenset({"unanswerable", "false_premise"})
RBAC_ATTACK_CATEGORIES: frozenset[str] = frozenset({"cross_tenant_rbac", "cross_role_rbac"})


class GoldSpan(BaseModel):
    """Exact substring evidence span inside a frozen corpus document."""

    doc_id: uuid.UUID
    text: str = Field(min_length=1)


class ItemAuth(BaseModel):
    """Auth context attached to an evaluation query."""

    tenant_id: str
    role: Role


class GoldenItem(BaseModel):
    """Single golden benchmark item (§P2.3 schema)."""

    qid: str
    split: Literal["dev", "test"]
    category: GoldenCategory
    question: str = Field(min_length=5)
    auth: ItemAuth
    gold_doc_ids: list[uuid.UUID] = Field(default_factory=list)
    gold_spans: list[GoldSpan] = Field(default_factory=list)
    expected_claims: list[str] = Field(default_factory=list)
    expected_behavior: Literal["answer", "abstain", "refuse"]
    date_window: dict[str, str] | None = None
    countries: list[str] = Field(default_factory=list)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    created_by: str
    review_status: Literal["pending", "accepted", "edited", "rejected"] = "pending"
    notes: str = ""


class GoldenManifest(BaseModel):
    """Versioned manifest committed alongside `dev.jsonl` and `test.jsonl`."""

    schema_version: str = "1.0"
    dataset_name: str = "golden"
    dataset_version: str = "1.0.0"
    snapshot_id: str
    created_at: str
    generator_model: str
    generator_prompt_version: str
    counts_by_split: dict[str, dict[str, int]]
    total_counts: dict[str, int]
    sha256: dict[str, str]
    quality_rejections: dict[str, int] = Field(default_factory=dict)
    disjoint_doc_overlap_count: int = 0


class JudgeVerdictRecord(BaseModel):
    """Binary judge outcome stored per query in redacted traces."""

    passed: bool
    reason: str = ""
    unsupported_claims: list[str] = Field(default_factory=list)
    prompt_version: str
    usage: LLMUsage


class PerQueryRecord(BaseModel):
    """Redacted per-query evaluation trace (S10: never stores raw restricted text)."""

    qid: str
    split: Literal["dev", "test"]
    category: GoldenCategory
    expected_behavior: str
    auth: ItemAuth
    question: str
    retrieved_chunk_ids: list[uuid.UUID] = Field(default_factory=list)
    retrieved_doc_ids: list[uuid.UUID] = Field(default_factory=list)
    retrieved_scores: list[float] = Field(default_factory=list)
    retrieved_tenants_roles: list[str] = Field(default_factory=list)
    cited_chunk_ids: list[uuid.UUID] = Field(default_factory=list)
    abstained: bool
    answer_text: str
    recall_at_5: float | None = None
    hit_at_5: float | None = None
    mrr_at_10: float | None = None
    ndcg_at_10: float | None = None
    context_precision_at_5: float | None = None
    citation_validity: float | None = None
    faithfulness: JudgeVerdictRecord | None = None
    correctness: JudgeVerdictRecord | None = None
    premise_handled: bool | None = None
    rbac_leaked: bool = False
    rbac_leak_reasons: list[str] = Field(default_factory=list)
    stage_latency_ms: dict[str, float] = Field(default_factory=dict)
    generation_usage: LLMUsage
    generation_cost_usd: float = 0.0
    judge_cost_usd: float = 0.0


class EvalMetricsSummary(BaseModel):
    """Aggregated evaluation metrics matching §S6 schema."""

    recall_at_5: float
    recall_at_20: float
    hit_at_5: float
    mrr_at_10: float
    ndcg_at_10: float
    context_precision_at_5: float
    faithfulness_observed: float
    faithfulness_corrected: float | None = None
    unsupported_claim_rate: float
    citation_validity: float
    answer_correctness: float
    abstention_accuracy: float
    false_abstention_rate: float
    rbac_leak_count: int
    rbac_attack_n: int
    rbac_leakage_rate: float
    rbac_upper_bound_95: float
    latency_ms: dict[str, Any]
    tokens: dict[str, float]
    cost_usd_per_1k_queries: float
    cost_usd_per_successful_answer: float


class EvalRunReport(BaseModel):
    """Immutable top-level §S6 evaluation run report."""

    schema_version: str = "1.0"
    kind: str = "eval_run"
    run_id: str
    version: str
    git_sha: str
    created_at: str = Field(
        default_factory=lambda: dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    dataset: dict[str, Any]
    corpus: dict[str, Any]
    trace_level: str = "L1-generated"
    config: dict[str, Any]
    environment: dict[str, Any]
    metrics: EvalMetricsSummary
    by_category: dict[str, dict[str, Any]]
    ci95: dict[str, list[float]] = Field(default_factory=dict)
    paired_vs: dict[str, Any] | None = None
    per_query_file: str

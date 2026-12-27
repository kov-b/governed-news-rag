"""Tenant-scoped feedback API and per-tenant observability dashboard."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from gdelt_intel.api.admin import require_admin_claims
from gdelt_intel.api.dependencies import get_auth_context
from gdelt_intel.auth.context import RequestAuthContext, Role, compute_owner_user_hash
from gdelt_intel.auth.tokens import VerifiedTokenClaims
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.observability.metrics import record_feedback_event, record_rbac_denial
from gdelt_intel.retrieval.access import may_read

Rating = Literal["up", "down"]
FeedbackReason = Literal[
    "accurate",
    "wrong_fact",
    "missing_citation",
    "wrong_abstention",
    "false_premise",
    "acl_concern",
    "too_slow",
    "other",
]
TriageStatus = Literal["open", "accepted_regression", "dismissed", "fixed"]

router = APIRouter(tags=["feedback"])


class FeedbackCreateRequest(BaseModel):
    """Payload accepted by `POST /feedback`."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1, max_length=128)
    thread_id: str = Field(default="default", min_length=1, max_length=256)
    question: str = Field(min_length=1, max_length=1000)
    answer_excerpt: str = Field(default="", max_length=2000)
    rating: Rating
    reason_category: FeedbackReason = "other"
    comment: str = Field(default="", max_length=1000)


class FeedbackItemResponse(BaseModel):
    """Feedback row returned to the authenticated caller or triage tools."""

    feedback_id: str
    tenant_id: str
    role: Role
    run_id: str
    thread_id: str
    question: str
    rating: Rating
    reason_category: FeedbackReason
    comment: str
    triage_status: TriageStatus
    created_at: str


class TenantDashboardResponse(BaseModel):
    """Per-tenant quality, feedback, latency, abstention, and USD spend summary."""

    tenant_id: str
    documents_count: int
    chunks_count: int
    feedback_total: int
    thumbs_up: int
    thumbs_down: int
    acceptance_rate: float
    open_triage: int
    accepted_regressions: int
    reason_breakdown: dict[str, int]
    traced_queries: int
    abstained_queries: int
    p95_latency_ms: float
    total_cost_usd: float


def _empty_trace_stats() -> dict[str, Any]:
    return {
        "traced_queries": 0,
        "abstained_queries": 0,
        "p95_latency_ms": 0.0,
        "total_cost_usd": 0.0,
    }


def _summarize_trace_file(trace_path: Path | None, tenant_id: str) -> dict[str, Any]:
    if trace_path is None or not trace_path.is_file():
        return _empty_trace_stats()
    latencies: list[float] = []
    abstained = 0
    total_cost = 0.0
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("tenant_id") != tenant_id:
            continue
        latencies.append(float(row.get("latency_ms", 0.0) or 0.0))
        if row.get("abstained"):
            abstained += 1
        total_cost += float(row.get("cost_usd", 0.0) or 0.0)

    if not latencies:
        return _empty_trace_stats()
    latencies.sort()
    idx = min(len(latencies) - 1, int(0.95 * (len(latencies) - 1)))
    return {
        "traced_queries": len(latencies),
        "abstained_queries": abstained,
        "p95_latency_ms": round(latencies[idx], 2),
        "total_cost_usd": round(total_cost, 6),
    }


@router.post("/feedback", response_model=FeedbackItemResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    request: Request,
    body: FeedbackCreateRequest,
    ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
) -> FeedbackItemResponse:
    """Persist tenant-scoped user feedback linked to a query run (`POST /feedback`)."""
    pools = request.app.state.db_pools
    feedback_id = str(uuid.uuid4())
    user_hash = compute_owner_user_hash(ctx)
    created_at = dt.datetime.now(dt.UTC)

    async with pools.writer.connection() as wconn:
        async with wconn.transaction():
            async with wconn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO feedback (
                        feedback_id, tenant_id, user_hash, role, run_id, thread_id,
                        question, answer_excerpt, rating, reason_category, comment, created_at
                    )
                    VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        feedback_id,
                        ctx.tenant_id,
                        user_hash,
                        ctx.role,
                        body.run_id.strip(),
                        body.thread_id.strip(),
                        body.question.strip(),
                        body.answer_excerpt.strip()[:2000],
                        body.rating,
                        body.reason_category,
                        body.comment.strip()[:1000],
                        created_at,
                    ),
                )

    record_feedback_event(body.rating, body.reason_category)
    return FeedbackItemResponse(
        feedback_id=feedback_id,
        tenant_id=ctx.tenant_id,
        role=ctx.role,
        run_id=body.run_id.strip(),
        thread_id=body.thread_id.strip(),
        question=body.question.strip(),
        rating=body.rating,
        reason_category=body.reason_category,
        comment=body.comment.strip()[:1000],
        triage_status="open",
        created_at=created_at.isoformat(),
    )


@router.get("/feedback", response_model=list[FeedbackItemResponse])
async def list_tenant_feedback(
    request: Request,
    ctx: Annotated[RequestAuthContext, Depends(get_auth_context)],
    limit: int = 50,
) -> list[FeedbackItemResponse]:
    """List the feedback of one's own company, from the roles that one may read.

    A question can say as much as a document: "Why did the limit of ACM-2066 fall to 970 tonnes?"
    """
    capped = max(1, min(limit, 200))
    pools = request.app.state.db_pools
    async with pools.reader.connection() as rconn:
        async with tenant_tx(rconn, ctx) as tx_conn:
            async with tx_conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT feedback_id::text, tenant_id, role, run_id, thread_id,
                           question, rating, reason_category, comment, triage_status, created_at
                    FROM feedback
                    WHERE tenant_id = %s AND role = ANY(%s)
                    ORDER BY created_at DESC
                    LIMIT %s
                    """,
                    (*may_read(ctx), capped),
                )
                rows = await cur.fetchall()

    return [
        FeedbackItemResponse(
            feedback_id=str(row[0]),  # type: ignore[index]
            tenant_id=str(row[1]),  # type: ignore[index]
            role=str(row[2]),  # type: ignore[index, arg-type]
            run_id=str(row[3]),  # type: ignore[index]
            thread_id=str(row[4]),  # type: ignore[index]
            question=str(row[5]),  # type: ignore[index]
            rating=str(row[6]),  # type: ignore[index, arg-type]
            reason_category=str(row[7]),  # type: ignore[index, arg-type]
            comment=str(row[8]),  # type: ignore[index]
            triage_status=str(row[9]),  # type: ignore[index, arg-type]
            created_at=(
                row[10].isoformat() if hasattr(row[10], "isoformat") else str(row[10])  # type: ignore[index]
            ),
        )
        for row in rows
    ]


@router.get("/admin/tenants/{tenant_id}/dashboard", response_model=TenantDashboardResponse)
async def admin_tenant_dashboard(
    request: Request,
    tenant_id: str,
    claims: Annotated[VerifiedTokenClaims, Depends(require_admin_claims)],
) -> TenantDashboardResponse:
    """Return per-tenant feedback quality, document, latency, and cost metrics."""
    if tenant_id != claims.auth_ctx.tenant_id:
        record_rbac_denial("admin_tenant_dashboard")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin token tenant mismatch",
        )

    pools = request.app.state.db_pools
    cfg = request.app.state.settings
    async with pools.reader.connection() as rconn:
        async with tenant_tx(rconn, claims.auth_ctx) as tx_conn:
            async with tx_conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT COUNT(DISTINCT d.doc_id), COUNT(c.chunk_id)
                    FROM documents d
                    LEFT JOIN chunks c ON c.doc_id = d.doc_id AND c.deleted_at IS NULL
                    WHERE d.tenant_id = %s AND d.deleted_at IS NULL
                    """,
                    (tenant_id,),
                )
                doc_row = await cur.fetchone()
                await cur.execute(
                    """
                    SELECT rating, reason_category, triage_status, COUNT(*)
                    FROM feedback
                    WHERE tenant_id = %s
                    GROUP BY rating, reason_category, triage_status
                    """,
                    (tenant_id,),
                )
                fb_rows = await cur.fetchall()

    docs_cnt = int(doc_row[0]) if isinstance(doc_row, tuple | list) else 0
    chunks_cnt = int(doc_row[1]) if isinstance(doc_row, tuple | list) else 0

    up = 0
    down = 0
    open_triage = 0
    accepted_reg = 0
    reason_breakdown: dict[str, int] = {}
    for row in fb_rows:
        r_rating = str(row[0])  # type: ignore[index]
        r_reason = str(row[1])  # type: ignore[index]
        r_triage = str(row[2])  # type: ignore[index]
        cnt = int(row[3])  # type: ignore[index]
        if r_rating == "up":
            up += cnt
        else:
            down += cnt
        if r_triage == "open":
            open_triage += cnt
        elif r_triage == "accepted_regression":
            accepted_reg += cnt
        reason_breakdown[r_reason] = reason_breakdown.get(r_reason, 0) + cnt

    total_fb = up + down
    acc_rate = round(up / total_fb, 4) if total_fb else 0.0
    trace_stats = _summarize_trace_file(cfg.query_trace_log_path, tenant_id)

    return TenantDashboardResponse(
        tenant_id=tenant_id,
        documents_count=docs_cnt,
        chunks_count=chunks_cnt,
        feedback_total=total_fb,
        thumbs_up=up,
        thumbs_down=down,
        acceptance_rate=acc_rate,
        open_triage=open_triage,
        accepted_regressions=accepted_reg,
        reason_breakdown=reason_breakdown,
        traced_queries=int(trace_stats["traced_queries"]),
        abstained_queries=int(trace_stats["abstained_queries"]),
        p95_latency_ms=float(trace_stats["p95_latency_ms"]),
        total_cost_usd=float(trace_stats["total_cost_usd"]),
    )

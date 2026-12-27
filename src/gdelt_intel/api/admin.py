"""Restricted admin document upload and delete router (`role="restricted"` & `admin=true`)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from gdelt_intel.auth.context import Role
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, VerifiedTokenClaims
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.governance.lifecycle import (
    DocumentValidationError,
    soft_delete_document,
    upload_tenant_document,
)
from gdelt_intel.governance.pii import PiiPolicy
from gdelt_intel.ingestion.embedder import EmbedderProtocol, FastEmbedder
from gdelt_intel.observability.metrics import record_rbac_denial

router = APIRouter(prefix="/admin", tags=["admin"])


class AdminUploadDocumentRequest(BaseModel):
    """Payload accepted by `POST /admin/documents`."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=65_536)
    access_role: Role = "analyst"
    country_iso2: str | None = Field(default=None, min_length=2, max_length=2)
    event_date: dt.date | None = None
    source_uri: str = Field(default="", max_length=512)
    pii_policy: PiiPolicy = "flag"


class AdminUploadDocumentResponse(BaseModel):
    """Response emitted by `POST /admin/documents`."""

    doc_id: str
    chunk_ids: list[str]
    tenant_id: str
    access_role: Role
    docs_inserted: int
    chunks_inserted: int
    pii_findings: list[dict[str, str]]
    pii_policy: Literal["flag", "redact", "reject"]
    dual_written_v2: bool
    cache_epoch: int
    elapsed_ms: float


class AdminDeleteDocumentResponse(BaseModel):
    """Response emitted by `DELETE /admin/documents/{doc_id}`."""

    doc_id: str
    tenant_id: str
    soft_deleted: bool
    cache_epoch: int
    artifacts_purged: int
    redis_keys_deleted: int
    checkpoint_turns_purged: int = 0
    delete_to_invisible_ms: float


def _default_role_map() -> dict[str, Role]:
    return {"public": "public", "analyst": "analyst", "restricted": "restricted"}


class AdminTenantUpsertRequest(BaseModel):
    """Payload accepted by `POST /admin/tenants`."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_]+$")
    display_name: str = Field(min_length=1, max_length=160)
    role_map: dict[str, Role] = Field(default_factory=_default_role_map)


class AdminTenantResponse(BaseModel):
    """Tenant configuration and onboarding summary returned by admin tenant routes."""

    tenant_id: str
    display_name: str
    role_map: dict[str, str]
    documents_by_role: dict[str, int] = Field(default_factory=dict)
    total_chunks: int = 0


def require_admin_claims(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> VerifiedTokenClaims:
    """Require valid Bearer JWT with `role == "restricted"` AND `admin == true`."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    raw = authorization.removeprefix("Bearer ").strip()
    verifier: TokenVerifier = request.app.state.token_verifier
    try:
        claims = verifier.verify_with_claims(raw)
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if claims.auth_ctx.role != "restricted" or not claims.is_admin:
        record_rbac_denial("admin_api")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin restricted role required",
        )
    return claims


def _resolve_dual_embedder(request: Request) -> EmbedderProtocol | None:
    dual: EmbedderProtocol | None = getattr(request.app.state, "embedder_v2", None)
    if dual is not None:
        return dual
    cfg = request.app.state.settings
    if cfg.embedding_dual_write:
        dual = FastEmbedder(
            model_name=cfg.embedding_model_v2,
            cache_dir=cfg.fastembed_cache_dir,
            dim=cfg.embedding_dim_v2,
        )
        request.app.state.embedder_v2 = dual
    return dual


@router.post("/documents", response_model=AdminUploadDocumentResponse)
async def admin_upload_document(
    request: Request,
    body: AdminUploadDocumentRequest,
    claims: Annotated[VerifiedTokenClaims, Depends(require_admin_claims)],
) -> AdminUploadDocumentResponse:
    """Upload a tenant doc through PII scan, chunk/embed, cache invalidation, and audit."""
    pools = request.app.state.db_pools
    embedder: EmbedderProtocol = request.app.state.embedder
    cfg = request.app.state.settings
    dual_embedder = _resolve_dual_embedder(request)
    user_hash = hashlib.sha256(
        f"{claims.auth_ctx.tenant_id}:{claims.auth_ctx.user_id}".encode()
    ).hexdigest()

    try:
        async with pools.writer.connection() as wconn:
            res: dict[str, Any] = await upload_tenant_document(
                wconn,
                auth_ctx=claims.auth_ctx,
                user_hash=user_hash,
                title=body.title,
                content=body.content,
                access_role=body.access_role,
                country_iso2=body.country_iso2,
                event_date=body.event_date,
                source_uri=body.source_uri,
                embedder=embedder,
                dual_write_embedder=dual_embedder,
                embed_version=cfg.embedding_index_version,
                pii_policy=body.pii_policy,
            )
    except DocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    return AdminUploadDocumentResponse(**res)


@router.delete("/documents/{doc_id}", response_model=AdminDeleteDocumentResponse)
async def admin_delete_document(
    request: Request,
    doc_id: uuid.UUID,
    claims: Annotated[VerifiedTokenClaims, Depends(require_admin_claims)],
) -> AdminDeleteDocumentResponse:
    """Soft-delete a tenant document and propagate eviction to cache and derived artifacts."""
    pools = request.app.state.db_pools
    redis_client = request.app.state.redis
    user_hash = hashlib.sha256(
        f"{claims.auth_ctx.tenant_id}:{claims.auth_ctx.user_id}".encode()
    ).hexdigest()

    async with pools.writer.connection() as wconn:
        res = await soft_delete_document(
            wconn,
            doc_id=doc_id,
            auth_ctx=claims.auth_ctx,
            user_hash=user_hash,
            redis_client=redis_client,
            checkpoint_settings=request.app.state.settings,
            checkpointer=getattr(request.app.state, "checkpointer", None),
        )

    if not res["found"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found or unauthorized",
        )
    return AdminDeleteDocumentResponse(
        doc_id=str(res["doc_id"]),
        tenant_id=str(res["tenant_id"]),
        soft_deleted=bool(res["soft_deleted"]),
        cache_epoch=int(res["cache_epoch"]),
        artifacts_purged=int(res["artifacts_purged"]),
        redis_keys_deleted=int(res["redis_keys_deleted"]),
        checkpoint_turns_purged=int(res.get("checkpoint_turns_purged", 0)),
        delete_to_invisible_ms=float(res["delete_to_invisible_ms"]),
    )


@router.post("/tenants", response_model=AdminTenantResponse)
async def admin_upsert_tenant(
    request: Request,
    body: AdminTenantUpsertRequest,
    claims: Annotated[VerifiedTokenClaims, Depends(require_admin_claims)],
) -> AdminTenantResponse:
    """Create or update onboarding metadata and role map for the caller's tenant."""
    if body.tenant_id != claims.auth_ctx.tenant_id:
        record_rbac_denial("admin_tenant_scope")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin token tenant mismatch",
        )
    pools = request.app.state.db_pools
    role_map_json = json.dumps(body.role_map)
    async with pools.writer.connection() as wconn:
        async with wconn.transaction():
            async with wconn.cursor() as cur:
                await cur.execute(
                    """
                    INSERT INTO tenants (tenant_id, display_name, cache_epoch, role_map)
                    VALUES (%s, %s, 1, %s::jsonb)
                    ON CONFLICT (tenant_id) DO UPDATE
                    SET display_name = EXCLUDED.display_name,
                        role_map = EXCLUDED.role_map
                    """,
                    (body.tenant_id, body.display_name.strip(), role_map_json),
                )
    return AdminTenantResponse(
        tenant_id=body.tenant_id,
        display_name=body.display_name.strip(),
        role_map=dict(body.role_map),
    )


@router.get("/tenants/{tenant_id}/onboarding-summary", response_model=AdminTenantResponse)
async def admin_tenant_onboarding_summary(
    request: Request,
    tenant_id: str,
    claims: Annotated[VerifiedTokenClaims, Depends(require_admin_claims)],
) -> AdminTenantResponse:
    """Return active document and chunk counts grouped by access role for `tenant_id`."""
    if tenant_id != claims.auth_ctx.tenant_id:
        record_rbac_denial("admin_tenant_scope")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin token tenant mismatch",
        )
    pools = request.app.state.db_pools
    # Row security shows nothing to a connection that doesn't say who is asking. Without this the
    # summary said 0 documents for every company.
    async with pools.reader.connection() as rconn, tenant_tx(rconn, claims.auth_ctx) as tx:
        async with tx.cursor() as cur:
            await cur.execute(
                "SELECT display_name, role_map FROM tenants WHERE tenant_id = %s",
                (tenant_id,),
            )
            t_row: Any = await cur.fetchone()
            if not t_row:
                raise HTTPException(status_code=404, detail="Tenant not found")
            await cur.execute(
                """
                SELECT d.access_role, COUNT(DISTINCT d.doc_id), COUNT(c.chunk_id)
                FROM documents d
                LEFT JOIN chunks c ON c.doc_id = d.doc_id AND c.deleted_at IS NULL
                WHERE d.tenant_id = %s AND d.deleted_at IS NULL
                GROUP BY d.access_role
                """,
                (tenant_id,),
            )
            role_rows: list[Any] = await cur.fetchall()

    docs_by_role: dict[str, int] = {}
    total_chunks = 0
    for r_name, d_cnt, c_cnt in role_rows:
        docs_by_role[str(r_name)] = int(d_cnt)
        total_chunks += int(c_cnt)
    return AdminTenantResponse(
        tenant_id=tenant_id,
        display_name=str(t_row[0]),
        role_map=dict(t_row[1] or {}),
        documents_by_role=docs_by_role,
        total_chunks=total_chunks,
    )

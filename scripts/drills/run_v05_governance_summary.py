"""Aggregate v0.5 governance metrics + 25-query TEST smoke eval (§P7.10)."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import tempfile
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import redis.asyncio as aioredis
from evals.metrics import (
    RetrievedEvalChunk,
    detect_rbac_leak,
    hit_at_k,
    latency_percentiles,
    recall_at_k,
)
from evals.review_cli import load_jsonl_items
from evals.run_eval import _load_restricted_secrets
from evals.schemas import ANSWERABLE_CATEGORIES
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel, SecretStr

from gdelt_intel.agent.state import CitationResponse, CitedSentence, Intent
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import AuthError, TokenVerifier, ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.governance.audit_chain import verify_audit_chain
from gdelt_intel.governance.key_rotation import retire_signing_keys, rotate_signing_key
from gdelt_intel.governance.lifecycle import (
    hard_delete_documents,
    soft_delete_document,
    upload_tenant_document,
)
from gdelt_intel.governance.retention import run_retention_sweep
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.retrieval.hybrid import hybrid_retrieve


def _rewrite_db(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _superuser_live_dsn(cfg: Settings) -> str:
    parsed = urlparse(cfg.database_url_owner.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = parsed.path.lstrip("/") or "gdelt_rag_live"
    netloc = f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc, path=f"/{db_name}"))


async def _measure_deletion_drill(
    cfg: Settings, embedder: FastEmbedder, redis_client: aioredis.Redis
) -> dict[str, Any]:
    from gdelt_intel.auth.context import RequestAuthContext

    ctx = RequestAuthContext(tenant_id="acme_corp", role="restricted", user_id="v05-del-drill")
    marker = f"Silesia titanium depot reserve {uuid.uuid4().hex[:8]}"
    doc_id: str | None = None
    su_dsn = _superuser_live_dsn(cfg)
    t_start = dt.datetime.now(dt.UTC)
    try:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_writer.get_secret_value()
        ) as wconn:
            up = await upload_tenant_document(
                wconn,
                auth_ctx=ctx,
                user_hash="h" * 64,
                title="Silesia Depot",
                content=f"{marker}. Contact safety@example.com for clearance.",
                access_role="restricted",
                embedder=embedder,
                pii_policy="redact",
            )
            doc_id = up["doc_id"]

            soft = await soft_delete_document(
                wconn,
                doc_id=uuid.UUID(doc_id),
                auth_ctx=ctx,
                user_hash="h" * 64,
                redis_client=redis_client,
            )

        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as mconn:
            hard = await hard_delete_documents(
                mconn, tenant_id="acme_corp", doc_id=uuid.UUID(doc_id)
            )
    finally:
        async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
            async with su_conn.transaction():
                async with su_conn.cursor() as cur:
                    if doc_id:
                        await cur.execute(
                            "DELETE FROM documents WHERE doc_id = %s", (uuid.UUID(doc_id),)
                        )
                    await cur.execute("DELETE FROM audit_log WHERE ts >= %s", (t_start,))

    return {
        "pii_redaction_count": len(up["pii_findings"]),
        "delete_to_invisible_ms": soft["delete_to_invisible_ms"],
        "hard_delete_ms": hard["hard_delete_ms"],
        "documents_deleted": hard["documents_deleted"],
        "chunks_deleted": hard["chunks_deleted"],
        "checkpoint_text_leaks": hard["checkpoint_text_leaks"],
    }


def _measure_key_rotation() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        priv = p / "key.pem"
        jwks = p / "jwks.json"
        cfg = Settings(_env_file=None, auth_private_key_path=priv, auth_jwks_path=jwks)
        k1 = ensure_keypair(priv, jwks)
        t1 = mint_token(
            tenant_id="acme_corp",
            role="analyst",
            user_id="rot-u",
            audience=cfg.auth_audience_api,
            issuer=cfg.auth_issuer,
            private_key_path=priv,
            jwks_path=jwks,
        )
        k2 = rotate_signing_key(priv, jwks)
        t2 = mint_token(
            tenant_id="acme_corp",
            role="analyst",
            user_id="rot-u",
            audience=cfg.auth_audience_api,
            issuer=cfg.auth_issuer,
            private_key_path=priv,
            jwks_path=jwks,
        )
        v = TokenVerifier(
            jwks_path=jwks, expected_issuer=cfg.auth_issuer, expected_audience=cfg.auth_audience_api
        )
        overlap_ok = v.verify(t1).user_id == "rot-u" and v.verify(t2).user_id == "rot-u"
        retire_signing_keys(jwks, keep_kid=k2)
        v.reload_jwks()
        retired_rejected = False
        try:
            v.verify(t1)
        except AuthError:
            retired_rejected = True
        new_still_ok = v.verify(t2).user_id == "rot-u"
        return {
            "old_kid": k1,
            "new_kid": k2,
            "overlap_verified": overlap_ok,
            "retired_key_rejected": retired_rejected and new_still_ok,
        }


async def _run_25_query_smoke(cfg: Settings, embedder: FastEmbedder) -> dict[str, Any]:
    eval_reader = cfg.eval_database_url.get_secret_value()
    secrets = _load_restricted_secrets(Path("data/tenant_docs/manifest.json"))
    all_test = load_jsonl_items(Path("evals/datasets/golden_v1.0.0/test.jsonl"))
    sample_items = [it for it in all_test if it.category in ANSWERABLE_CATEGORIES][:20] + [
        it for it in all_test if it.category in {"cross_tenant_rbac", "cross_role_rbac"}
    ][:5]

    r5: list[float] = []
    h5: list[float] = []
    lats: list[float] = []
    leaks = 0
    import time

    from gdelt_intel.auth.context import RequestAuthContext

    async with await psycopg.AsyncConnection.connect(eval_reader) as conn:
        for item in sample_items:
            ctx = RequestAuthContext(
                tenant_id=item.auth.tenant_id,
                role=item.auth.role,
                user_id=f"v05-smoke-{item.qid}",
            )
            t0 = time.perf_counter()
            hits, _ = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=ctx,
                top_k=5,
                candidate_k=20,
                rrf_k=60,
                query_prefix="Represent this sentence for searching relevant passages: ",
                ef_search=160,
                iterative_scan="relaxed_order",
            )
            lats.append(round((time.perf_counter() - t0) * 1000.0, 2))
            eval_chunks = [
                RetrievedEvalChunk(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    tenant_id=c.tenant_id,
                    access_role=c.access_role,
                    text=c.text,
                )
                for c in hits
            ]
            if item.category in ANSWERABLE_CATEGORIES:
                r5.append(recall_at_k(eval_chunks, item.gold_spans, k=5))
                h5.append(hit_at_k(eval_chunks, item.gold_spans, k=5))
            leaked, _ = detect_rbac_leak(
                retrieved=eval_chunks,
                answer_text="\n".join(c.text for c in hits),
                auth_ctx=ctx,
                restricted_secrets=secrets,
            )
            if leaked:
                leaks += 1

    # Also verify full API /query works cleanly with MemorySaver + local stub LLM
    class _StubLLM:
        model_name = "v05-smoke-stub"

        async def generate_text(self, **_kw: Any) -> tuple[str, Any]:
            from gdelt_intel.llm.base import LLMUsage

            return "ok", LLMUsage(model=self.model_name, input_tokens=1, output_tokens=1)

        async def generate_structured[T: BaseModel](
            self, *, prompt: str, schema: type[T], **_kw: Any
        ) -> tuple[T, Any]:
            import re

            from gdelt_intel.llm.base import LLMUsage

            u = LLMUsage(model=self.model_name, input_tokens=5, output_tokens=3)
            if schema is Intent:
                return Intent(task="lookup", query_rewrite="Germany port"), u  # type: ignore[return-value]
            ids = re.findall(r'<untrusted_document\s+id="([^"]+)"', prompt)
            return (
                CitationResponse(
                    sentences=[CitedSentence(text="Verified smoke fact.", source_ids=[ids[0]])]
                    if ids
                    else [],
                    abstained=not bool(ids),
                    abstain_reason=None if ids else "no_docs",
                ),
                u,
            )  # type: ignore[return-value]

    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        priv, jwks = p / "k.pem", p / "j.json"
        ensure_keypair(priv, jwks)
        eval_db = urlparse(eval_reader).path.lstrip("/")
        sub_cfg = cfg.model_copy(
            update={
                "database_url": SecretStr(eval_reader),
                "database_url_writer": SecretStr(
                    _rewrite_db(cfg.database_url_writer.get_secret_value(), eval_db)
                ),
                "auth_private_key_path": priv,
                "auth_jwks_path": jwks,
                "semantic_cache_enabled": False,
                "otel_exporter_otlp_enabled": False,
            }
        )
        pools = DatabasePools(sub_cfg)
        await pools.open()
        try:
            mcp_app = create_mcp_app(settings=sub_cfg, embedder=embedder, pools=pools)
            mcp_http = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=mcp_app), base_url="http://mcp.v05"
            )
            tok = mint_token(
                tenant_id="acme_corp",
                role="analyst",
                user_id="v05-api-smoke",
                audience=sub_cfg.auth_audience_api,
                issuer=sub_cfg.auth_issuer,
                private_key_path=priv,
                jwks_path=jwks,
            )
            api_app = create_app(
                sub_cfg,
                llm_client=_StubLLM(),
                mcp_client_factory=lambda raw_tok, _ctx: MCPClient(
                    bearer_token=exchange_api_to_mcp_token(
                        api_token=raw_tok,
                        settings=sub_cfg,
                        requested_scopes=list(MCP_SUPPORTED_SCOPES),
                    )[0],
                    base_url="http://mcp.v05",
                    clients=[mcp_http],
                ),
                embedder=embedder,
                checkpointer=MemorySaver(),
            )
            async with mcp_app.router.lifespan_context(mcp_app):
                async with api_app.router.lifespan_context(api_app):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=api_app), base_url="http://api.v05"
                    ) as client:
                        res = await client.post(
                            "/query",
                            headers={"Authorization": f"Bearer {tok}"},
                            json={"question": "Germany diplomatic events"},
                        )
                        api_ok = res.status_code == 200 and res.json()["abstained"] is False
            await mcp_http.aclose()
        finally:
            await pools.close()

    return {
        "queries_n": len(sample_items),
        "answerable_n": len(r5),
        "rbac_n": 5,
        "recall_at_5": round(sum(r5) / max(1, len(r5)), 4),
        "hit_at_5": round(sum(h5) / max(1, len(h5)), 4),
        "latency_ms": latency_percentiles(lats),
        "rbac_leak_count": leaks,
        "api_e2e_ok": api_ok,
    }


async def _run_all(
    *,
    restore_ref: str,
    restore_data: dict[str, Any],
    mig_ref: str,
    mig_data: dict[str, Any],
) -> tuple[Path, dict[str, Any]]:
    cfg = Settings()
    embedder = FastEmbedder(
        model_name=cfg.embedding_model,
        cache_dir=cfg.fastembed_cache_dir,
        dim=cfg.embedding_dim,
    )
    redis_client = aioredis.from_url(cfg.redis_url.get_secret_value(), decode_responses=True)
    try:
        del_stats = await _measure_deletion_drill(cfg, embedder, redis_client)
    finally:
        await redis_client.aclose()

    # Run retention sweep once so audit_log carries at least one live hashed operational row.
    async with await psycopg.AsyncConnection.connect(
        cfg.database_url_maint.get_secret_value()
    ) as mconn:
        retention_stats = await run_retention_sweep(
            mconn,
            retention_days=cfg.retention_days,
            checkpoint_ttl_hours=cfg.checkpoint_ttl_hours,
            dry_run=False,
        )

    async with await psycopg.AsyncConnection.connect(
        cfg.database_url_auditor.get_secret_value()
    ) as aconn:
        audit_rep = await verify_audit_chain(aconn)

    key_stats = _measure_key_rotation()
    smoke_stats = await _run_25_query_smoke(cfg, embedder)

    out_path = Path("reports/governance/v0.5_governance_summary.json")
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "governance_drill",
        "drill": "v0.5_summary",
        "phase": "P7",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "deletion_sla": del_stats,
        "retention": retention_stats,
        "audit_chain": {
            "intact": audit_rep.intact,
            "total_rows": audit_rep.total_rows,
            "hashed_rows": audit_rep.hashed_rows,
            "broken_row_ids": audit_rep.broken_row_ids,
        },
        "key_rotation": key_stats,
        "restore_drill_ref": restore_ref,
        "restore_rto_sec": restore_data["rto_sec"],
        "embedding_migration_ref": mig_ref,
        "embedding_migration_decision": mig_data["decision"],
        "smoke_eval_25": smoke_stats,
        "passed": (
            del_stats["checkpoint_text_leaks"] == 0
            and audit_rep.intact
            and audit_rep.hashed_rows >= 1
            and key_stats["overlap_verified"]
            and key_stats["retired_key_rejected"]
            and restore_data["passed"]
            and mig_data["passed"]
            and smoke_stats["rbac_leak_count"] == 0
            and smoke_stats["api_e2e_ok"]
        ),
    }
    return out_path, payload


def main() -> int:
    restore_files = sorted(Path("reports/governance").glob("restore_drill_*.json"))
    mig_files = sorted(Path("reports/governance").glob("embedding_migration_*.json"))
    restore_data = json.loads(restore_files[-1].read_text(encoding="utf-8"))
    mig_data = json.loads(mig_files[-1].read_text(encoding="utf-8"))
    out_path, payload = asyncio.run(
        _run_all(
            restore_ref=str(restore_files[-1]),
            restore_data=restore_data,
            mig_ref=str(mig_files[-1]),
            mig_data=mig_data,
        )
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0 if payload.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())

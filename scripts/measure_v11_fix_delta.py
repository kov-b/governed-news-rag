"""Measure exact before/after v1.1 fix delta on L3 truncated traces and timeline DEV split."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import runpy
from pathlib import Path
from typing import Any

import httpx
import redis.asyncio as aioredis

from gdelt_intel.agent.checkpoint import open_checkpointer
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import build_llm_client
from gdelt_intel.llm.resilience import ResilientLLMClient
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


async def rerun_truncated_subset(
    scenarios: list[dict[str, Any]],
    before_rows: list[dict[str, Any]],
    *,
    timeline_dev_before_path: Path,
    timeline_dev_after_path: Path,
    tl_before_metrics: dict[str, Any],
    tl_after_metrics: dict[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Re-run every trace that failed with `provider_unavailable` before the fix."""
    if len(before_rows) != len(scenarios):
        raise RuntimeError(f"Mismatch: {len(before_rows)} traces vs {len(scenarios)} scenarios")

    truncated_indices = [
        idx
        for idx, row in enumerate(before_rows)
        if row.get("abstain_reason") == "provider_unavailable"
    ]

    base_cfg = Settings()
    cfg = Settings(
        _env_file=None,
        app_env="ci",
        database_url=base_cfg.database_url,
        database_url_writer=base_cfg.database_url_writer,
        database_url_owner=base_cfg.database_url_owner,
        eval_database_url=base_cfg.eval_database_url,
        checkpoint_database_url=base_cfg.checkpoint_database_url,
        redis_url=base_cfg.redis_url,
        auth_issuer=base_cfg.auth_issuer,
        auth_audience_api=base_cfg.auth_audience_api,
        auth_audience_mcp=base_cfg.auth_audience_mcp,
        auth_private_key_path=Path(".secrets/v11_delta_key.pem"),
        auth_jwks_path=Path(".secrets/v11_delta_jwks.json"),
        gemini_api_key=base_cfg.gemini_api_key,
        anthropic_api_key=base_cfg.anthropic_api_key,
        llm_effort=base_cfg.llm_effort,
        llm_provider=base_cfg.llm_provider,
        llm_model=base_cfg.llm_model,
        judge_model=base_cfg.judge_model,
        llm_temperature=0.0,
        eval_llm_cache=False,
        fastembed_cache_dir=base_cfg.fastembed_cache_dir,
        abstain_rerank_threshold=base_cfg.abstain_rerank_threshold,
        freshness_slo_minutes=base_cfg.freshness_slo_minutes,
        timeline_date_lag_days=base_cfg.timeline_date_lag_days,
        api_tenant_rate_limit_per_min=500,
        mcp_rate_limit_per_min=500,
    )
    ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)

    embedder = FastEmbedder(
        model_name=cfg.embedding_model,
        cache_dir=cfg.fastembed_cache_dir,
        dim=cfg.embedding_dim,
    )
    reranker = CrossEncoderReranker(
        model_name=cfg.reranker_model,
        cache_dir=cfg.fastembed_cache_dir,
    )
    llm_client = ResilientLLMClient(build_llm_client(cfg), max_retries=min(2, cfg.llm_max_retries))
    pools = DatabasePools(cfg)
    await pools.open()
    redis_client = aioredis.from_url(
        cfg.redis_url.get_secret_value(),
        socket_connect_timeout=2.0,
        decode_responses=True,
    )
    mcp_app = create_mcp_app(
        settings=cfg,
        embedder=embedder,
        pools=pools,
        redis_client=redis_client,
    )

    def _mcp_factory(api_token: str, _ctx: RequestAuthContext) -> MCPClient:
        mcp_tok, _, _ = exchange_api_to_mcp_token(
            api_token=api_token,
            settings=cfg,
            requested_scopes=list(MCP_SUPPORTED_SCOPES),
        )
        return MCPClient(
            bearer_token=mcp_tok,
            clients=[
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=mcp_app),
                    base_url="http://mcp-delta.test",
                )
            ],
            timeout_sec=12.0,
        )

    after_records: list[dict[str, Any]] = []
    still_truncated = 0
    recovered_answered = 0
    recovered_abstained_cleanly = 0
    stray_tl_after = 0

    try:
        async with mcp_app.router.lifespan_context(mcp_app):
            async with open_checkpointer(cfg) as saver:
                api_app = create_app(
                    cfg,
                    llm_client=llm_client,
                    mcp_client_factory=_mcp_factory,
                    reranker=reranker,
                    checkpointer=saver,
                    embedder=embedder,
                    reference_date=dt.date(2026, 12, 9),
                    max_concurrent_runs=8,
                    tenant_rate_limit_per_min=500,
                )
                async with api_app.router.lifespan_context(api_app):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=api_app),
                        base_url="http://api-delta.test",
                        timeout=60.0,
                    ) as client:
                        for idx in truncated_indices:
                            sc = scenarios[idx]
                            tok = mint_token(
                                tenant_id=sc["tenant_id"],
                                role=sc["role"],
                                user_id="l3-delta-check",
                                audience=cfg.auth_audience_api,
                                issuer=cfg.auth_issuer,
                                private_key_path=cfg.auth_private_key_path,
                                jwks_path=cfg.auth_jwks_path,
                                ttl_sec=min(600, cfg.auth_token_ttl_sec),
                            )
                            resp = await client.post(
                                "/query",
                                json={
                                    "question": sc["question"],
                                    "conversation_id": f"delta_{sc['id']}",
                                    "session_tag": f"{sc['session_tag']}-after",
                                },
                                headers={"Authorization": f"Bearer {tok}"},
                            )
                            body = resp.json()
                            ans = dict(body.get("answer") or {})
                            abstained = bool(body.get("abstained", False))
                            reason = str(body.get("abstain_reason", ""))
                            if reason == "provider_unavailable":
                                still_truncated += 1
                            elif not abstained:
                                recovered_answered += 1
                            else:
                                recovered_abstained_cleanly += 1
                            if (
                                sc["session_tag"] != "daily-timeline"
                                and len(ans.get("timeline_entries") or []) > 0
                            ):
                                stray_tl_after += 1
                            after_records.append(
                                {
                                    "scenario_id": sc["id"],
                                    "session_tag": sc["session_tag"],
                                    "before_reason": before_rows[idx].get("abstain_reason"),
                                    "after_abstained": abstained,
                                    "after_reason": reason,
                                    "after_citations": len(ans.get("citations") or []),
                                    "after_timeline_entries": len(
                                        ans.get("timeline_entries") or []
                                    ),
                                }
                            )
    finally:
        await redis_client.aclose()
        await pools.close()

    ts = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = Path(f"evals/results/v1.1_fix_delta__{ts}.json")
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "error_analysis_delta",
        "version": "1.1.0",
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_failure_category": "llm_json_truncation",
        "l3_truncated_subset": {
            "n_retested": len(truncated_indices),
            "before_truncation_count": len(truncated_indices),
            "after_truncation_count": still_truncated,
            "after_recovered_answered": recovered_answered,
            "after_recovered_clean_abstention": recovered_abstained_cleanly,
            "truncation_reduction_pct": round(
                ((len(truncated_indices) - still_truncated) / max(1, len(truncated_indices)))
                * 100.0,
                2,
            ),
            "stray_timeline_entries_on_non_timeline": stray_tl_after,
            "full_105_truncation_rate_before": round(len(truncated_indices) / 105.0, 4),
            "full_105_truncation_rate_after_subset": round(still_truncated / 105.0, 4),
        },
        "timeline_dev_comparison": {
            "before_file": str(timeline_dev_before_path),
            "after_file": str(timeline_dev_after_path),
            "before": tl_before_metrics,
            "after": tl_after_metrics,
        },
        "items": after_records,
    }
    return out_path, payload


def main() -> None:
    results = sorted(Path("evals/results").glob("v1.1_timeline_dev__*.json"))
    if len(results) < 2:
        raise RuntimeError(
            "Expected at least 2 v1.1_timeline_dev__*.json files (before and after)."
        )
    before_jsonl = Path(".cache/v11_usage_traces.jsonl")
    before_rows = [
        json.loads(line)
        for line in before_jsonl.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    mod = runpy.run_path("scripts/run_v11_usage_traces.py")
    scenarios: list[dict[str, Any]] = mod["_build_105_scenarios"]()
    tl_before_metrics = json.loads(results[0].read_text(encoding="utf-8"))["metrics"]
    tl_after_metrics = json.loads(results[-1].read_text(encoding="utf-8"))["metrics"]

    out_path, payload = asyncio.run(
        rerun_truncated_subset(
            scenarios,
            before_rows,
            timeline_dev_before_path=results[0],
            timeline_dev_after_path=results[-1],
            tl_before_metrics=tl_before_metrics,
            tl_after_metrics=tl_after_metrics,
        )
    )
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    print(json.dumps(payload["l3_truncated_subset"], indent=2))
    print(json.dumps(payload["timeline_dev_comparison"], indent=2))


if __name__ == "__main__":
    main()

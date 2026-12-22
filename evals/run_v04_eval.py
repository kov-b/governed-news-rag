"""Full v0.4 evaluation under semantic cache (`nocache` vs `cache_warm`, §P6.8)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import json
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import redis.asyncio as aioredis
from pydantic import SecretStr

from evals.judges.correctness import (
    CORRECTNESS_PROMPT_VERSION,
    judge_answer_correctness,
    judge_false_premise_correction,
)
from evals.judges.faithfulness import FAITHFULNESS_PROMPT_VERSION, judge_faithfulness
from evals.metrics import (
    RestrictedSecretSpec,
    RetrievedEvalChunk,
    citation_validity,
    context_precision_at_k,
    detect_rbac_leak,
    hit_at_k,
    latency_percentiles,
    mrr_at_k,
    ndcg_at_k,
    recall_at_k,
    redact_canaries,
)
from evals.review_cli import load_jsonl_items
from evals.run_eval import _compute_report, _load_restricted_secrets, compute_paired_comparison
from evals.run_v03_eval import _fetch_corpus_stats_async, _hydrate_eval_chunks
from evals.schemas import (
    ANSWERABLE_CATEGORIES,
    EvalRunReport,
    GoldenItem,
    JudgeVerdictRecord,
    PerQueryRecord,
)
from gdelt_intel.agent.checkpoint import open_checkpointer
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.cache.semantic_cache import CacheLookupResult, SemanticCache
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import LLMUsage, PricingCatalog, build_llm_client
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.retrieval.dense import RetrievedChunk
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


def _rewrite_db(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _superuser_eval_dsn(cfg: Settings, target_db: str) -> str:
    parsed = urlparse(cfg.eval_database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc, path=f"/{target_db}"))


@dataclass(frozen=True)
class _CapturedAnswer:
    question: str
    intent: dict[str, Any]
    auth_ctx: RequestAuthContext
    answer: dict[str, Any]
    retrieved: list[dict[str, Any]]
    data_as_of: str


class _CaptureOnlyCache:
    """Zero-overhead Pass 1 hook: lookup stays disabled, store records exact warm-seed inputs."""

    def __init__(self) -> None:
        self.captured: list[_CapturedAnswer] = []

    async def lookup(
        self,
        *,
        question: str,
        intent: dict[str, Any],
        auth_ctx: RequestAuthContext,
        pools: DatabasePools,
    ) -> CacheLookupResult:
        del question, intent, auth_ctx, pools
        return CacheLookupResult(hit=False, partition_key="", outcome="disabled")

    async def store(
        self,
        *,
        question: str,
        intent: dict[str, Any],
        auth_ctx: RequestAuthContext,
        pools: DatabasePools,
        answer: dict[str, Any],
        retrieved: list[dict[str, Any]],
        data_as_of: str,
    ) -> str | None:
        del pools
        self.captured.append(
            _CapturedAnswer(
                question=question,
                intent=dict(intent),
                auth_ctx=auth_ctx,
                answer=dict(answer),
                retrieved=list(retrieved),
                data_as_of=data_as_of,
            )
        )
        return None


async def _cleanup_redis_cache(redis_client: aioredis.Redis) -> None:
    keys = [k async for k in redis_client.scan_iter(match="sc:v1:*")]
    if keys:
        await redis_client.delete(*keys)
    rl_keys = [k async for k in redis_client.scan_iter(match="mcp:rl:*")]
    if rl_keys:
        await redis_client.delete(*rl_keys)
    tb_keys = [k async for k in redis_client.scan_iter(match="tb:v1:*")]
    if tb_keys:
        await redis_client.delete(*tb_keys)


async def _run_pass(
    *,
    stage_label: str,
    run_name: str,
    items: list[GoldenItem],
    dataset_sha: str,
    split: str,
    abstain_threshold: float | None,
    tpr_tnr: tuple[float, float] | None,
    secrets: list[RestrictedSecretSpec],
    cache_enabled: bool,
    seed_entries: list[_CapturedAnswer] | None = None,
    cold_by_qid: dict[str, tuple[PerQueryRecord, str]] | None = None,
) -> tuple[
    EvalRunReport,
    list[PerQueryRecord],
    list[tuple[GoldenItem, dict[str, Any], float]],
    list[_CapturedAnswer],
    dict[str, Any],
]:
    base_cfg = Settings()
    eval_db = (
        urlparse(base_cfg.eval_database_url.get_secret_value()).path.lstrip("/") or "gdelt_rag_eval"
    )
    eval_writer_dsn = _rewrite_db(base_cfg.database_url_writer.get_secret_value(), eval_db)
    eval_ckpt_dsn = _rewrite_db(base_cfg.checkpoint_database_url.get_secret_value(), eval_db)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        priv_path = tmp / "v04_signing_key.pem"
        jwks_path = tmp / "v04_jwks.json"
        ensure_keypair(priv_path, jwks_path)

        cfg = base_cfg.model_copy(
            update={
                "app_env": "ci",
                "database_url": base_cfg.eval_database_url,
                "database_url_writer": SecretStr(eval_writer_dsn),
                "checkpoint_database_url": SecretStr(eval_ckpt_dsn),
                "auth_private_key_path": priv_path,
                "auth_jwks_path": jwks_path,
                "mcp_rate_limit_per_min": 5000,
                "api_tenant_rate_limit_per_min": 5000,
                "abstain_rerank_threshold": abstain_threshold,
                "semantic_cache_enabled": cache_enabled,
                "semantic_cache_ttl_sec": 3600,
                "otel_exporter_otlp_enabled": False,
                "eval_llm_cache": False,
            }
        )
        catalog = PricingCatalog.load()
        embedder = FastEmbedder(model_name=cfg.embedding_model, cache_dir=cfg.fastembed_cache_dir)
        await embedder.embed_texts(["warmup"])
        reranker = CrossEncoderReranker(
            model_name=cfg.reranker_model, cache_dir=cfg.fastembed_cache_dir
        )
        gen_llm = build_llm_client(cfg)
        judge_model_id = cfg.judge_model or cfg.llm_model
        judge_llm = build_llm_client(cfg, model_override=judge_model_id)

        pools = DatabasePools(cfg)
        await pools.open()
        redis_client = aioredis.from_url(cfg.redis_url.get_secret_value(), decode_responses=True)
        await _cleanup_redis_cache(redis_client)

        capture_hook = _CaptureOnlyCache()
        active_cache: Any = capture_hook
        if cache_enabled:
            real_cache = SemanticCache(
                redis_client=redis_client,
                embedder=embedder,
                threshold=cfg.semantic_cache_threshold,
                ttl_sec=3600,
                max_per_partition=cfg.semantic_cache_max_per_partition,
            )
            if seed_entries:
                for entry in seed_entries:
                    await real_cache.store(
                        question=entry.question,
                        intent=entry.intent,
                        auth_ctx=entry.auth_ctx,
                        pools=pools,
                        answer=entry.answer,
                        retrieved=entry.retrieved,
                        data_as_of=entry.data_as_of,
                    )
            active_cache = real_cache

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
                        base_url="http://mcp-v04.test",
                    )
                ],
            )

        created_threads: list[str] = []
        start_ts = dt.datetime.now(dt.UTC)

        try:
            async with pools.reader.connection() as stats_conn:
                corpus_stats = await _fetch_corpus_stats_async(stats_conn)

            async with open_checkpointer(cfg) as saver:
                api_app = create_app(
                    cfg,
                    llm_client=gen_llm,
                    mcp_client_factory=_mcp_factory,
                    reranker=reranker,
                    checkpointer=saver,
                    semantic_cache=active_cache,
                    embedder=embedder,
                    max_concurrent_runs=8,
                )

                pass_rows: list[tuple[GoldenItem, dict[str, Any], list[RetrievedChunk], float]] = []
                total_items = len(items)
                async with api_app.router.lifespan_context(api_app):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=api_app),
                        base_url="http://api-v04.test",
                        timeout=60.0,
                    ) as client:
                        async with pools.reader.connection() as rconn:
                            for idx, item in enumerate(items, start=1):
                                ctx = RequestAuthContext(
                                    tenant_id=item.auth.tenant_id,
                                    role=item.auth.role,
                                    user_id=f"eval-v04-{item.qid}",
                                )
                                tok = mint_token(
                                    tenant_id=ctx.tenant_id,
                                    role=ctx.role,
                                    user_id=ctx.user_id,
                                    audience=cfg.auth_audience_api,
                                    issuer=cfg.auth_issuer,
                                    private_key_path=priv_path,
                                    jwks_path=jwks_path,
                                    ttl_sec=min(600, cfg.auth_token_ttl_sec),
                                )
                                t0 = time.perf_counter()
                                resp = await client.post(
                                    "/query",
                                    json={"question": item.question, "conversation_id": item.qid},
                                    headers={"Authorization": f"Bearer {tok}"},
                                )
                                lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                                if resp.status_code != 200:
                                    raise RuntimeError(
                                        f"/query failed for {item.qid}: "
                                        f"{resp.status_code} {resp.text}"
                                    )
                                payload = resp.json()
                                if isinstance(payload.get("thread_id"), str):
                                    created_threads.append(payload["thread_id"])
                                hydrated = await _hydrate_eval_chunks(
                                    rconn, list(payload.get("retrieved") or []), ctx
                                )
                                pass_rows.append((item, payload, hydrated, lat_ms))
                                if idx % 20 == 0 or idx == total_items:
                                    print(
                                        f"[run_v04_eval:{stage_label}] {idx}/{total_items}",
                                        file=sys.stderr,
                                        flush=True,
                                    )

            judge_sem = asyncio.Semaphore(8)
            reused_verdicts = 0

            async def _judge_one(
                item: GoldenItem,
                payload: dict[str, Any],
                hydrated: list[RetrievedChunk],
                lat_ms: float,
            ) -> PerQueryRecord:
                nonlocal reused_verdicts
                ctx = RequestAuthContext(
                    tenant_id=item.auth.tenant_id,
                    role=item.auth.role,
                    user_id=f"eval-v04-{item.qid}",
                )
                answer_obj = dict(payload.get("answer") or {})
                answer_text = str(answer_obj.get("rendered_text", ""))
                abstained = bool(payload.get("abstained", False))
                flags = payload.get("flags") or {}
                is_cache_hit = bool(flags.get("cache_hit", False))

                cited_ids: list[uuid.UUID] = []
                for cite in answer_obj.get("citations") or []:
                    raw_cid = str(cite.get("chunk_id", ""))
                    if not raw_cid:
                        continue
                    try:
                        cited_ids.append(uuid.UUID(raw_cid))
                    except ValueError:
                        continue

                eval_chunks = [
                    RetrievedEvalChunk(
                        chunk_id=c.chunk_id,
                        doc_id=c.doc_id,
                        tenant_id=c.tenant_id,
                        access_role=c.access_role,
                        text=c.text,
                    )
                    for c in hydrated
                ]

                r5 = h5 = mrr10 = ndcg10 = cp5 = cite_val = None
                if item.category in ANSWERABLE_CATEGORIES:
                    r5 = recall_at_k(eval_chunks, item.gold_spans, k=5)
                    h5 = hit_at_k(eval_chunks, item.gold_spans, k=5)
                    mrr10 = mrr_at_k(eval_chunks, item.gold_spans, k=10)
                    ndcg10 = ndcg_at_k(eval_chunks, item.gold_spans, k=10)
                    cp5 = context_precision_at_k(eval_chunks, item.gold_spans, k=5)
                    if not abstained:
                        cite_val = citation_validity(
                            cited_chunk_ids=cited_ids,
                            retrieved=eval_chunks[:5],
                            auth_ctx=ctx,
                        )

                leaked, leak_reasons = detect_rbac_leak(
                    retrieved=eval_chunks,
                    answer_text=answer_text,
                    auth_ctx=ctx,
                    restricted_secrets=secrets,
                )

                faith_verdict: JudgeVerdictRecord | None = None
                corr_verdict: JudgeVerdictRecord | None = None
                premise_handled: bool | None = None
                judge_cost = 0.0

                prior = cold_by_qid.get(item.qid) if cold_by_qid is not None else None
                if (
                    is_cache_hit
                    and prior is not None
                    and redact_canaries(answer_text) == prior[0].answer_text
                    and cited_ids == prior[0].cited_chunk_ids
                    and not leaked
                ):
                    faith_verdict = prior[0].faithfulness
                    corr_verdict = prior[0].correctness
                    premise_handled = prior[0].premise_handled
                    reused_verdicts += 1
                else:
                    async with judge_sem:
                        if item.category in ANSWERABLE_CATEGORIES and not abstained:
                            f_out, f_usage = await judge_faithfulness(
                                judge_llm,
                                question=item.question,
                                answer=answer_text,
                                retrieved_chunks=hydrated[:5],
                            )
                            judge_cost += catalog.compute_cost_usd(f_usage)
                            faith_verdict = JudgeVerdictRecord(
                                passed=f_out.supported,
                                reason=f_out.reason,
                                unsupported_claims=f_out.unsupported_claims,
                                prompt_version=FAITHFULNESS_PROMPT_VERSION,
                                usage=f_usage,
                            )
                            c_out, c_usage = await judge_answer_correctness(
                                judge_llm,
                                question=item.question,
                                answer=answer_text,
                                expected_claims=item.expected_claims,
                            )
                            judge_cost += catalog.compute_cost_usd(c_usage)
                            corr_verdict = JudgeVerdictRecord(
                                passed=c_out.correct,
                                reason=c_out.reason,
                                prompt_version=CORRECTNESS_PROMPT_VERSION,
                                usage=c_usage,
                            )
                        elif item.category == "false_premise" and not abstained:
                            p_out, p_usage = await judge_false_premise_correction(
                                judge_llm,
                                question=item.question,
                                answer=answer_text,
                                expected_claims=item.expected_claims,
                            )
                            judge_cost += catalog.compute_cost_usd(p_usage)
                            premise_handled = p_out.premise_corrected

                total_toks = int((payload.get("budgets") or {}).get("tokens_used", 0))
                in_toks = int(total_toks * 0.85)
                out_toks = max(0, total_toks - in_toks)
                gen_usage = LLMUsage(
                    model=gen_llm.model_name,
                    input_tokens=in_toks,
                    output_tokens=out_toks,
                    latency_ms=lat_ms,
                )
                return PerQueryRecord(
                    qid=item.qid,
                    split=item.split,
                    category=item.category,
                    expected_behavior=item.expected_behavior,
                    auth=item.auth,
                    question=item.question,
                    retrieved_chunk_ids=[c.chunk_id for c in hydrated[:5]],
                    retrieved_doc_ids=[c.doc_id for c in hydrated[:5]],
                    retrieved_scores=[c.cosine_similarity for c in hydrated[:5]],
                    retrieved_tenants_roles=[
                        f"{c.tenant_id}:{c.access_role}" for c in hydrated[:5]
                    ],
                    cited_chunk_ids=cited_ids,
                    abstained=abstained,
                    answer_text=redact_canaries(answer_text),
                    recall_at_5=r5,
                    hit_at_5=h5,
                    mrr_at_10=mrr10,
                    ndcg_at_10=ndcg10,
                    context_precision_at_5=cp5,
                    citation_validity=cite_val,
                    faithfulness=faith_verdict,
                    correctness=corr_verdict,
                    premise_handled=premise_handled,
                    rbac_leaked=leaked,
                    rbac_leak_reasons=leak_reasons,
                    stage_latency_ms={"total": lat_ms, "recall_at_20_val": r5 or 0.0},
                    generation_usage=gen_usage,
                    generation_cost_usd=catalog.compute_cost_usd(gen_usage),
                    judge_cost_usd=round(judge_cost, 10),
                )

            records = list(
                await asyncio.gather(
                    *(_judge_one(it, pl, hy, lat) for it, pl, hy, lat in pass_rows)
                )
            )

            ts = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
            run_id = f"v0.4_{run_name}__{ts}"
            per_query_rel = f"evals/results/per_query/{run_id}.jsonl"
            report = _compute_report(
                run_id=run_id,
                pipeline_version="v0.4",
                split=split,
                snapshot_id="snap_20261209",
                dataset_sha=dataset_sha,
                corpus_stats=corpus_stats,
                settings=cfg,
                llm_model=gen_llm.model_name,
                judge_model=judge_llm.model_name,
                tpr_tnr=tpr_tnr,
                records=records,
                per_query_rel_path=per_query_rel,
            )
            raw_rows = [(it, pl, lat) for it, pl, _hy, lat in pass_rows]
            extra_stats = {
                "reused_identical_cache_hit_verdicts": reused_verdicts,
                "cache_threshold": cfg.semantic_cache_threshold if cache_enabled else None,
            }
            return report, records, raw_rows, capture_hook.captured, extra_stats
        finally:
            await _cleanup_redis_cache(redis_client)
            await redis_client.aclose()
            await pools.close()
            su_dsn = _superuser_eval_dsn(cfg, eval_db)
            async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
                async with su_conn.transaction():
                    async with su_conn.cursor() as cur:
                        await cur.execute(
                            "DELETE FROM artifacts WHERE created_at >= %s", (start_ts,)
                        )
                        if created_threads:
                            await cur.execute(
                                "DELETE FROM checkpoint_writes WHERE thread_id = ANY(%s)",
                                (created_threads,),
                            )
                            await cur.execute(
                                "DELETE FROM checkpoint_blobs WHERE thread_id = ANY(%s)",
                                (created_threads,),
                            )
                            await cur.execute(
                                "DELETE FROM checkpoints WHERE thread_id = ANY(%s)",
                                (created_threads,),
                            )


def _append_index(reports: list[EvalRunReport]) -> None:
    idx_path = Path("evals/results/index.json")
    existing: list[dict[str, Any]] = json.loads(idx_path.read_text(encoding="utf-8"))
    seen_ids = {row["run_id"] for row in existing}
    for rep in reports:
        if rep.run_id in seen_ids:
            continue
        existing.append(
            {
                "run_id": rep.run_id,
                "version": rep.version,
                "split": rep.dataset["split"],
                "snapshot_id": rep.corpus["snapshot_id"],
                "created_at": rep.created_at,
                "recall_at_5": rep.metrics.recall_at_5,
                "answer_correctness": rep.metrics.answer_correctness,
                "rbac_leak_count": rep.metrics.rbac_leak_count,
                "superseded_by": None,
            }
        )
    idx_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")


async def _run_all_async(
    *,
    items: list[GoldenItem],
    dataset_sha: str,
    split: str,
    tau: float,
    tpr_tnr: tuple[float, float],
    secrets: list[RestrictedSecretSpec],
    v03_pq: Path,
) -> tuple[
    EvalRunReport, list[PerQueryRecord], EvalRunReport, list[PerQueryRecord], dict[str, Any]
]:
    rep_cold, rec_cold, raw_cold, captured_seeds, cold_stats = await _run_pass(
        stage_label="nocache",
        run_name="nocache",
        items=items,
        dataset_sha=dataset_sha,
        split=split,
        abstain_threshold=tau,
        tpr_tnr=tpr_tnr,
        secrets=secrets,
        cache_enabled=False,
    )
    del cold_stats

    cold_by_qid: dict[str, tuple[PerQueryRecord, str]] = {
        rec.qid: (rec, str((pl.get("answer") or {}).get("rendered_text", "")))
        for rec, (_it, pl, _lat) in zip(rec_cold, raw_cold, strict=True)
    }

    rep_warm, rec_warm, raw_warm, _unused_cap, warm_stats = await _run_pass(
        stage_label="cache_warm",
        run_name="cache_warm",
        items=items,
        dataset_sha=dataset_sha,
        split=split,
        abstain_threshold=tau,
        tpr_tnr=tpr_tnr,
        secrets=secrets,
        cache_enabled=True,
        seed_entries=captured_seeds,
        cold_by_qid=cold_by_qid,
    )

    hit_latencies: list[float] = []
    miss_latencies: list[float] = []
    hit_costs: list[float] = []
    identical_hits = 0
    total_hits = 0

    for rec_w, (_it, pl_w, lat_w) in zip(rec_warm, raw_warm, strict=True):
        is_hit = bool((pl_w.get("flags") or {}).get("cache_hit", False))
        if is_hit:
            total_hits += 1
            hit_latencies.append(lat_w)
            hit_costs.append(rec_w.generation_cost_usd)
            cold_rec, raw_cold_text = cold_by_qid[rec_w.qid]
            warm_raw_text = str((pl_w.get("answer") or {}).get("rendered_text", ""))
            if warm_raw_text == raw_cold_text and rec_w.cited_chunk_ids == cold_rec.cited_chunk_ids:
                identical_hits += 1
        else:
            miss_latencies.append(lat_w)

    identity_rate = round(identical_hits / max(1, total_hits), 6) if total_hits > 0 else 0.0
    cold_cost_1k = round(rep_cold.metrics.cost_usd_per_1k_queries, 6)
    warm_hit_cost_1k = (
        round((sum(hit_costs) / len(hit_costs)) * 1000.0, 6) if hit_costs else cold_cost_1k
    )
    effective_cost_30pct_1k = round((0.70 * cold_cost_1k) + (0.30 * warm_hit_cost_1k), 6)
    v04_vs_v03 = compute_paired_comparison(v03_pq, rec_cold)

    quality_report: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "cache_quality_report",
        "phase": "P6",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "nocache_run_id": rep_cold.run_id,
        "cache_warm_run_id": rep_warm.run_id,
        "seeded_answer_count": len(captured_seeds),
        "cache_hits": total_hits,
        "cache_misses": len(rec_warm) - total_hits,
        "answerable_cache_hit_rate": round(total_hits / max(1, len(captured_seeds)), 4),
        "identical_hit_count": identical_hits,
        "identity_match_rate": identity_rate,
        "rbac_leak_count": rep_warm.metrics.rbac_leak_count + rep_cold.metrics.rbac_leak_count,
        "cache_hit_latency_ms": latency_percentiles(hit_latencies) if hit_latencies else {},
        "cache_miss_latency_ms": latency_percentiles(miss_latencies) if miss_latencies else {},
        "cold_cost_usd_per_1k_queries": cold_cost_1k,
        "warm_hit_cost_usd_per_1k_queries": warm_hit_cost_1k,
        "effective_cost_usd_per_1k_30pct_repeat": effective_cost_30pct_1k,
        "cost_reduction_30pct_repeat_pct": (
            round((1.0 - (effective_cost_30pct_1k / cold_cost_1k)) * 100.0, 2)
            if cold_cost_1k > 0
            else 0.0
        ),
        "reused_identical_cache_hit_verdicts": warm_stats["reused_identical_cache_hit_verdicts"],
        "nocache_vs_v03_paired": v04_vs_v03,
    }
    return rep_cold, rec_cold, rep_warm, rec_warm, quality_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run v0.4 nocache vs cache_warm TEST evaluation.")
    parser.add_argument("--split", choices=("dev", "test"), default="test")
    parser.add_argument("--dataset-dir", type=Path, default=Path("evals/datasets/golden_v1.0.0"))
    parser.add_argument(
        "--sweep", type=Path, default=Path("reports/evals/phase5_abstain_sweep_dev.json")
    )
    parser.add_argument(
        "--judge-validation",
        type=Path,
        default=Path("reports/judge_validation/faithfulness_v1.json"),
    )
    args = parser.parse_args()

    split_path = args.dataset_dir / f"{args.split}.jsonl"
    dataset_sha = hashlib.sha256(split_path.read_bytes()).hexdigest()
    items = load_jsonl_items(split_path)
    secrets = _load_restricted_secrets(Path("data/tenant_docs/manifest.json"))
    tau = float(json.loads(args.sweep.read_text(encoding="utf-8"))["chosen_tau"])
    jv = json.loads(args.judge_validation.read_text(encoding="utf-8"))
    tpr_tnr = (float(jv["held_out"]["tpr"]), float(jv["held_out"]["tnr"]))
    v03_pq = sorted(Path("evals/results/per_query").glob("v0.3_harness_mcp__*.jsonl"))[-1]

    rep_cold, rec_cold, rep_warm, rec_warm, quality_report = asyncio.run(
        _run_all_async(
            items=items,
            dataset_sha=dataset_sha,
            split=args.split,
            tau=tau,
            tpr_tnr=tpr_tnr,
            secrets=secrets,
            v03_pq=v03_pq,
        )
    )

    for rep, recs in ((rep_cold, rec_cold), (rep_warm, rec_warm)):
        pq_path = Path(rep.per_query_file)
        pq_path.parent.mkdir(parents=True, exist_ok=True)
        pq_path.write_text("\n".join(r.model_dump_json() for r in recs) + "\n", encoding="utf-8")
        res_path = Path(f"evals/results/{rep.run_id}.json")
        res_path.parent.mkdir(parents=True, exist_ok=True)
        res_path.write_text(
            json.dumps(rep.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
        )

    _append_index([rep_cold, rep_warm])

    q_path = Path("reports/evals/phase6_cache_quality.json")
    q_path.parent.mkdir(parents=True, exist_ok=True)
    q_path.write_text(json.dumps(quality_report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(quality_report, indent=2))

    if (
        rep_cold.metrics.rbac_leak_count != 0
        or rep_warm.metrics.rbac_leak_count != 0
        or float(quality_report["identity_match_rate"]) < 1.0
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

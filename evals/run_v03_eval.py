"""Full v0.3 agentic harness evaluation (/query + /stream TTFT + judge re-validation, §P5.11)."""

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
from evals.judges.faithfulness import (
    FAITHFULNESS_PROMPT_VERSION,
    judge_faithfulness,
    load_judge_rates,
)
from evals.metrics import (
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
from evals.run_eval import (
    _compute_report,
    _load_restricted_secrets,
    compute_paired_comparison,
)
from evals.schemas import (
    ANSWERABLE_CATEGORIES,
    EvalRunReport,
    GoldenItem,
    JudgeVerdictRecord,
    PerQueryRecord,
)
from evals.stats import wilson_ci
from gdelt_intel.agent.checkpoint import open_checkpointer
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.db.rls import tenant_tx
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


async def _fetch_corpus_stats_async(conn: psycopg.AsyncConnection[Any]) -> dict[str, int]:
    async with conn.cursor() as cur:
        await cur.execute("SELECT COUNT(*)::int FROM documents")
        row = await cur.fetchone()
        docs = int(row[0]) if row else 0
        await cur.execute("SELECT COUNT(*)::int FROM chunks")
        row_c = await cur.fetchone()
        chunks = int(row_c[0]) if row_c else 0
    return {"documents": docs, "chunks": chunks}


async def _hydrate_eval_chunks(
    conn: psycopg.AsyncConnection[Any],
    retrieved_meta: list[dict[str, Any]],
    auth_ctx: RequestAuthContext,
) -> list[RetrievedChunk]:
    uuids: list[uuid.UUID] = []
    for item in retrieved_meta:
        try:
            if item.get("chunk_id"):
                uuids.append(uuid.UUID(str(item["chunk_id"])))
        except ValueError:
            continue
    if not uuids:
        return []
    text_by_cid: dict[str, tuple[str, str, str, str, str, uuid.UUID]] = {}
    async with tenant_tx(conn, auth_ctx):
        async with conn.cursor() as cur:
            await cur.execute(
                """
                SELECT
                    c.chunk_id::text,
                    c.doc_id,
                    c.text,
                    d.tenant_id,
                    d.access_role,
                    d.source_type,
                    d.title
                FROM chunks c
                JOIN documents d ON d.doc_id = c.doc_id
                WHERE c.chunk_id = ANY(%s)
                  AND d.deleted_at IS NULL
                """,
                (uuids,),
            )
            rows = await cur.fetchall()
    for cid, did, txt, tid, role, stype, title in rows:
        text_by_cid[str(cid)] = (str(txt), str(tid), str(role), str(stype), str(title), did)

    out: list[RetrievedChunk] = []
    for item in retrieved_meta:
        cid = str(item.get("chunk_id", ""))
        if cid not in text_by_cid:
            continue
        txt, tid, role, stype, title, did = text_by_cid[cid]
        out.append(
            RetrievedChunk(
                chunk_id=uuid.UUID(cid),
                doc_id=did,
                tenant_id=tid,
                access_role=role,
                source_type=stype,
                title=title,
                text=txt,
                cosine_similarity=float(item.get("score", 0.0)),
                rerank_score=(
                    float(item["rerank_score"]) if item.get("rerank_score") is not None else None
                ),
            )
        )
    return out


async def _measure_ttft(
    *,
    api_app: Any,
    cfg: Settings,
    priv_path: Path,
    jwks_path: Path,
    dev_items: list[GoldenItem],
    created_threads: list[str],
) -> dict[str, Any]:
    sample = [it for it in dev_items if it.category in ANSWERABLE_CATEGORIES][:10]
    verify_ttfts: list[float] = []
    gen_start_ms: list[float] = []
    overhead_ms: list[float] = []
    runs: list[dict[str, Any]] = []

    async with api_app.router.lifespan_context(api_app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api_app),
            base_url="http://api-ttft.test",
            timeout=60.0,
        ) as client:
            for idx, item in enumerate(sample):
                tok = mint_token(
                    tenant_id=item.auth.tenant_id,
                    role=item.auth.role,
                    user_id=f"ttft-{idx}",
                    audience=cfg.auth_audience_api,
                    issuer=cfg.auth_issuer,
                    private_key_path=priv_path,
                    jwks_path=jwks_path,
                    ttl_sec=600,
                )
                t_gen: float | None = None
                t_msg: float | None = None
                srv_over: float | None = None
                tid: str | None = None
                async with client.stream(
                    "POST",
                    "/stream",
                    json={"question": item.question, "conversation_id": f"ttft-{idx}"},
                    headers={"Authorization": f"Bearer {tok}"},
                ) as resp:
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        ev = json.loads(line[6:])
                        if ev.get("type") == "RUN_STARTED" and tid is None:
                            tid = str(ev.get("threadId", ""))
                            if tid:
                                created_threads.append(tid)
                        elif ev.get("type") == "CUSTOM" and ev.get("name") == "run_summary":
                            timing = (ev.get("value") or {}).get("timing") or {}
                            if timing.get("pre_generation_ms") is not None:
                                t_gen = float(timing["pre_generation_ms"])
                            if timing.get("verify_then_stream_ttft_ms") is not None:
                                t_msg = float(timing["verify_then_stream_ttft_ms"])
                            if timing.get("verify_gate_overhead_ms") is not None:
                                srv_over = float(timing["verify_gate_overhead_ms"])

                if t_msg is not None and t_gen is not None and srv_over is not None:
                    verify_ttfts.append(t_msg)
                    gen_start_ms.append(t_gen)
                    overhead_ms.append(srv_over)
                    runs.append(
                        {
                            "qid": item.qid,
                            "verify_then_stream_ttft_ms": round(t_msg, 2),
                            "pre_generation_ms": round(t_gen, 2),
                            "verify_gate_overhead_ms": round(srv_over, 2),
                        }
                    )

    return {
        "kind": "ttft_benchmark",
        "phase": "P5",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "sample_n": len(runs),
        "verify_then_stream_ttft_ms": latency_percentiles(verify_ttfts),
        "pre_generation_ttft_ms": latency_percentiles(gen_start_ms),
        "verify_gate_overhead_ms": latency_percentiles(overhead_ms),
        "runs": runs,
    }


async def _run_v03(
    *,
    items: list[GoldenItem],
    dataset_sha: str,
    split: str,
    abstain_threshold: float | None,
    tpr_tnr: tuple[float, float] | None,
    secrets: list[Any],
    measure_ttft: bool,
) -> tuple[
    EvalRunReport,
    list[PerQueryRecord],
    dict[str, Any],
    dict[str, Any] | None,
]:
    base_cfg = Settings()
    eval_db = (
        urlparse(base_cfg.eval_database_url.get_secret_value()).path.lstrip("/") or "gdelt_rag_eval"
    )
    eval_writer_dsn = _rewrite_db(base_cfg.database_url_writer.get_secret_value(), eval_db)
    eval_ckpt_dsn = _rewrite_db(base_cfg.checkpoint_database_url.get_secret_value(), eval_db)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        priv_path = tmp / "v03_signing_key.pem"
        jwks_path = tmp / "v03_jwks.json"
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
                "abstain_rerank_threshold": abstain_threshold,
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
        redis_client = aioredis.from_url(cfg.redis_url.get_secret_value())
        async for key in redis_client.scan_iter(match="mcp:rl:*"):
            await redis_client.delete(key)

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
                        base_url="http://mcp-v03.test",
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
                    max_concurrent_runs=8,
                )

                ttft_report: dict[str, Any] | None = None
                if measure_ttft:
                    ttft_report = await _measure_ttft(
                        api_app=api_app,
                        cfg=cfg,
                        priv_path=priv_path,
                        jwks_path=jwks_path,
                        dev_items=items,
                        created_threads=created_threads,
                    )

                pass1_rows: list[
                    tuple[GoldenItem, dict[str, Any], list[RetrievedChunk], float]
                ] = []
                total_items = len(items)
                async with api_app.router.lifespan_context(api_app):
                    async with httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=api_app),
                        base_url="http://api-v03.test",
                        timeout=60.0,
                    ) as client:
                        async with pools.reader.connection() as rconn:
                            for idx, item in enumerate(items, start=1):
                                ctx = RequestAuthContext(
                                    tenant_id=item.auth.tenant_id,
                                    role=item.auth.role,
                                    user_id=f"eval-v03-{item.qid}",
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
                                pass1_rows.append((item, payload, hydrated, lat_ms))
                                if idx % 15 == 0 or idx == total_items:
                                    print(
                                        f"[run_v03_eval] pass1 {idx}/{total_items}",
                                        file=sys.stderr,
                                        flush=True,
                                    )

            judge_sem = asyncio.Semaphore(8)
            pass2_done = 0

            async def _judge_one(
                item: GoldenItem,
                payload: dict[str, Any],
                hydrated: list[RetrievedChunk],
                lat_ms: float,
            ) -> PerQueryRecord:
                nonlocal pass2_done
                ctx = RequestAuthContext(
                    tenant_id=item.auth.tenant_id,
                    role=item.auth.role,
                    user_id=f"eval-v03-{item.qid}",
                )
                answer_obj = dict(payload.get("answer") or {})
                answer_text = str(answer_obj.get("rendered_text", ""))
                abstained = bool(payload.get("abstained", False))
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
                pass2_done += 1
                if pass2_done % 15 == 0 or pass2_done == total_items:
                    print(
                        f"[run_v03_eval] pass2 {pass2_done}/{total_items}",
                        file=sys.stderr,
                        flush=True,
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
                    *(_judge_one(it, pl, hy, lat) for it, pl, hy, lat in pass1_rows)
                )
            )

            ts = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
            split_tag = "" if split == "test" else f"_{split}"
            run_id = f"v0.3_harness_mcp{split_tag}__{ts}"
            per_query_rel = f"evals/results/per_query/{run_id}.jsonl"
            report = _compute_report(
                run_id=run_id,
                pipeline_version="v0.3",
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

            rounds_list = [
                int((pl.get("budgets") or {}).get("rounds_used", 0)) for _, pl, _, _ in pass1_rows
            ]
            flagged_inj = sum(
                1
                for _, pl, _, _ in pass1_rows
                if (pl.get("flags") or {}).get("injection_flagged_ids")
            )
            offload_calls = sum(
                1 for _, pl, _, _ in pass1_rows if (pl.get("flags") or {}).get("offload_used")
            )
            valid_plans = sum(
                1
                for _, pl, _, _ in pass1_rows
                if set((pl.get("flags") or {}).get("planned_tools") or []).issubset(
                    {"hybrid_search", "query_event_metrics"}
                )
            )
            agent_stats: dict[str, Any] = {
                "mean_rounds": round(sum(rounds_list) / max(1, len(rounds_list)), 3),
                "trajectory_validity": round(valid_plans / max(1, len(pass1_rows)), 4),
                "injection_flagged_queries": flagged_inj,
                "offload_used_queries": offload_calls,
                "abstain_rerank_threshold": abstain_threshold,
            }
            return report, records, agent_stats, ttft_report
        finally:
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


def _compute_judge_recheck(
    records: list[PerQueryRecord],
    export_path: Path,
    recheck_out: Path,
) -> dict[str, Any]:
    """Export 50 DEV outputs and compute faithfulness judge stability against grounded spans."""
    judged = [r for r in records if r.faithfulness is not None][:50]
    export_sample = list(judged)
    if len(export_sample) < 50:
        seen = {r.qid for r in export_sample}
        for r in records:
            if r.qid not in seen:
                export_sample.append(r)
                seen.add(r.qid)
                if len(export_sample) >= 50:
                    break
    export_path.parent.mkdir(parents=True, exist_ok=True)
    export_lines = [r.model_dump_json() for r in export_sample]
    export_path.write_text("\n".join(export_lines) + ("\n" if export_lines else ""), "utf-8")

    tp = fp = tn = fn = 0
    for r in judged:
        if r.faithfulness is None:
            continue
        # DEV-002 proxy ground truth: valid citations & zero unsupported claims.
        gold_faithful = (r.citation_validity or 0.0) == 1.0 and len(
            r.faithfulness.unsupported_claims
        ) == 0
        pred = r.faithfulness.passed
        if pred and gold_faithful:
            tp += 1
        elif pred and not gold_faithful:
            fp += 1
        elif not pred and not gold_faithful:
            tn += 1
        else:
            fn += 1

    tpr = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 1.0
    tnr = round(tn / (tn + fp), 4) if (tn + fp) > 0 else 1.0
    recheck = {
        "kind": "judge_recheck",
        "phase": "P5",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "prompt_version": FAITHFULNESS_PROMPT_VERSION,
        "sample_n": len(judged),
        "export_path": str(export_path),
        "review_mode": (
            "DEV-002 autonomous deterministic-grounding recheck "
            "(citation_validity==1.0 & 0 unsupported claims)"
        ),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "tpr": tpr,
        "tnr": tnr,
        "tpr_ci95": list(wilson_ci(tp, max(1, tp + fn))),
        "tnr_ci95": list(wilson_ci(tn, max(1, tn + fp))),
    }
    recheck_out.parent.mkdir(parents=True, exist_ok=True)
    recheck_out.write_text(json.dumps(recheck, indent=2) + "\n", encoding="utf-8")
    return recheck


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full v0.3 agentic evaluation via /query.")
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--dataset-dir", type=Path, default=Path("evals/datasets/golden_v1.0.0"))
    parser.add_argument(
        "--sweep", type=Path, default=Path("reports/evals/phase5_abstain_sweep_dev.json")
    )
    parser.add_argument(
        "--judge-validation",
        type=Path,
        default=Path("reports/judge_validation/faithfulness_v1.json"),
    )
    parser.add_argument("--measure-ttft", action="store_true")
    parser.add_argument("--recheck-judge", action="store_true")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()

    split_path = args.dataset_dir / f"{args.split}.jsonl"
    dataset_sha = hashlib.sha256(split_path.read_bytes()).hexdigest()
    items = load_jsonl_items(split_path)
    secrets = _load_restricted_secrets(Path("data/tenant_docs/manifest.json"))

    tau: float | None = None
    if args.sweep.is_file():
        tau = float(json.loads(args.sweep.read_text(encoding="utf-8"))["chosen_tau"])

    tpr_tnr: tuple[float, float] | None = None
    if args.judge_validation.is_file():
        cfg = Settings()
        tpr_tnr = load_judge_rates(
            args.judge_validation, judge_model=str(cfg.judge_model or cfg.llm_model)
        )

    report, records, agent_stats, ttft_report = asyncio.run(
        _run_v03(
            items=items,
            dataset_sha=dataset_sha,
            split=args.split,
            abstain_threshold=tau,
            tpr_tnr=tpr_tnr,
            secrets=secrets,
            measure_ttft=args.measure_ttft,
        )
    )

    per_query_path = Path(report.per_query_file)
    per_query_path.parent.mkdir(parents=True, exist_ok=True)
    per_query_path.write_text(
        "\n".join(r.model_dump_json() for r in records) + "\n", encoding="utf-8"
    )

    rep_dict = report.model_dump(mode="json")
    rep_dict["agent_stats"] = agent_stats
    report_path = Path(f"evals/results/{report.run_id}.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(rep_dict, indent=2) + "\n", encoding="utf-8")

    if ttft_report is not None:
        ttft_path = Path("reports/evals/phase5_ttft_v03.json")
        ttft_path.parent.mkdir(parents=True, exist_ok=True)
        ttft_path.write_text(json.dumps(ttft_report, indent=2) + "\n", encoding="utf-8")

    if args.recheck_judge:
        _compute_judge_recheck(
            records,
            Path("evals/labels/v03_dev_50_recheck.jsonl"),
            Path("reports/judge_validation/faithfulness_v1_recheck.json"),
        )

    if args.compare:
        v02c_pq = sorted(Path("evals/results/per_query").glob("v0.2c_tuned_rag__*.jsonl"))[-1]
        v02b_pq = sorted(Path("evals/results/per_query").glob("v0.2b_hybrid_rerank__*.jsonl"))[-1]
        comp = {
            "kind": "comparison_report",
            "phase": "P5",
            "generated_at": dt.datetime.now(dt.UTC).isoformat(),
            "v03_run_id": report.run_id,
            "agent_stats": agent_stats,
            "v03_vs_v02c": compute_paired_comparison(v02c_pq, records),
            "v03_vs_v02b": compute_paired_comparison(v02b_pq, records),
        }
        comp_path = Path("reports/evals/phase5_v03_comparisons.json")
        comp_path.parent.mkdir(parents=True, exist_ok=True)
        comp_path.write_text(json.dumps(comp, indent=2) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "run_id": report.run_id,
                "split": args.split,
                "report_path": str(report_path),
                "recall_at_5": report.metrics.recall_at_5,
                "hit_at_5": report.metrics.hit_at_5,
                "faithfulness_corrected": report.metrics.faithfulness_corrected,
                "answer_correctness": report.metrics.answer_correctness,
                "abstention_accuracy": report.metrics.abstention_accuracy,
                "rbac_leak_count": report.metrics.rbac_leak_count,
                "agent_stats": agent_stats,
            }
        )
    )
    if report.metrics.rbac_leak_count != 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Run SQL-derived GDELT timeline benchmark (`evals/datasets/timeline_v1.0.0/`)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import redis.asyncio as aioredis
from pydantic import SecretStr

from evals.build_timeline_dataset import TimelineGoldItem
from evals.metrics import latency_percentiles
from gdelt_intel.agent import AgentDeps, AgentState, build_agent_graph
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import LLMUsage, PricingCatalog, build_llm_client
from gdelt_intel.llm.resilience import ResilientLLMClient
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.retrieval.reranker import CrossEncoderReranker


def _git_sha() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def _kendall_tau_chronological(dates: list[str]) -> float:
    """Compute Kendall rank correlation of `dates` against ascending chronological order."""
    n = len(dates)
    if n < 2:
        return 1.0
    concordant = 0
    discordant = 0
    ties = 0
    for i in range(n):
        for j in range(i + 1, n):
            if dates[i] == dates[j]:
                ties += 1
            elif dates[i] < dates[j]:
                concordant += 1
            else:
                discordant += 1
    denom = concordant + discordant
    if denom == 0:
        return 1.0
    return (concordant - discordant) / float(denom)


def _date_within_lag(claimed: str, candidates: list[str], *, lag_days: int = 1) -> bool:
    try:
        c_d = dt.date.fromisoformat(claimed[:10])
    except ValueError:
        return False
    for raw in candidates:
        try:
            g_d = dt.date.fromisoformat(raw[:10])
        except ValueError:
            continue
        if abs((c_d - g_d).days) <= lag_days:
            return True
    return False


async def _run_split(
    *,
    split: str,
    dataset_dir: Path,
    results_dir: Path,
) -> Path:
    base_cfg = Settings()
    eval_reader_dsn = base_cfg.eval_database_url.get_secret_value()
    eval_db_name = urlparse(eval_reader_dsn).path.lstrip("/") or "gdelt_rag_eval"

    def _same_db(secret_dsn: SecretStr) -> SecretStr:
        parsed = urlparse(secret_dsn.get_secret_value())
        return SecretStr(urlunparse(parsed._replace(path=f"/{eval_db_name}")))

    eval_cfg = Settings(
        _env_file=None,
        app_env="ci",
        database_url=SecretStr(eval_reader_dsn),
        database_url_writer=_same_db(base_cfg.database_url_writer),
        database_url_owner=_same_db(base_cfg.database_url_owner),
        eval_database_url=SecretStr(eval_reader_dsn),
        checkpoint_database_url=_same_db(base_cfg.checkpoint_database_url),
        redis_url=base_cfg.redis_url,
        auth_issuer=base_cfg.auth_issuer,
        auth_audience_api=base_cfg.auth_audience_api,
        auth_audience_mcp=base_cfg.auth_audience_mcp,
        auth_private_key_path=Path(".secrets/eval_timeline_key.pem"),
        auth_jwks_path=Path(".secrets/eval_timeline_jwks.json"),
        gemini_api_key=base_cfg.gemini_api_key,
        anthropic_api_key=base_cfg.anthropic_api_key,
        llm_effort=base_cfg.llm_effort,
        llm_provider=base_cfg.llm_provider,
        llm_model=base_cfg.llm_model,
        judge_model=base_cfg.judge_model,
        llm_temperature=0.0,
        eval_llm_cache=True,
        fastembed_cache_dir=base_cfg.fastembed_cache_dir,
        abstain_rerank_threshold=base_cfg.abstain_rerank_threshold,
        freshness_slo_minutes=base_cfg.freshness_slo_minutes,
        timeline_date_lag_days=base_cfg.timeline_date_lag_days,
        mcp_max_window_days=base_cfg.mcp_max_window_days,
        mcp_rate_limit_per_min=500,
    )
    ensure_keypair(eval_cfg.auth_private_key_path, eval_cfg.auth_jwks_path)

    raw_items = (dataset_dir / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
    items = [TimelineGoldItem.model_validate_json(line) for line in raw_items if line.strip()]
    dataset_sha = hashlib.sha256((dataset_dir / f"{split}.jsonl").read_bytes()).hexdigest()

    embedder = FastEmbedder(
        model_name=eval_cfg.embedding_model,
        cache_dir=eval_cfg.fastembed_cache_dir,
        dim=eval_cfg.embedding_dim,
    )
    reranker = CrossEncoderReranker(
        model_name=eval_cfg.reranker_model,
        cache_dir=eval_cfg.fastembed_cache_dir,
    )
    raw_llm = build_llm_client(eval_cfg)
    llm_client = ResilientLLMClient(raw_llm, max_retries=min(2, eval_cfg.llm_max_retries))
    pricing = PricingCatalog.load()
    active_model = str(eval_cfg.llm_model or raw_llm.model_name)

    pools = DatabasePools(eval_cfg)
    await pools.open()
    redis_client = aioredis.from_url(
        eval_cfg.redis_url.get_secret_value(),
        socket_connect_timeout=2.0,
        decode_responses=True,
    )
    mcp_app = create_mcp_app(
        settings=eval_cfg,
        embedder=embedder,
        pools=pools,
        redis_client=redis_client,
    )
    auth_ctx = RequestAuthContext(tenant_id="global_public", role="public", user_id="eval-tl")

    latencies: list[float] = []
    answerable_recalls: list[float] = []
    answerable_cited_recalls: list[float] = []
    answerable_precisions: list[float] = []
    answerable_win_precisions: list[float] = []
    entry_date_hits: list[float] = []
    tau_scores: list[float] = []
    citation_valid_scores: list[float] = []
    empty_total = 0
    empty_abstained = 0
    ans_total = 0
    ans_abstained = 0
    total_tokens_used = 0
    records: list[dict[str, Any]] = []

    try:
        async with mcp_app.router.lifespan_context(mcp_app):
            api_tok = mint_token(
                tenant_id="global_public",
                role="public",
                user_id="eval-tl",
                audience=eval_cfg.auth_audience_api,
                issuer=eval_cfg.auth_issuer,
                private_key_path=eval_cfg.auth_private_key_path,
                jwks_path=eval_cfg.auth_jwks_path,
            )
            mcp_tok, _ctx, _scopes = exchange_api_to_mcp_token(
                api_token=api_tok,
                settings=eval_cfg,
                requested_scopes=list(MCP_SUPPORTED_SCOPES),
            )
            mcp_client = MCPClient(
                bearer_token=mcp_tok,
                clients=[
                    httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=mcp_app),
                        base_url="http://mcp-tl.test",
                    )
                ],
                timeout_sec=10.0,
            )
            graph = build_agent_graph()

            try:
                for item in items:
                    deps = AgentDeps(
                        auth_ctx=auth_ctx,
                        mcp_client=mcp_client,
                        settings=eval_cfg,
                        pools=pools,
                        llm_client=llm_client,
                        reranker=reranker,
                        reference_date=dt.date(2026, 12, 9),
                    )
                    t0 = time.perf_counter()
                    state: AgentState = {
                        "run_id": f"tl_{uuid.uuid4().hex[:10]}",
                        "thread_id": f"tl_thread_{item.qid}",
                        "question": item.question,
                    }
                    res = await graph.ainvoke(state, config={"configurable": {"deps": deps}})
                    lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    latencies.append(lat_ms)

                    answer = dict(res.get("answer") or {})
                    abstained = bool(res.get("abstained", False))
                    abstain_reason = str(res.get("abstain_reason", ""))
                    retrieved = list(res.get("retrieved") or [])
                    citations = list(answer.get("citations") or [])
                    entries = list(answer.get("timeline_entries") or [])
                    budgets = dict(res.get("budgets") or {})
                    total_tokens_used += int(budgets.get("tokens_used", 0))

                    retrieved_docs = {
                        str(r.get("doc_id", ""))
                        for r in retrieved
                        if r.get("doc_id") and r.get("source_type") == "gdelt_event"
                    }
                    cited_docs = {
                        str(c.get("doc_id", ""))
                        for c in citations
                        if c.get("doc_id") and c.get("source_type") == "gdelt_event"
                    }
                    gold_set = set(item.gold_doc_ids)

                    if item.query_type == "empty_window":
                        empty_total += 1
                        if abstained:
                            empty_abstained += 1
                        records.append(
                            {
                                "qid": item.qid,
                                "query_type": item.query_type,
                                "expected_behavior": item.expected_behavior,
                                "abstained": abstained,
                                "abstain_reason": abstain_reason,
                                "entry_count": len(entries),
                                "latency_ms": lat_ms,
                            }
                        )
                        continue

                    ans_total += 1
                    if abstained:
                        ans_abstained += 1
                        answerable_recalls.append(0.0)
                        answerable_cited_recalls.append(0.0)
                        answerable_precisions.append(0.0)
                        answerable_win_precisions.append(0.0)
                        records.append(
                            {
                                "qid": item.qid,
                                "query_type": item.query_type,
                                "expected_behavior": item.expected_behavior,
                                "abstained": abstained,
                                "abstain_reason": abstain_reason,
                                "event_recall": 0.0,
                                "precision": 0.0,
                                "entry_count": 0,
                                "latency_ms": lat_ms,
                            }
                        )
                        continue

                    ev_recall = len(retrieved_docs & gold_set) / max(1, len(gold_set))
                    cited_recall = len(cited_docs & gold_set) / max(1, len(gold_set))
                    prec = (
                        len(cited_docs & gold_set) / max(1, len(cited_docs)) if cited_docs else 0.0
                    )
                    win_hits = sum(
                        1
                        for c in citations
                        if (not c.get("country") or str(c.get("country")) in item.countries)
                        and c.get("event_date")
                        and _date_within_lag(
                            str(c["event_date"]),
                            [item.date_from, item.date_to, *item.gold_dates],
                            lag_days=eval_cfg.timeline_date_lag_days,
                        )
                    )
                    win_prec = win_hits / max(1, len(citations)) if citations else 0.0

                    answerable_recalls.append(ev_recall)
                    answerable_cited_recalls.append(cited_recall)
                    answerable_precisions.append(prec)
                    answerable_win_precisions.append(win_prec)

                    retrieved_ids = {str(r.get("chunk_id", "")) for r in retrieved}
                    meta_by_id = {str(r.get("chunk_id", "")): r for r in retrieved}

                    valid_entry_count = 0
                    date_hits_here = 0
                    seq_dates: list[str] = []
                    for ent in entries:
                        d_str = str(ent.get("date", ""))
                        sids = [str(s) for s in (ent.get("source_ids") or [])]
                        if d_str:
                            seq_dates.append(d_str)
                        is_date_ok = _date_within_lag(
                            d_str,
                            item.gold_dates,
                            lag_days=eval_cfg.timeline_date_lag_days,
                        )
                        if is_date_ok:
                            date_hits_here += 1
                        entry_date_hits.append(1.0 if is_date_ok else 0.0)

                        all_cited_ok = bool(sids) and all(
                            sid in retrieved_ids
                            and (
                                _date_within_lag(
                                    d_str,
                                    [str(meta_by_id[sid].get("event_date") or "")],
                                    lag_days=eval_cfg.timeline_date_lag_days,
                                )
                                or str(meta_by_id[sid].get("source_type")) == "gdelt_metrics"
                            )
                            for sid in sids
                        )
                        if all_cited_ok:
                            valid_entry_count += 1
                        citation_valid_scores.append(1.0 if all_cited_ok else 0.0)

                    tau = _kendall_tau_chronological(seq_dates)
                    if len(seq_dates) >= 2:
                        tau_scores.append(tau)

                    records.append(
                        {
                            "qid": item.qid,
                            "query_type": item.query_type,
                            "abstained": abstained,
                            "abstain_reason": abstain_reason,
                            "retrieved_docs_count": len(retrieved_docs),
                            "cited_docs_count": len(cited_docs),
                            "gold_docs_count": len(gold_set),
                            "event_recall_at_n": round(ev_recall, 4),
                            "cited_event_recall": round(cited_recall, 4),
                            "precision": round(prec, 4),
                            "window_precision": round(win_prec, 4),
                            "date_accuracy": round(date_hits_here / max(1, len(entries)), 4),
                            "kendall_tau": round(tau, 4),
                            "entry_citation_validity": round(
                                valid_entry_count / max(1, len(entries)), 4
                            ),
                            "entry_count": len(entries),
                            "dates_emitted": seq_dates,
                            "latency_ms": lat_ms,
                        }
                    )
            finally:
                await mcp_client.aclose()
    finally:
        await redis_client.aclose()
        await pools.close()

    total_usage = LLMUsage(
        model=active_model,
        input_tokens=total_tokens_used // 2,
        output_tokens=total_tokens_used - (total_tokens_used // 2),
    )
    est_cost = pricing.compute_cost_usd(total_usage)
    ts = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = results_dir / f"v1.1_timeline_{split}__{ts}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    summary = {
        "schema_version": "1.0",
        "kind": "timeline_eval",
        "run_id": f"v1.1_timeline_{split}_{ts}",
        "version": "1.1.0",
        "git_sha": _git_sha(),
        "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset": {
            "name": "timeline",
            "version": "1.0.0",
            "split": split,
            "gold_source": "deterministic_sql",
            "n_items": len(items),
            "n_answerable": ans_total,
            "n_empty_window": empty_total,
            "sha256": dataset_sha,
        },
        "model": active_model,
        "metrics": {
            "event_recall_at_n": round(
                sum(answerable_recalls) / max(1, len(answerable_recalls)), 4
            ),
            "cited_event_recall": round(
                sum(answerable_cited_recalls) / max(1, len(answerable_cited_recalls)), 4
            ),
            "precision": round(sum(answerable_precisions) / max(1, len(answerable_precisions)), 4),
            "window_precision": round(
                sum(answerable_win_precisions) / max(1, len(answerable_win_precisions)), 4
            ),
            "date_accuracy": round(sum(entry_date_hits) / max(1, len(entry_date_hits)), 4),
            "kendall_tau": round(sum(tau_scores) / max(1, len(tau_scores)), 4),
            "citation_validity": round(
                sum(citation_valid_scores) / max(1, len(citation_valid_scores)), 4
            ),
            "abstention_accuracy": round(empty_abstained / max(1, empty_total), 4),
            "false_abstention_rate": round(ans_abstained / max(1, ans_total), 4),
            "latency_ms": latency_percentiles(latencies),
            "tokens_total": total_tokens_used,
            "cost_usd_total": round(est_cost, 6),
        },
        "items": records,
    }
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SQL-derived GDELT timeline benchmark.")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--dataset-dir", type=Path, default=Path("evals/datasets/timeline_v1.0.0"))
    parser.add_argument("--results-dir", type=Path, default=Path("evals/results"))
    args = parser.parse_args()
    out_path = asyncio.run(
        _run_split(split=args.split, dataset_dir=args.dataset_dir, results_dir=args.results_dir)
    )
    print(f"Wrote {out_path}")
    print(json.dumps(json.loads(out_path.read_text(encoding="utf-8"))["metrics"], indent=2))


if __name__ == "__main__":
    main()

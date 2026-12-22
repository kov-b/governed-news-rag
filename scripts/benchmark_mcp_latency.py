"""Warm 200-call MCP tool latency and artifact-offload benchmark against gdelt_rag_eval."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import math
import statistics
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import redis.asyncio as aioredis
from pydantic import SecretStr

from gdelt_intel.auth.context import Role
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 3)
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 3)
    val = sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)
    return round(val, 3)


def _rewrite_db(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _superuser_eval_dsn(cfg: Settings, target_db: str) -> str:
    parsed = urlparse(cfg.eval_database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc, path=f"/{target_db}"))


def _load_dev_questions(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get("expected_behavior") == "answer" and item.get("question"):
            rows.append(item)
    if not rows:
        raise RuntimeError(f"No answerable dev questions found in {path}")
    return rows


async def _run_benchmark(
    *,
    calls_per_tool: int,
    dev_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    base_cfg = Settings()
    eval_db_name = (
        urlparse(base_cfg.eval_database_url.get_secret_value()).path.lstrip("/") or "gdelt_rag_eval"
    )
    eval_writer_dsn = _rewrite_db(base_cfg.database_url_writer.get_secret_value(), eval_db_name)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        priv_path = tmp / "bench_key.pem"
        jwks_path = tmp / "bench_jwks.json"
        ensure_keypair(priv_path, jwks_path)

        bench_cfg = base_cfg.model_copy(
            update={
                "database_url": base_cfg.eval_database_url,
                "database_url_writer": SecretStr(eval_writer_dsn),
                "auth_private_key_path": priv_path,
                "auth_jwks_path": jwks_path,
                "mcp_rate_limit_per_min": 5000,
                "mcp_tool_timeout_sec": 5.0,
            }
        )

        pools = DatabasePools(bench_cfg)
        await pools.open()
        redis_client = aioredis.from_url(bench_cfg.redis_url.get_secret_value())
        async for key in redis_client.scan_iter(match="mcp:rl:*"):
            await redis_client.delete(key)

        embedder = FastEmbedder()
        # Pre-warm ONNX FastEmbed model outside timed loop.
        await embedder.embed_texts(["warmup gdelt diplomacy trade security"])

        app = create_mcp_app(
            settings=bench_cfg,
            embedder=embedder,
            reranker=None,
            pools=pools,
            redis_client=redis_client,
        )

        def _mint_for(tenant_id: str, role: Role, user_id: str) -> str:
            return mint_token(
                tenant_id=tenant_id,
                role=role,
                user_id=user_id,
                audience=bench_cfg.auth_audience_mcp,
                issuer=bench_cfg.auth_issuer,
                private_key_path=priv_path,
                jwks_path=jwks_path,
                ttl_sec=300,
                scopes=list(MCP_SUPPORTED_SCOPES),
            )

        dev_questions = _load_dev_questions(dev_path)
        clients_by_ctx: dict[tuple[str, Role], MCPClient] = {}
        start_ts = dt.datetime.now(dt.UTC)

        try:

            async def _get_client(tenant_id: str, role: Role) -> MCPClient:
                key = (tenant_id, role)
                if key not in clients_by_ctx:
                    tok = _mint_for(tenant_id, role, f"bench-{tenant_id}-{role}")
                    c = MCPClient(
                        bearer_token=tok,
                        clients=[
                            httpx.AsyncClient(
                                transport=httpx.ASGITransport(app=app),
                                base_url="http://mcp-bench.test",
                            )
                        ],
                    )
                    await c.list_tools(verify_lock=True)
                    clients_by_ctx[key] = c
                return clients_by_ctx[key]

            # Warm-up calls (excluded from measured statistics)
            warm_client = await _get_client("global_public", "public")
            for idx in range(3):
                q = dev_questions[idx % len(dev_questions)]
                await warm_client.call_tool(
                    "hybrid_search",
                    {"query": str(q["question"])[:256], "top_k": 5},
                    verify_lock=False,
                    resolve_offload=False,
                )
                await warm_client.call_tool(
                    "query_event_metrics",
                    {
                        "date_from": "2026-12-07",
                        "date_to": "2026-12-09",
                        "group_by": "day",
                        "limit": 20,
                    },
                    verify_lock=False,
                    resolve_offload=False,
                )

            latencies_ms: dict[str, list[float]] = defaultdict(list)
            payload_sizes: dict[str, list[int]] = defaultdict(list)
            offloads: dict[str, int] = defaultdict(int)
            errors: dict[str, int] = defaultdict(int)

            # 100 hybrid_search calls
            for idx in range(calls_per_tool):
                q = dev_questions[idx % len(dev_questions)]
                auth = q.get("auth") or {}
                tid = str(auth.get("tenant_id", "global_public"))
                role_raw = str(auth.get("role", "public"))
                role: Role = (
                    role_raw if role_raw in ("public", "analyst", "restricted") else "public"
                )
                client = await _get_client(tid, role)
                top_k = 5 if idx % 3 == 0 else (10 if idx % 3 == 1 else 15)
                args_hs: dict[str, Any] = {"query": str(q["question"])[:256], "top_k": top_k}
                if q.get("countries"):
                    args_hs["countries"] = [str(c) for c in q["countries"][:5]]
                t0 = time.perf_counter()
                try:
                    res = await client.call_tool(
                        "hybrid_search",
                        args_hs,
                        verify_lock=False,
                        resolve_offload=False,
                    )
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    latencies_ms["hybrid_search"].append(dt_ms)
                    if res.get("truncated"):
                        offloads["hybrid_search"] += 1
                        payload_sizes["hybrid_search"].append(int(res["size_bytes"]))
                    else:
                        payload_sizes["hybrid_search"].append(
                            len(
                                json.dumps(res, separators=(",", ":"), ensure_ascii=False).encode(
                                    "utf-8"
                                )
                            )
                        )
                except Exception:
                    errors["hybrid_search"] += 1

            # 100 query_event_metrics calls
            group_bys = ("day", "root_code", "country")
            countries_cycle = (None, "US", "DE", "IN", "CN", "GB", "FR", "UA")
            for idx in range(calls_per_tool):
                client = await _get_client("global_public", "public")
                gb = group_bys[idx % len(group_bys)]
                cc = countries_cycle[idx % len(countries_cycle)]
                args_qm: dict[str, Any] = {
                    "date_from": "2026-12-07",
                    "date_to": "2026-12-09",
                    "group_by": gb,
                    "limit": 20,
                }
                if cc is not None:
                    args_qm["country"] = cc
                t0 = time.perf_counter()
                try:
                    res = await client.call_tool(
                        "query_event_metrics",
                        args_qm,
                        verify_lock=False,
                        resolve_offload=False,
                    )
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    latencies_ms["query_event_metrics"].append(dt_ms)
                    if res.get("truncated"):
                        offloads["query_event_metrics"] += 1
                        payload_sizes["query_event_metrics"].append(int(res["size_bytes"]))
                    else:
                        payload_sizes["query_event_metrics"].append(
                            len(
                                json.dumps(res, separators=(",", ":"), ensure_ascii=False).encode(
                                    "utf-8"
                                )
                            )
                        )
                except Exception:
                    errors["query_event_metrics"] += 1

        finally:
            for c in clients_by_ctx.values():
                await c.aclose()
            await redis_client.aclose()
            await pools.close()

            su_dsn = _superuser_eval_dsn(bench_cfg, eval_db_name)
            async with await psycopg.AsyncConnection.connect(su_dsn) as su_conn:
                async with su_conn.transaction():
                    async with su_conn.cursor() as cur:
                        await cur.execute(
                            "DELETE FROM artifacts WHERE created_at >= %s",
                            (start_ts,),
                        )

    tools_summary: dict[str, Any] = {}
    all_latencies: list[float] = []
    total_calls = 0
    total_errors = 0
    total_offloads = 0

    for tool_name in ("hybrid_search", "query_event_metrics"):
        lats = sorted(latencies_ms[tool_name])
        sizes = sorted(float(s) for s in payload_sizes[tool_name])
        count = len(lats)
        err = errors[tool_name]
        off = offloads[tool_name]
        total_calls += count
        total_errors += err
        total_offloads += off
        all_latencies.extend(lats)

        tools_summary[tool_name] = {
            "count": count,
            "errors": err,
            "p50_ms": _percentile(lats, 50),
            "p95_ms": _percentile(lats, 95),
            "p99_ms": _percentile(lats, 99),
            "mean_ms": round(statistics.mean(lats), 3) if lats else 0.0,
            "offload_count": off,
            "offload_rate": round(off / count, 4) if count else 0.0,
            "payload_bytes_p50": int(_percentile(sizes, 50)),
            "payload_bytes_p95": int(_percentile(sizes, 95)),
            "payload_bytes_max": int(max(sizes)) if sizes else 0,
        }

    all_latencies.sort()
    report: dict[str, Any] = {
        "kind": "mcp_benchmark",
        "phase": "P4",
        "protocol_version": "2026-07-28",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "database": eval_db_name,
        "warmup_calls_per_tool": 3,
        "reranker_enabled": False,
        "reranker_note": (
            "Synchronous MCP hybrid_search omits CPU ms-marco-MiniLM-L-6-v2 reranking by default "
            "to keep warm p95 within mcp_tool_timeout_sec=5.0s on CPU hardware; full reranking "
            "remains available via create_mcp_app(reranker=CrossEncoderReranker())."
        ),
        "total_calls": total_calls,
        "total_errors": total_errors,
        "overall": {
            "p50_ms": _percentile(all_latencies, 50),
            "p95_ms": _percentile(all_latencies, 95),
            "p99_ms": _percentile(all_latencies, 99),
            "offload_count": total_offloads,
            "offload_rate": round(total_offloads / total_calls, 4) if total_calls else 0.0,
        },
        "tools": tools_summary,
    }

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 200-call warm MCP latency benchmark.")
    parser.add_argument("--calls-per-tool", type=int, default=100)
    parser.add_argument(
        "--dev-dataset",
        type=Path,
        default=Path("evals/datasets/golden_v1.0.0/dev.jsonl"),
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    ts = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    out_path = args.output or Path(f"reports/mcp/latency_{ts}.json")
    report = asyncio.run(
        _run_benchmark(
            calls_per_tool=args.calls_per_tool,
            dev_path=args.dev_dataset,
            output_path=out_path,
        )
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report["total_calls"] != args.calls_per_tool * 2:
        raise RuntimeError(f"Expected {args.calls_per_tool * 2} calls, got {report['total_calls']}")
    if report["total_errors"] != 0:
        raise RuntimeError(f"Benchmark encountered {report['total_errors']} errors")
    for tool_name, stats in report["tools"].items():
        if stats["p95_ms"] >= 5000.0:
            raise RuntimeError(f"{tool_name} p95_ms={stats['p95_ms']} >= 5000ms")
    print(
        json.dumps(
            {
                "output": str(out_path),
                "total_calls": report["total_calls"],
                "total_errors": report["total_errors"],
                "tools": report["tools"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

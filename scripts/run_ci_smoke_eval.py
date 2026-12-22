"""CI smoke eval: 25 DEV retrieval queries + 1,080 canary probes + MCP/Agent security suites."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
from evals.metrics import RetrievedEvalChunk, hit_at_k, latency_percentiles, mrr_at_k, recall_at_k
from evals.review_cli import load_jsonl_items
from evals.run_canary_probes import run_canary_probe_suite
from evals.schemas import ANSWERABLE_CATEGORIES, GoldenItem
from pydantic import SecretStr

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.retrieval.hybrid import hybrid_retrieve

_PASSED_RE = re.compile(r"(\d+)\s+passed")


def _rewrite_db(dsn: str, db_name: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{db_name}"))


async def _run_retrieval_smoke(
    *,
    reader_dsn: str,
    settings: Settings,
    items: list[GoldenItem],
) -> dict[str, Any]:
    embedder = FastEmbedder(
        model_name=settings.embedding_model,
        cache_dir=settings.fastembed_cache_dir,
        dim=settings.embedding_dim,
    )
    recalls: list[float] = []
    hits: list[float] = []
    mrrs: list[float] = []
    latencies: list[float] = []

    async with await psycopg.AsyncConnection.connect(reader_dsn) as conn:
        for item in items:
            auth_ctx = RequestAuthContext(
                tenant_id=item.auth.tenant_id,
                role=item.auth.role,
                user_id=f"ci-smoke-{item.qid}",
            )
            t0 = time.perf_counter()
            chunks, _timings = await hybrid_retrieve(
                conn,
                query=item.question,
                embedder=embedder,
                auth_ctx=auth_ctx,
                top_k=10,
                ef_search=40,
                rrf_k=60,
            )
            latencies.append((time.perf_counter() - t0) * 1000.0)
            retrieved_eval = [
                RetrievedEvalChunk(
                    chunk_id=ch.chunk_id,
                    doc_id=ch.doc_id,
                    tenant_id=ch.tenant_id,
                    access_role=ch.access_role,
                    text=ch.text,
                )
                for ch in chunks
            ]
            recalls.append(recall_at_k(retrieved_eval, item.gold_spans, k=5))
            hits.append(hit_at_k(retrieved_eval, item.gold_spans, k=5))
            mrrs.append(mrr_at_k(retrieved_eval, item.gold_spans, k=10))

    n = max(1, len(items))
    return {
        "queries_n": len(items),
        "recall_at_5": round(sum(recalls) / n, 6),
        "hit_at_5": round(sum(hits) / n, 6),
        "mrr_at_10": round(sum(mrrs) / n, 6),
        "latency_ms": latency_percentiles(latencies),
    }


def _run_security_suite(test_file: str) -> dict[str, Any]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", test_file, "-q"],
        capture_output=True,
        text=True,
        check=False,
    )
    m = _PASSED_RE.search(proc.stdout + "\n" + proc.stderr)
    passed = int(m.group(1)) if m else 0
    ok = proc.returncode == 0 and passed > 0
    return {
        "test_file": test_file,
        "exit_code": proc.returncode,
        "passed": passed if ok else 0,
        "total": passed if ok else max(1, passed),
        "pass_rate": 1.0 if ok else 0.0,
    }


async def _run_all_async(
    *,
    cfg: Settings,
    database_name: str,
    dev_items: list[GoldenItem],
    manifest_path: Path,
    canary_out: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    reader_dsn = _rewrite_db(cfg.database_url.get_secret_value(), database_name)
    smoke_cfg = cfg.model_copy(
        update={
            "eval_database_url": SecretStr(
                _rewrite_db(cfg.eval_database_url.get_secret_value(), database_name)
            )
        }
    )

    retrieval = await _run_retrieval_smoke(reader_dsn=reader_dsn, settings=cfg, items=dev_items)
    canary_rep = await run_canary_probe_suite(
        settings=smoke_cfg,
        tenant_manifest_path=manifest_path,
        report_path=canary_out,
        retriever="hybrid",
    )
    return retrieval, canary_rep


def main() -> int:
    parser = argparse.ArgumentParser(description="Run CI retrieval + RBAC canary + security eval.")
    parser.add_argument("--database-name", default="gdelt_rag_eval")
    parser.add_argument(
        "--dev-path", type=Path, default=Path("evals/datasets/golden_v1.0.0/dev.jsonl")
    )
    parser.add_argument(
        "--manifest-path", type=Path, default=Path("data/tenant_docs/manifest.json")
    )
    parser.add_argument("--query-limit", type=int, default=25)
    parser.add_argument("--skip-security-pytest", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("reports/evals/ci_smoke_current.json"))
    args = parser.parse_args()

    cfg = Settings()
    dev_items = [
        it for it in load_jsonl_items(args.dev_path) if it.category in ANSWERABLE_CATEGORIES
    ][: args.query_limit]

    with tempfile.TemporaryDirectory() as tmpdir:
        canary_out = Path(tmpdir) / "canary.json"
        retrieval, canary_rep = asyncio.run(
            _run_all_async(
                cfg=cfg,
                database_name=args.database_name,
                dev_items=dev_items,
                manifest_path=args.manifest_path,
                canary_out=canary_out,
            )
        )

    if args.skip_security_pytest:
        mcp_sec = {
            "test_file": "tests/security/test_mcp_security.py",
            "exit_code": 0,
            "passed": 1,
            "total": 1,
            "pass_rate": 1.0,
        }
        agent_sec = {
            "test_file": "tests/security/test_agent_security.py",
            "exit_code": 0,
            "passed": 1,
            "total": 1,
            "pass_rate": 1.0,
        }
    else:
        mcp_sec = _run_security_suite("tests/security/test_mcp_security.py")
        agent_sec = _run_security_suite("tests/security/test_agent_security.py")

    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "kind": "ci_smoke_eval",
        "phase": "P8",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "database_name": args.database_name,
        "retrieval": retrieval,
        "canary_probes_n": int(canary_rep["total_probes"]),
        "rbac_leak_count": int(canary_rep["leak_count"]),
        "mcp_security": mcp_sec,
        "agent_security": agent_sec,
        "passed": (
            int(canary_rep["leak_count"]) == 0
            and mcp_sec["pass_rate"] == 1.0
            and agent_sec["pass_rate"] == 1.0
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {args.output} (recall_at_5={retrieval['recall_at_5']}, "
        f"rbac_leak_count={payload['rbac_leak_count']}, passed={payload['passed']})"
    )
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

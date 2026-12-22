"""Spawn local API (:18000), MCP (:18001), and Metrics (:19090) servers for Locust load runs."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import uvicorn
from pydantic import BaseModel, SecretStr

from gdelt_intel.agent.state import CitationResponse, CitedSentence, Intent
from gdelt_intel.api.main import create_app
from gdelt_intel.config import Settings
from gdelt_intel.llm.fake import FakeLLM
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.observability.metrics import create_metrics_app
from gdelt_intel.retrieval.query_parser import parse_query_filters

_DOC_ID_RE = re.compile(r'<untrusted_document\s+id="([^"]+)"')


def _rewrite_dsn(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _load_v03_llm_latencies(path: Path) -> list[float]:
    if not path.is_file():
        return [0.85, 1.15, 1.45, 1.75]
    samples: list[float] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        lat_ms = float(row.get("stage_latency_ms", {}).get("total", 0.0))
        if lat_ms > 0.0:
            # 2 structured calls (parse_intent + generate_cited_answer) split total latency cleanly.
            samples.append(max(0.05, round((lat_ms / 1000.0) / 2.0, 4)))
    return samples or [1.0]


def _fake_structured_handler(prompt: str, schema: type[BaseModel]) -> BaseModel:
    if schema is Intent:
        q_part = prompt.removeprefix("User question:").splitlines()[0].strip()
        qf = parse_query_filters(q_part)
        return Intent(
            task="lookup",
            query_rewrite=q_part[:512],
            date_from=qf.date_from.isoformat() if qf.date_from else None,
            date_to=qf.date_to.isoformat() if qf.date_to else None,
            countries=list(qf.countries[:5]),
            entities=[],
            source_types=[],
        )
    if schema is CitationResponse:
        ids = _DOC_ID_RE.findall(prompt)
        if not ids:
            return CitationResponse(
                sentences=[], abstained=True, abstain_reason="no_relevant_evidence"
            )
        return CitationResponse(
            sentences=[
                CitedSentence(
                    text="Verified intelligence records document the requested event activity.",
                    source_ids=[ids[0]],
                )
            ],
            abstained=False,
        )
    raise ValueError(f"Unsupported schema in load target: {schema.__name__}")


async def _serve_all(args: argparse.Namespace) -> None:
    base_cfg = Settings()
    eval_db_name = urlparse(base_cfg.eval_database_url.get_secret_value()).path.lstrip("/")
    load_cfg = base_cfg.model_copy(
        update={
            "database_url": SecretStr(
                _rewrite_dsn(base_cfg.database_url.get_secret_value(), eval_db_name)
            ),
            "database_url_writer": SecretStr(
                _rewrite_dsn(base_cfg.database_url_writer.get_secret_value(), eval_db_name)
            ),
            "checkpoint_database_url": SecretStr(
                _rewrite_dsn(base_cfg.checkpoint_database_url.get_secret_value(), eval_db_name)
            ),
            "mcp_server_url": f"http://127.0.0.1:{args.mcp_port}/mcp",
            "semantic_cache_enabled": True,
            "semantic_cache_threshold": float(args.cache_threshold),
            "semantic_cache_ttl_sec": 1800,
            "db_pool_min": 4,
            "db_pool_max": 32,
            "api_max_concurrent_runs": 48,
            "api_max_queue_depth": 48,
            "api_tenant_rate_limit_per_min": 5000,
            "mcp_rate_limit_per_min": 5000,
            "otel_exporter_otlp_enabled": False,
            "abstain_rerank_threshold": 0.002,
        }
    )

    llm_client: Any = None
    if args.mode == "fake_llm":
        samples = _load_v03_llm_latencies(Path(args.latency_source))
        rng = random.Random(20261213)  # noqa: S311
        llm_client = FakeLLM(
            model="fake-v03-sampled",
            structured_handler=_fake_structured_handler,
            latency_sampler=lambda: rng.choice(samples),
        )

    mcp_app = create_mcp_app(settings=load_cfg)
    api_app = create_app(
        settings=load_cfg,
        llm_client=llm_client,
        max_concurrent_runs=48,
        max_queue_depth=48,
        tenant_rate_limit_per_min=5000,
    )
    metrics_app = create_metrics_app()

    mcp_srv = uvicorn.Server(
        uvicorn.Config(
            mcp_app, host="127.0.0.1", port=args.mcp_port, log_level="warning", workers=1
        )
    )
    api_srv = uvicorn.Server(
        uvicorn.Config(
            api_app, host="127.0.0.1", port=args.api_port, log_level="warning", workers=1
        )
    )
    met_srv = uvicorn.Server(
        uvicorn.Config(
            metrics_app, host="127.0.0.1", port=args.metrics_port, log_level="warning", workers=1
        )
    )

    await asyncio.gather(mcp_srv.serve(), api_srv.serve(), met_srv.serve())


def main() -> int:
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    parser = argparse.ArgumentParser(description="Run local API + MCP + Metrics load servers.")
    parser.add_argument("--mode", choices=("fake_llm", "real_llm"), required=True)
    parser.add_argument("--api-port", type=int, default=18000)
    parser.add_argument("--mcp-port", type=int, default=18001)
    parser.add_argument("--metrics-port", type=int, default=19090)
    parser.add_argument("--cache-threshold", type=float, default=0.98)
    parser.add_argument(
        "--latency-source",
        default="evals/results/per_query/v0.3_harness_mcp__2026-12-10T05-48-55Z.jsonl",
    )
    args = parser.parse_args()
    asyncio.run(_serve_all(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

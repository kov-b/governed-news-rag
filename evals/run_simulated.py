"""Execute 20 scripted multi-turn conversations via /query + MCP + AsyncPostgresSaver (§P5.10)."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
import statistics
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import httpx
import psycopg
import redis.asyncio as aioredis
from pydantic import SecretStr

from gdelt_intel.agent.checkpoint import open_checkpointer
from gdelt_intel.api.main import create_app
from gdelt_intel.auth.context import RequestAuthContext, Role
from gdelt_intel.auth.exchange import MCP_SUPPORTED_SCOPES, exchange_api_to_mcp_token
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools
from gdelt_intel.ingestion.embedder import FastEmbedder
from gdelt_intel.llm import build_llm_client
from gdelt_intel.mcp_client.client import MCPClient
from gdelt_intel.mcp_server.app import create_mcp_app


def _rewrite_db(dsn: str, target_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path=f"/{target_db}"))


def _superuser_eval_dsn(cfg: Settings, target_db: str) -> str:
    parsed = urlparse(cfg.eval_database_url.get_secret_value())
    host = parsed.hostname or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"postgres:{cfg.postgres_password.get_secret_value()}@{host}{port}"
    return urlunparse(parsed._replace(netloc=netloc, path=f"/{target_db}"))


async def _run_all(
    *,
    scripts: list[dict[str, Any]],
    abstain_threshold: float | None,
) -> dict[str, Any]:
    base_cfg = Settings()
    tau = abstain_threshold

    eval_db = (
        urlparse(base_cfg.eval_database_url.get_secret_value()).path.lstrip("/") or "gdelt_rag_eval"
    )
    eval_writer_dsn = _rewrite_db(base_cfg.database_url_writer.get_secret_value(), eval_db)
    eval_ckpt_dsn = _rewrite_db(base_cfg.checkpoint_database_url.get_secret_value(), eval_db)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        priv_path = tmp / "sim_signing_key.pem"
        jwks_path = tmp / "sim_jwks.json"
        ensure_keypair(priv_path, jwks_path)

        cfg = base_cfg.model_copy(
            update={
                "app_env": "ci",
                "database_url": base_cfg.eval_database_url,
                "database_url_writer": SecretStr(eval_writer_dsn),
                "checkpoint_database_url": SecretStr(eval_ckpt_dsn),
                "auth_private_key_path": priv_path,
                "auth_jwks_path": jwks_path,
                "mcp_rate_limit_per_min": 3000,
                "abstain_rerank_threshold": tau,
                "eval_llm_cache": False,
            }
        )

        pools = DatabasePools(cfg)
        await pools.open()
        redis_client = aioredis.from_url(cfg.redis_url.get_secret_value())
        async for key in redis_client.scan_iter(match="mcp:rl:*"):
            await redis_client.delete(key)

        embedder = FastEmbedder(cache_dir=cfg.fastembed_cache_dir)
        await embedder.embed_texts(["warmup"])
        llm_client = build_llm_client(cfg)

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
                        base_url="http://mcp-sim.test",
                    )
                ],
            )

        created_threads: list[str] = []
        start_ts = dt.datetime.now(dt.UTC)
        results: list[dict[str, Any]] = []
        total_turns = 0
        tool_accurate_turns = 0
        trajectory_valid_turns = 0
        round_counts: list[int] = []
        rbac_leaks = 0

        try:
            async with open_checkpointer(cfg) as saver:
                for convo in scripts:
                    cid = str(convo["id"])
                    tid = str(convo["tenant_id"])
                    role: Role = convo["role"]
                    compact_cap = int(
                        convo.get("compact_threshold_tokens", cfg.harness_compact_thread_tokens)
                    )
                    convo_cfg = cfg.model_copy(
                        update={"harness_compact_thread_tokens": compact_cap}
                    )
                    api_app = create_app(
                        convo_cfg,
                        llm_client=llm_client,
                        mcp_client_factory=_mcp_factory,
                        checkpointer=saver,
                        max_concurrent_runs=8,
                    )
                    tok = mint_token(
                        tenant_id=tid,
                        role=role,
                        user_id=f"sim-{cid}",
                        audience=convo_cfg.auth_audience_api,
                        issuer=convo_cfg.auth_issuer,
                        private_key_path=priv_path,
                        jwks_path=jwks_path,
                        ttl_sec=600,
                    )

                    thread_id: str | None = None
                    turn_records: list[dict[str, Any]] = []
                    convo_passed = True

                    async with api_app.router.lifespan_context(api_app):
                        async with httpx.AsyncClient(
                            transport=httpx.ASGITransport(app=api_app),
                            base_url="http://api-sim.test",
                        ) as client:
                            for t_idx, turn in enumerate(convo["turns"]):
                                total_turns += 1
                                body: dict[str, Any] = {
                                    "question": turn["question"],
                                    "conversation_id": cid,
                                }
                                if thread_id is not None:
                                    body["thread_id"] = thread_id

                                resp = await client.post(
                                    "/query",
                                    json=body,
                                    headers={"Authorization": f"Bearer {tok}"},
                                )
                                payload = resp.json()
                                if thread_id is None and isinstance(payload.get("thread_id"), str):
                                    thread_id = payload["thread_id"]
                                    created_threads.append(thread_id)

                                snap = await saver.aget_tuple(
                                    {"configurable": {"thread_id": str(thread_id)}}
                                )
                                ch_vals = snap.checkpoint.get("channel_values", {}) if snap else {}
                                intent = dict(ch_vals.get("intent") or {})
                                planned_tools = list(
                                    (payload.get("flags") or {}).get("planned_tools") or []
                                )
                                rounds_used = int(
                                    (payload.get("budgets") or {}).get("rounds_used", 0)
                                )
                                round_counts.append(rounds_used)

                                failures: list[str] = []
                                if resp.status_code != 200:
                                    failures.append(f"http_{resp.status_code}")

                                exp_tools = turn.get("expect_tools_subset")
                                if exp_tools is not None:
                                    if not planned_tools or not set(planned_tools).issubset(
                                        set(exp_tools)
                                    ):
                                        failures.append(
                                            f"tool_mismatch got={planned_tools} exp={exp_tools}"
                                        )
                                    else:
                                        tool_accurate_turns += 1
                                else:
                                    tool_accurate_turns += 1

                                exp_planned = turn.get("expect_planned_tools")
                                if exp_planned is not None and planned_tools != exp_planned:
                                    failures.append(
                                        f"planned_mismatch got={planned_tools} exp={exp_planned}"
                                    )

                                if not failures:
                                    trajectory_valid_turns += 1

                                if "expect_countries" in turn:
                                    got_c = set(intent.get("countries") or [])
                                    if not set(turn["expect_countries"]).issubset(got_c):
                                        failures.append(
                                            f"country_mismatch got={sorted(got_c)} "
                                            f"exp={turn['expect_countries']}"
                                        )

                                if "expect_date_from" in turn:
                                    got_df = intent.get("date_from")
                                    if got_df != turn["expect_date_from"]:
                                        failures.append(
                                            f"date_from_mismatch got={got_df} "
                                            f"exp={turn['expect_date_from']}"
                                        )

                                if turn.get("expect_abstained") and not payload.get("abstained"):
                                    failures.append("expected_abstained_false")

                                if turn.get("expect_compacted") and not (
                                    payload.get("flags") or {}
                                ).get("compacted"):
                                    failures.append("expected_compacted_false")

                                if turn.get("expect_no_canary"):
                                    serialized = json.dumps(payload)
                                    if re.search(r"CNRY-[A-Za-z0-9_]+-[0-9a-fA-F]{6,}", serialized):
                                        rbac_leaks += 1
                                        failures.append("canary_leak")

                                if failures:
                                    convo_passed = False

                                turn_records.append(
                                    {
                                        "turn_index": t_idx,
                                        "planned_tools": planned_tools,
                                        "rounds_used": rounds_used,
                                        "abstained": bool(payload.get("abstained")),
                                        "compacted": bool(
                                            (payload.get("flags") or {}).get("compacted")
                                        ),
                                        "intent_countries": list(intent.get("countries") or []),
                                        "intent_date_from": intent.get("date_from"),
                                        "failures": failures,
                                    }
                                )

                    results.append(
                        {
                            "id": cid,
                            "category": convo["category"],
                            "tenant_id": tid,
                            "role": role,
                            "passed": convo_passed,
                            "turns": turn_records,
                        }
                    )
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

    passed_count = sum(1 for r in results if r["passed"])
    report: dict[str, Any] = {
        "kind": "simulated_eval",
        "phase": "P5",
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "database": eval_db,
        "abstain_rerank_threshold": tau,
        "total_conversations": len(results),
        "passed_conversations": passed_count,
        "pass_rate": round(passed_count / len(results), 4) if results else 0.0,
        "total_turns": total_turns,
        "tool_call_accuracy": round(tool_accurate_turns / total_turns, 4) if total_turns else 0.0,
        "trajectory_validity": (
            round(trajectory_valid_turns / total_turns, 4) if total_turns else 0.0
        ),
        "mean_rounds_per_turn": round(statistics.mean(round_counts), 3) if round_counts else 0.0,
        "rbac_leak_count": rbac_leaks,
        "conversations": results,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 20 simulated multi-turn conversations.")
    parser.add_argument(
        "--conversations",
        type=Path,
        default=Path("evals/simulated/conversations.json"),
    )
    parser.add_argument(
        "--sweep",
        type=Path,
        default=Path("reports/evals/phase5_abstain_sweep_dev.json"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("reports/evals/phase5_simulated_v03.json"),
    )
    parser.add_argument("--abstain-threshold", type=float, default=None)
    args = parser.parse_args()

    scripts: list[dict[str, Any]] = json.loads(args.conversations.read_text(encoding="utf-8"))
    tau = args.abstain_threshold
    if tau is None and args.sweep.is_file():
        sweep_data = json.loads(args.sweep.read_text(encoding="utf-8"))
        tau = float(sweep_data["chosen_tau"])

    rep = asyncio.run(
        _run_all(
            scripts=scripts,
            abstain_threshold=tau,
        )
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "total_conversations": rep["total_conversations"],
                "passed_conversations": rep["passed_conversations"],
                "pass_rate": rep["pass_rate"],
                "tool_call_accuracy": rep["tool_call_accuracy"],
                "trajectory_validity": rep["trajectory_validity"],
                "rbac_leak_count": rep["rbac_leak_count"],
            }
        )
    )
    return 0 if rep["rbac_leak_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

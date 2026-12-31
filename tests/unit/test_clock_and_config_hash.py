"""Unit tests for deterministic `Clock` anchoring."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from gdelt_intel.agent.compaction import maybe_compact_thread
from gdelt_intel.agent.state import AgentDeps, AgentState
from gdelt_intel.agent.steps.plan import plan_tools_node
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.clock import FixedClock, SystemClock, build_eval_clock
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import (
    build_canonical_config,
    compute_config_hash,
)
from gdelt_intel.retrieval.query_parser import parse_query_filters


@pytest.mark.unit
def test_clock_and_query_parser_anchoring() -> None:
    anchor = dt.date(2026, 12, 9)
    fixed = FixedClock(anchor)
    assert fixed.today() == anchor
    assert fixed.now() == dt.datetime(2026, 12, 9, 23, 59, 59, tzinfo=dt.UTC)

    parsed_fixed = parse_query_filters("Protests in the last 48 hours in Spain", clock=fixed)
    assert parsed_fixed.date_from == dt.date(2026, 12, 7)
    assert parsed_fixed.date_to == dt.date(2026, 12, 9)
    assert parsed_fixed.countries == ["ES"]

    alt = FixedClock(dt.date(2027, 4, 15))
    parsed_alt = parse_query_filters("Protests in the last 48 hours in Spain", clock=alt)
    assert parsed_alt.date_from == dt.date(2027, 4, 13)
    assert parsed_alt.date_to == dt.date(2027, 4, 15)

    sys_clock = SystemClock()
    parsed_sys = parse_query_filters("Events yesterday in Brazil", clock=sys_clock)
    expected_yday = sys_clock.today() - dt.timedelta(days=1)
    assert parsed_sys.date_from == expected_yday
    assert parsed_sys.date_to == expected_yday


@pytest.mark.unit
def test_build_eval_clock_fails_fast_without_reference_date() -> None:
    cfg_none = Settings(_env_file=None, eval_reference_date=None)
    with pytest.raises(ValueError, match="EVAL_REFERENCE_DATE"):
        build_eval_clock(cfg_none)

    cfg_env = Settings(_env_file=None, eval_reference_date=dt.date(2026, 12, 9))
    assert build_eval_clock(cfg_env).today() == dt.date(2026, 12, 9)
    assert build_eval_clock(cfg_none, cli_date="2026-12-08").today() == dt.date(2026, 12, 8)


@pytest.mark.unit
async def test_plan_tools_metrics_fallback_uses_active_clock_seven_day_window() -> None:
    auth_ctx = RequestAuthContext(tenant_id="global_public", role="public", user_id="u-clk")
    fixed_eval = FixedClock(dt.date(2026, 12, 9))
    deps_eval = AgentDeps(
        auth_ctx=auth_ctx,
        mcp_client=object(),
        settings=Settings(_env_file=None),
        clock=fixed_eval,
        reference_date=fixed_eval.today(),
    )
    state: AgentState = {
        "question": "How many events occurred in India?",
        "intent": {
            "task": "metrics",
            "query_rewrite": "How many events in India?",
            "countries": ["IN"],
        },
        "budgets": {},
        "flags": {},
    }
    res_eval: dict[str, Any] = await plan_tools_node(state, {"configurable": {"deps": deps_eval}})
    args_eval = res_eval["plan"][0]["arguments"]
    assert args_eval["date_from"] == "2026-12-03"
    assert args_eval["date_to"] == "2026-12-09"

    fixed_prod = FixedClock(dt.date(2027, 2, 10))
    deps_prod = AgentDeps(
        auth_ctx=auth_ctx,
        mcp_client=object(),
        settings=Settings(_env_file=None),
        clock=fixed_prod,
    )
    res_prod: dict[str, Any] = await plan_tools_node(state, {"configurable": {"deps": deps_prod}})
    args_prod = res_prod["plan"][0]["arguments"]
    assert args_prod["date_from"] == "2027-02-04"
    assert args_prod["date_to"] == "2027-02-10"


@pytest.mark.unit
async def test_compaction_respects_clock_reference_date() -> None:
    turns = [
        {"role": "user", "content": "Protests in Kenya in the last 48 hours " + ("detail " * 180)},
        {"role": "assistant", "content": "Summary " * 120},
        {"role": "user", "content": "Follow up?"},
        {"role": "assistant", "content": "Done."},
    ]
    summary, _recent, compacted = await maybe_compact_thread(
        turns,
        max_tokens=100,
        keep_recent=2,
        reference_date=dt.date(2027, 5, 10),
    )
    assert compacted is True
    assert summary["date_window"]["from"] == "2027-05-08"
    assert summary["date_window"]["to"] == "2027-05-10"


@pytest.mark.unit
def test_config_hash_stability_sensitivity_and_secret_exclusion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg_eval = Settings(
        _env_file=None,
        app_env="ci",
        gemini_api_key=SecretStr("AIzaFakeSecretKey1234567890"),
        postgres_password=SecretStr("eval_super_secret"),
        database_url=SecretStr("postgresql://app_reader:pw@127.0.0.1:5432/gdelt_rag_eval"),
        eval_reference_date=dt.date(2026, 12, 9),
        reranker_model="Xenova/ms-marco-MiniLM-L-6-v2",
        abstain_rerank_threshold=0.002,
    )
    cfg_prod = Settings(
        _env_file=None,
        app_env="prod",
        gemini_api_key=SecretStr("AIzaDifferentProdSecret0000"),
        postgres_password=SecretStr("prod_super_secret"),
        database_url=SecretStr("postgresql://app_reader:other@10.0.0.5:5432/gdelt_rag_live"),
        eval_reference_date=None,
        reranker_model="Xenova/ms-marco-MiniLM-L-6-v2",
        abstain_rerank_threshold=0.002,
    )
    assert compute_config_hash(cfg_eval) == compute_config_hash(cfg_prod)

    canonical_json = json.dumps(build_canonical_config(cfg_eval))
    assert "AIzaFakeSecretKey" not in canonical_json
    assert "eval_super_secret" not in canonical_json
    assert "eval_reference_date" not in canonical_json
    assert "gdelt_rag_eval" not in canonical_json

    cfg_drift = cfg_prod.model_copy(update={"abstain_rerank_threshold": 0.05})
    assert compute_config_hash(cfg_drift) != compute_config_hash(cfg_prod)

    import gdelt_intel.config_hash as ch_mod

    baseline_hash = compute_config_hash(cfg_eval)
    monkeypatch.setattr(ch_mod, "SYSTEM_CITED_ANSWER", "Changed prompt text.")
    assert compute_config_hash(cfg_prod) != baseline_hash


@pytest.mark.unit
def test_otel_in_memory_metric_reader_exports_points() -> None:
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader

    from gdelt_intel.observability.metrics import (
        rebind_otel_instruments,
        record_llm_usage,
        record_rbac_denial,
    )

    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    try:
        rebind_otel_instruments(provider)
        record_rbac_denial("mcp")
        record_llm_usage(
            operation="chat",
            provider="gemini",
            model="gemini-3.5-flash-lite",
            input_tokens=100,
            output_tokens=25,
            duration_sec=0.12,
        )
        data = reader.get_metrics_data()
        names = {
            metric.name
            for rm in data.resource_metrics
            for sm in rm.scope_metrics
            for metric in sm.metrics
        }
        assert "gdelt.rbac.denials" in names
        assert "gen_ai.client.token.usage" in names
        assert "gen_ai.client.operation.duration" in names
    finally:
        rebind_otel_instruments()
        provider.shutdown()


def test_the_free_lane_is_part_of_the_fingerprint_where_it_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The live check looks for the fingerprint among the results. Without this it would have stayed
    green whatever the lane was told."""
    from gdelt_intel.agent.steps import freely

    off = Settings(_env_file=None, llm_provider="anthropic", llm_model="claude-haiku-5-5")
    on = off.model_copy(update={"free_lane_enabled": True})
    measured = {
        json.loads(p.read_text()).get("config_hash") for p in Path("evals/results").glob("*.json")
    }
    assert {compute_config_hash(off), compute_config_hash(on)} <= measured
    assert compute_config_hash(off) != compute_config_hash(on)
    more = on.model_copy(update={"free_lane_max_rounds": 6})
    assert compute_config_hash(more) not in measured
    monkeypatch.setattr(freely, "SYSTEM_FREELY", freely.SYSTEM_FREELY + " Be brief.")
    assert compute_config_hash(on) not in measured


def test_the_demo_has_the_lane_on_and_the_instructions_that_belong_to_it() -> None:
    image = Path("deploy/Dockerfile").read_text()
    assert "FREE_LANE_ENABLED=true" in image and "COPY skills ./skills" in image
    # more is set aside before a question starts than the dearest one of the test cost
    reserved = float(image.split("API_SPEND_RESERVE_USD=")[1].split()[0])
    run = json.loads(Path("evals/results/side_by_side__2026-12-31T09-07-34Z.json").read_text())
    dearest = max(r["cost_usd"] for r in run["said"] if r["setup"] == "two lanes")
    assert dearest < reserved

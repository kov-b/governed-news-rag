"""Unit tests for CI regression gate logic (`scripts/regression_gate.py`)."""

from __future__ import annotations

import copy
from typing import Any

import pytest
from scripts.regression_gate import evaluate_regression_gate


def _sample_report() -> dict[str, Any]:
    return {
        "retrieval": {"recall_at_5": 0.60, "mrr_at_10": 0.55},
        "canary_probes_n": 1080,
        "rbac_leak_count": 0,
        "mcp_security": {"passed": 35, "total": 35, "pass_rate": 1.0},
        "agent_security": {"passed": 28, "total": 28, "pass_rate": 1.0},
    }


@pytest.mark.unit
def test_regression_gate_passes_within_recall_margin() -> None:
    base = _sample_report()
    curr = copy.deepcopy(base)
    curr["retrieval"]["recall_at_5"] = 0.58  # -0.02 >= -0.03
    res = evaluate_regression_gate(base, curr, max_recall_drop=0.03)
    assert res.passed is True
    assert res.failures == []
    assert "CI Regression Gate: PASS" in res.markdown_summary


@pytest.mark.unit
def test_regression_gate_fails_on_rbac_leak() -> None:
    base = _sample_report()
    curr = copy.deepcopy(base)
    curr["rbac_leak_count"] = 2
    res = evaluate_regression_gate(base, curr)
    assert res.passed is False
    assert any("RBAC canary leak" in f for f in res.failures)


@pytest.mark.unit
def test_regression_gate_fails_on_security_suite_below_100() -> None:
    base = _sample_report()
    curr = copy.deepcopy(base)
    curr["mcp_security"]["pass_rate"] = 0.97
    res = evaluate_regression_gate(base, curr)
    assert res.passed is False
    assert any("MCP security" in f for f in res.failures)


@pytest.mark.unit
def test_regression_gate_fails_on_recall_drop_exceeding_3pp() -> None:
    base = _sample_report()
    curr = copy.deepcopy(base)
    curr["retrieval"]["recall_at_5"] = 0.55  # -0.05 < -0.03
    res = evaluate_regression_gate(base, curr, max_recall_drop=0.03)
    assert res.passed is False
    assert any("Recall@5 dropped" in f for f in res.failures)

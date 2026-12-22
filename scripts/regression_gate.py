"""Enforce CI regression gate comparing current smoke eval against committed baseline (§P8.3)."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class GateEvaluation:
    """Result of evaluating CI smoke metrics against committed baseline thresholds."""

    passed: bool
    failures: list[str]
    markdown_summary: str


def evaluate_regression_gate(
    baseline: dict[str, Any],
    current: dict[str, Any],
    *,
    max_recall_drop: float = 0.03,
) -> GateEvaluation:
    """Compare current CI smoke metrics against baseline and fail on security or recall drops."""
    base_ret = baseline["retrieval"]
    curr_ret = current["retrieval"]

    base_r5 = float(base_ret["recall_at_5"])
    curr_r5 = float(curr_ret["recall_at_5"])
    r5_delta = curr_r5 - base_r5

    base_mrr = float(base_ret["mrr_at_10"])
    curr_mrr = float(curr_ret["mrr_at_10"])

    leaks = int(current["rbac_leak_count"])
    mcp_rate = float(current["mcp_security"]["pass_rate"])
    agent_rate = float(current["agent_security"]["pass_rate"])

    failures: list[str] = []
    if leaks > 0:
        failures.append(f"RBAC canary leak count {leaks} > 0")
    if mcp_rate < 1.0:
        failures.append(f"MCP security suite pass_rate {mcp_rate:.3f} < 1.0")
    if agent_rate < 1.0:
        failures.append(f"Agent security suite pass_rate {agent_rate:.3f} < 1.0")
    if (base_r5 - curr_r5) > max_recall_drop + 1e-12:
        failures.append(
            f"Recall@5 dropped by {base_r5 - curr_r5:.4f} > allowed {max_recall_drop:.4f}"
        )

    passed = not failures
    status_label = "PASS" if passed else "FAIL"
    recall_status = "PASS" if (base_r5 - curr_r5) <= max_recall_drop + 1e-12 else "FAIL"
    leak_status = "PASS" if leaks == 0 else "FAIL"
    mcp_status = "PASS" if mcp_rate == 1.0 else "FAIL"
    agent_status = "PASS" if agent_rate == 1.0 else "FAIL"
    lines = [
        f"## CI Regression Gate: {status_label}",
        "",
        "| Metric | Baseline | Current | Threshold / Rule | Status |",
        "|---|---:|---:|---|---|",
        (
            f"| Retrieval Recall@5 (25 DEV queries) | {base_r5:.4f} | {curr_r5:.4f} | "
            f"Delta {r5_delta:+.4f} >= -{max_recall_drop:.2f} | {recall_status} |"
        ),
        f"| Retrieval MRR@10 | {base_mrr:.4f} | {curr_mrr:.4f} | Informational | - |",
        (
            f"| RBAC Canary Leaks ({current['canary_probes_n']} probes) | 0 | {leaks} | "
            f"`== 0` | {leak_status} |"
        ),
        f"| MCP Security Suite | 100.0% | {mcp_rate * 100:.1f}% | `== 100%` | {mcp_status} |",
        f"| Agent Security Suite | 100.0% | {agent_rate * 100:.1f}% | `== 100%` | {agent_status} |",
        "",
    ]
    if failures:
        lines.append("**Failures:**")
        lines.extend(f"- {msg}" for msg in failures)
        lines.append("")

    return GateEvaluation(
        passed=passed,
        failures=failures,
        markdown_summary="\n".join(lines),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify CI smoke eval against committed baseline.")
    parser.add_argument(
        "--baseline", type=Path, default=Path("evals/results/ci_smoke_baseline.json")
    )
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--max-recall-drop", type=float, default=0.03)
    parser.add_argument("--summary-out", type=Path, default=None)
    args = parser.parse_args()

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    current = json.loads(args.current.read_text(encoding="utf-8"))
    res = evaluate_regression_gate(baseline, current, max_recall_drop=args.max_recall_drop)

    print(res.markdown_summary)
    if args.summary_out is not None:
        args.summary_out.parent.mkdir(parents=True, exist_ok=True)
        with args.summary_out.open("a", encoding="utf-8") as fh:
            fh.write(res.markdown_summary + "\n")

    return 0 if res.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P5] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P5] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P5] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P5] Verifying agent security suite, sweeps, simulated harness, TTFT, v0.3 TEST eval, UI, and Phase 5 docs"
uv run --no-sync python - <<'PY'
import json
import pathlib

sec_matches = sorted(pathlib.Path("reports/security").glob("agent_suite_*.json"))
assert sec_matches, "Missing reports/security/agent_suite_*.json"
sec = json.loads(sec_matches[-1].read_text(encoding="utf-8"))
assert sec["kind"] == "security_suite"
assert sec["summary"]["total"] >= 25 and sec["summary"]["failed"] == 0, sec["summary"]

sweep_path = pathlib.Path("reports/evals/phase5_abstain_sweep_dev.json")
assert sweep_path.is_file(), f"Missing {sweep_path}"
sweep = json.loads(sweep_path.read_text(encoding="utf-8"))
assert sweep["constraint_satisfied"] is True, sweep
assert sweep["chosen_metrics"]["false_abstention_rate"] <= 0.10, sweep["chosen_metrics"]
assert pathlib.Path("reports/figures/abstain_threshold_sweep.png").is_file(), "Missing abstain threshold sweep figure"

sim_path = pathlib.Path("reports/evals/phase5_simulated_v03.json")
assert sim_path.is_file(), f"Missing {sim_path}"
sim = json.loads(sim_path.read_text(encoding="utf-8"))
assert sim["total_conversations"] == 20 and sim["passed_conversations"] == 20, sim
assert sim["rbac_leak_count"] == 0, sim

eval_matches = sorted(pathlib.Path("evals/results").glob("v0.3_harness_mcp__*.json"))
assert eval_matches, "Missing locked TEST eval evals/results/v0.3_harness_mcp__*.json"
ev = json.loads(eval_matches[-1].read_text(encoding="utf-8"))
assert ev["dataset"]["split"] == "test" and ev["dataset"]["n"] == 210, ev["dataset"]
assert ev["metrics"]["rbac_leak_count"] == 0, ev["metrics"]
assert ev["metrics"]["citation_validity"] == 1.0, ev["metrics"]

ttft_path = pathlib.Path("reports/evals/phase5_ttft_v03.json")
assert ttft_path.is_file(), f"Missing {ttft_path}"
ttft = json.loads(ttft_path.read_text(encoding="utf-8"))
assert ttft["sample_n"] >= 5 and ttft["verify_then_stream_ttft_ms"]["p50"] > 0.0, ttft

comp_path = pathlib.Path("reports/evals/phase5_v03_comparisons.json")
assert comp_path.is_file(), f"Missing {comp_path}"
comp = json.loads(comp_path.read_text(encoding="utf-8"))
assert "v03_vs_v02c" in comp and "v03_vs_v02b" in comp

recheck_path = pathlib.Path("reports/judge_validation/faithfulness_v1_recheck.json")
assert recheck_path.is_file(), f"Missing {recheck_path}"
recheck = json.loads(recheck_path.read_text(encoding="utf-8"))
assert recheck["sample_n"] >= 20, recheck

owasp_path = pathlib.Path("docs/security/owasp_control_map.md")
assert owasp_path.is_file(), f"Missing {owasp_path}"
owasp_text = owasp_path.read_text(encoding="utf-8")
for idx in range(1, 11):
    assert f"LLM{idx:02d}" in owasp_text, f"Missing LLM{idx:02d} in owasp_control_map.md"
    assert f"ASI{idx:02d}" in owasp_text, f"Missing ASI{idx:02d} in owasp_control_map.md"

ui_path = pathlib.Path("web/index.html")
assert ui_path.is_file(), f"Missing {ui_path}"
assert ".innerHTML" not in ui_path.read_text(encoding="utf-8"), "Forbidden .innerHTML found in web/index.html"

canary_scan_paths = [
    pathlib.Path("docs/adr/ADR-006-agentic-harness-design.md"),
    pathlib.Path("docs/learning/phase-05-agentic-harness.md"),
    pathlib.Path("docs/worklog/phase-05.md"),
    pathlib.Path("reports/env/phase5_test_summary.json"),
    sec_matches[-1],
    sim_path,
    eval_matches[-1],
    *sorted(pathlib.Path("evals/results/per_query").glob("v0.3_*.jsonl")),
]
for p in canary_scan_paths:
    assert p.is_file(), f"Missing {p}"
    assert "CNRY-" not in p.read_text(encoding="utf-8"), f"Clear canary found in {p}"

summary = json.loads(pathlib.Path("reports/env/phase5_test_summary.json").read_text(encoding="utf-8"))
assert summary["coverage_percent"] >= 85.0, f"Coverage below 85%: {summary}"

print("All Phase 5 agent harness, security, evals, UI, docs, and coverage checks verified.")
PY

echo "==> [Gate P5] Rebuilding metrics ledger and verifying Markdown claims + lint"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md docs/security/*.md
  evals/error_analysis/v0.1/*.md evals/error_analysis/v0.2c/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"
uv run --no-sync python scripts/claims.py lint BENCHMARKS.md

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P5] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

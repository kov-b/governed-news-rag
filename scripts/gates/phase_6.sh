#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P6] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P6] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P6] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P6] Verifying cache ROC, telemetry, SLOs, load reports, fault matrix, v0.4 TEST eval, and Phase 6 docs"
uv run --no-sync python - <<'PY'
import json
import pathlib

# A6.2: Cache ROC sweep & figure
roc_matches = sorted(pathlib.Path("reports/cache").glob("threshold_sweep_*.json"))
assert roc_matches, "Missing reports/cache/threshold_sweep_*.json"
roc = json.loads(roc_matches[-1].read_text(encoding="utf-8"))
assert roc["kind"] == "cache_eval"
assert roc["constraint_satisfied"] is True and roc["chosen_metrics"]["fp"] == 0, roc["chosen_metrics"]
assert roc["chosen_threshold"] == 0.98, roc
assert pathlib.Path("reports/figures/cache_roc.png").is_file(), "Missing reports/figures/cache_roc.png"

# A6.4: Load results for both Mode A (fake_llm) and Mode B (real_llm) + plot
fake_matches = sorted(pathlib.Path("evals/results").glob("v0.4_load_fake_llm__*.json"))
real_matches = sorted(pathlib.Path("evals/results").glob("v0.4_load_real_llm__*.json"))
assert fake_matches, "Missing evals/results/v0.4_load_fake_llm__*.json"
assert real_matches, "Missing evals/results/v0.4_load_real_llm__*.json"
for lf in (fake_matches[-1], real_matches[-1]):
    ld = json.loads(lf.read_text(encoding="utf-8"))
    assert ld["kind"] == "load_test" and ld["capacity_max_users"] >= 10, ld
    assert all(st["error_rate"] == 0.0 for st in ld["steps"]), ld["steps"]
assert pathlib.Path("reports/figures/load_latency_vs_users.png").is_file(), "Missing load_latency_vs_users.png"

# A6.5: 6-scenario fault-injection matrix
scenarios = [
    "redis_down",
    "postgres_down",
    "mcp_down",
    "llm_429_timeout",
    "slow_db_timeout",
    "gdelt_404_storm",
]
fault_paths = []
for sc in scenarios:
    fp = pathlib.Path(f"reports/faults/{sc}.json")
    assert fp.is_file(), f"Missing fault report {fp}"
    fd = json.loads(fp.read_text(encoding="utf-8"))
    assert fd["kind"] == "fault_test" and fd["passed"] is True, fd
    fault_paths.append(fp)

# A6.6: Locked TEST v0.4 nocache vs cache_warm + cache quality report
nocache_matches = sorted(pathlib.Path("evals/results").glob("v0.4_nocache__*.json"))
warm_matches = sorted(pathlib.Path("evals/results").glob("v0.4_cache_warm__*.json"))
assert nocache_matches and warm_matches, "Missing v0.4 nocache / cache_warm eval results"
ev_cold = json.loads(nocache_matches[-1].read_text(encoding="utf-8"))
ev_warm = json.loads(warm_matches[-1].read_text(encoding="utf-8"))
assert ev_cold["dataset"]["split"] == "test" and ev_cold["dataset"]["n"] == 210
assert ev_warm["dataset"]["split"] == "test" and ev_warm["dataset"]["n"] == 210
assert ev_cold["metrics"]["rbac_leak_count"] == 0
assert ev_warm["metrics"]["rbac_leak_count"] == 0

cq_path = pathlib.Path("reports/evals/phase6_cache_quality.json")
assert cq_path.is_file(), f"Missing {cq_path}"
cq = json.loads(cq_path.read_text(encoding="utf-8"))
assert cq["rbac_leak_count"] == 0 and cq["identity_match_rate"] == 1.0, cq
assert cq["cache_hit_latency_ms"]["p95"] > 0.0, cq

# A6.3 / A6.7 required docs & artifacts
required_docs = [
    pathlib.Path("docs/slo.md"),
    pathlib.Path("docs/failure_mode_matrix.md"),
    pathlib.Path("docs/adr/ADR-007-semantic-cache-and-observability.md"),
    pathlib.Path("docs/learning/phase-06-cache-otel-load.md"),
    pathlib.Path("docs/worklog/phase-06.md"),
    pathlib.Path("observability/grafana_dashboard.json"),
    pathlib.Path("reports/env/phase6_test_summary.json"),
]
for d in required_docs:
    assert d.is_file(), f"Missing required Phase 6 artifact {d}"

# Zero literal canary leaks in Phase 6 reports & docs
canary_scan = [
    roc_matches[-1],
    fake_matches[-1],
    real_matches[-1],
    nocache_matches[-1],
    warm_matches[-1],
    cq_path,
    *fault_paths,
    *required_docs,
    *sorted(pathlib.Path("evals/results/per_query").glob("v0.4_*.jsonl")),
]
for p in canary_scan:
    assert "CNRY-" not in p.read_text(encoding="utf-8"), f"Clear canary found in {p}"

summary = json.loads(pathlib.Path("reports/env/phase6_test_summary.json").read_text(encoding="utf-8"))
assert summary["coverage_percent"] >= 85.0, f"Coverage below 85%: {summary}"

print("All Phase 6 cache, OTel, load, fault-matrix, v0.4 eval, docs, and coverage checks verified.")
PY

echo "==> [Gate P6] Rebuilding metrics ledger and verifying Markdown claims + lint"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md docs/slo.md docs/failure_mode_matrix.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md docs/security/*.md
  evals/error_analysis/v0.1/*.md evals/error_analysis/v0.2c/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"
uv run --no-sync python scripts/claims.py lint BENCHMARKS.md

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P6] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P9] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P9] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P9] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P9] Verifying Phase 9 timeline benchmark, freshness SLO, L3 traces, review, and docs"
uv run --no-sync python - <<'PY'
import csv
import json
import pathlib

# A9.1: Unit coverage for timeline & freshness
tl_unit = pathlib.Path("tests/unit/test_timeline_and_freshness.py")
assert tl_unit.is_file(), "Missing tests/unit/test_timeline_and_freshness.py"

# A9.2: SQL-derived timeline benchmark + single TEST result
manifest_path = pathlib.Path("evals/datasets/timeline_v1.0.0/manifest.json")
assert manifest_path.is_file(), f"Missing {manifest_path}"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
assert manifest["gold_source"] == "deterministic_sql", manifest
assert manifest["counts"]["dev"] == 10 and manifest["counts"]["test"] == 30, manifest

tl_test_files = sorted(pathlib.Path("evals/results").glob("v1.1_timeline_test__*.json"))
assert len(tl_test_files) == 1, f"Expected strictly 1 TEST result, got {len(tl_test_files)}"
tl_test = json.loads(tl_test_files[0].read_text(encoding="utf-8"))
assert tl_test["kind"] == "timeline_eval" and tl_test["dataset"]["split"] == "test", tl_test
assert tl_test["metrics"]["date_accuracy"] == 1.0
assert tl_test["metrics"]["citation_validity"] == 1.0

# A9.3: Freshness SLO report >= 48h & stale warning verified
fresh_files = sorted(pathlib.Path("reports/freshness").glob("freshness_slo_*.json"))
assert fresh_files, "Missing reports/freshness/freshness_slo_*.json"
fresh = json.loads(fresh_files[-1].read_text(encoding="utf-8"))
assert fresh["kind"] == "freshness" and fresh["window_hours"] >= 48.0, fresh
assert fresh["stale_warning_verified"] is True, fresh

# A9.4: >= 100 L3 traces coded + taxonomy v2 + measured before/after delta
traces_md = pathlib.Path("evals/error_analysis/v1.1/traces.md")
coding_csv = pathlib.Path("evals/error_analysis/v1.1/coding_sheet.csv")
tax_md = pathlib.Path("evals/error_analysis/v1.1/taxonomy_v2.md")
for p in (traces_md, coding_csv, tax_md):
    assert p.is_file(), f"Missing {p}"

with coding_csv.open(encoding="utf-8") as fh:
    coded_rows = list(csv.DictReader(fh))
assert len(coded_rows) >= 100, f"Expected >= 100 L3 traces, got {len(coded_rows)}"
assert all(r["status"] != "pending" and r["coder"] != "pending" for r in coded_rows), "Uncoded rows found"

delta_files = sorted(pathlib.Path("evals/results").glob("v1.1_fix_delta__*.json"))
assert delta_files, "Missing evals/results/v1.1_fix_delta__*.json"
delta = json.loads(delta_files[-1].read_text(encoding="utf-8"))
assert delta["kind"] == "error_analysis_delta"
assert delta["l3_truncated_subset"]["after_truncation_count"] == 0

# A9.5 / A9.6: Adversarial review, learning note, worklog, DEV-005, migration 0009, test summary
required_files = [
    pathlib.Path("db/migrations/0009_audit_chain_lock_fix.sql"),
    pathlib.Path("docs/reviews/review-2026-12-13.md"),
    pathlib.Path("docs/learning/phase-09-gdelt-timelines-freshness.md"),
    pathlib.Path("docs/worklog/phase-09.md"),
    pathlib.Path("reports/env/phase9_test_summary.json"),
]
for fpath in required_files:
    assert fpath.is_file(), f"Missing required Phase 9 artifact {fpath}"

assert "DEV-005" in pathlib.Path("docs/deviations.md").read_text(encoding="utf-8")
for p in (traces_md, coding_csv, tax_md, fresh_files[-1], tl_test_files[0], delta_files[-1]):
    assert "CNRY-" not in p.read_text(encoding="utf-8"), f"Clear canary found in {p}"

test_sum = json.loads(pathlib.Path("reports/env/phase9_test_summary.json").read_text(encoding="utf-8"))
assert test_sum["coverage_percent"] >= 85.0, f"Coverage below 85%: {test_sum}"
print("All Phase 9 timeline, freshness SLO, L3 traces, fix delta, review, and docs verified.")
PY

echo "==> [Gate P9] Rebuilding metrics ledger and verifying Markdown claims + lint"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md docs/slo.md docs/failure_mode_matrix.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md docs/runbooks/*.md docs/security/*.md
  docs/reviews/*.md evals/error_analysis/v0.1/*.md evals/error_analysis/v0.2c/*.md evals/error_analysis/v1.1/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"
uv run --no-sync python scripts/claims.py lint BENCHMARKS.md

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P9] Running gitleaks secret scan"
  gitleaks detect --source . --redact
fi

echo "==> [Gate P9] PASS"

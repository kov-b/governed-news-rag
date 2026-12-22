#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P3] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P3] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P3] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P3] Verifying Phase 3 TEST runs (v0.2a, v0.2b, v0.2c), ablations, ANN sweep, ADR-004, canary probes, and error analysis"
uv run --no-sync python - <<'PY'
import json
import pathlib

for pattern, label in (
    ("v0.2a_hybrid_rrf__*.json", "v0.2a TEST"),
    ("v0.2b_hybrid_rerank__*.json", "v0.2b TEST"),
    ("v0.2c_tuned_rag__*.json", "v0.2c TEST"),
):
    matches = sorted(pathlib.Path("evals/results").glob(pattern))
    assert matches, f"Missing {label} results JSON matching {pattern}"
    rep = json.loads(matches[-1].read_text(encoding="utf-8"))
    assert rep["dataset"]["split"] == "test", f"{label}: wrong split {rep['dataset']['split']}"
    assert rep["dataset"]["n"] == 210, f"{label}: expected n=210, got {rep['dataset']['n']}"
    assert rep["metrics"]["rbac_leak_count"] == 0, f"{label}: RBAC leak count != 0"

ab = json.loads(pathlib.Path("reports/retrieval/phase3_ablations_dev.json").read_text(encoding="utf-8"))
assert ab["kind"] == "ablation_arm"
for arm in ("A", "B", "C1", "C3", "D", "E", "F10", "F30", "F100"):
    assert arm in ab["arms"], f"Missing ablation arm {arm}"
    assert ab["arms"][arm]["metrics"]["rbac_leak_count"] == 0, f"Leak in arm {arm}"

ann = json.loads(pathlib.Path("reports/retrieval/phase3_ann_sweep.json").read_text(encoding="utf-8"))
assert ann["kind"] == "ann_sweep"
assert len(ann["points"]) == 16, f"Expected 16 HNSW sweep points, got {len(ann['points'])}"
assert pathlib.Path("reports/figures/hnsw_sweep.png").is_file(), "Missing reports/figures/hnsw_sweep.png"

comp = json.loads(pathlib.Path("reports/retrieval/phase3_comparisons.json").read_text(encoding="utf-8"))
assert comp["kind"] == "comparison_report"
assert comp["hit_at_5_transitions_v01_to_v02c"]["fail_to_pass_count"] >= 3

canary = json.loads(pathlib.Path("reports/security/phase3_canary_probes.json").read_text(encoding="utf-8"))
assert canary["total_probes"] >= 1000 and canary["leak_count"] == 0, f"Canary suite failed: {canary}"

for pq in pathlib.Path("evals/results/per_query").glob("*.jsonl"):
    assert "CNRY-" not in pq.read_text(encoding="utf-8"), f"Clear canary found in {pq}"

for p in (
    "docs/adr/ADR-004-retrieval-configuration.md",
    "reports/retrieval/phase3_tokenizer_error.json",
    "reports/retrieval/phase3_ctx_backfill.json",
    "evals/error_analysis/v0.2c/coding_sheet.csv",
    "evals/error_analysis/v0.2c/traces.md",
    "evals/error_analysis/v0.2c/taxonomy_delta.md",
    "docs/learning/phase-03-retrieval-quality.md",
):
    text = pathlib.Path(p).read_text(encoding="utf-8")
    assert "CNRY-" not in text, f"Clear canary token found in {p}"

print("All Phase 3 artifacts, RBAC invariants (0 leaks), canary suite, and comparisons verified.")
PY

echo "==> [Gate P3] Rebuilding metrics ledger and verifying Markdown claims + lint"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md
  evals/error_analysis/v0.1/*.md evals/error_analysis/v0.2c/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"
uv run --no-sync python scripts/claims.py lint BENCHMARKS.md

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P3] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

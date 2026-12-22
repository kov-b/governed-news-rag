#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P2] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P2] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P2] Running make check (privacy, ruff, mypy --strict src evals, pytest + coverage)"
make check

echo "==> [Gate P2] Verifying golden_v1.0.0 counts, disjoint splits, SHA-256, and zero clear canaries"
uv run --no-sync python - <<'PY'
import hashlib, json, pathlib

ds = pathlib.Path("evals/datasets/golden_v1.0.0")
manifest = json.loads((ds / "manifest.json").read_text(encoding="utf-8"))
dev_bytes = (ds / "dev.jsonl").read_bytes()
test_bytes = (ds / "test.jsonl").read_bytes()
assert hashlib.sha256(dev_bytes).hexdigest() == manifest["sha256"]["dev.jsonl"]
assert hashlib.sha256(test_bytes).hexdigest() == manifest["sha256"]["test.jsonl"]

dev_items = [json.loads(line) for line in dev_bytes.decode("utf-8").splitlines() if line.strip()]
test_items = [json.loads(line) for line in test_bytes.decode("utf-8").splitlines() if line.strip()]
assert len(dev_items) == 90, f"Expected 90 dev items, got {len(dev_items)}"
assert len(test_items) == 210, f"Expected 210 test items, got {len(test_items)}"

dev_docs = {gid for it in dev_items for gid in it["gold_doc_ids"]}
test_docs = {gid for it in test_items for gid in it["gold_doc_ids"]}
assert not (dev_docs & test_docs), "Disjoint split violation between dev and test gold_doc_ids"
assert "CNRY-" not in dev_bytes.decode("utf-8"), "Canary leaked in dev.jsonl"
assert "CNRY-" not in test_bytes.decode("utf-8"), "Canary leaked in test.jsonl"
print("Golden dataset v1.0.0 assertions passed (90 dev / 210 test, 0 doc overlap).")
PY

echo "==> [Gate P2] Verifying dataset review, judge validation, canary probes, and v0.1 TEST report"
uv run --no-sync python - <<'PY'
import json, pathlib

rev = json.loads(pathlib.Path("reports/dataset_review/golden_v1_review.json").read_text(encoding="utf-8"))
assert rev["reviewed_count"] >= 80, f"reviewed_count={rev['reviewed_count']} < 80"

jv = json.loads(pathlib.Path("reports/judge_validation/faithfulness_v1.json").read_text(encoding="utf-8"))
assert jv["held_out"]["n"] >= 50, f"held_out.n={jv['held_out']['n']} < 50"

sec = json.loads(pathlib.Path("reports/security/phase2_canary_probes.json").read_text(encoding="utf-8"))
assert sec["total_probes"] >= 1000 and sec["leak_count"] == 0, f"Canary suite failed: {sec}"

test_reports = sorted(pathlib.Path("evals/results").glob("v0.1_naive_dense__*.json"))
assert test_reports, "Missing v0.1 TEST results JSON"
latest_test = json.loads(test_reports[-1].read_text(encoding="utf-8"))
assert latest_test["dataset"]["split"] == "test"
assert latest_test["dataset"]["n"] == 210
assert latest_test["metrics"]["rbac_leak_count"] == 0, "RBAC leak count != 0!"

for pq in pathlib.Path("evals/results/per_query").glob("*.jsonl"):
    assert "CNRY-" not in pq.read_text(encoding="utf-8"), f"Clear canary found in {pq}"

for p in (
    "evals/error_analysis/v0.1/traces.md",
    "evals/error_analysis/v0.1/coding_sheet.csv",
    "evals/error_analysis/v0.1/taxonomy.md",
    "evals/error_analysis/v0.1/dissections.md",
):
    assert pathlib.Path(p).is_file(), f"Missing {p}"

print(f"Verified v0.1 TEST ({latest_test['run_id']}), {sec['total_probes']} canary probes (0 leaks), and error analysis.")
PY

echo "==> [Gate P2] Rebuilding metrics ledger and verifying Markdown claims"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md
  evals/error_analysis/v0.1/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P2] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

echo "==> [Gate P2] PASSED"

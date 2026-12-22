#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P7] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P7] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P7] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P7] Verifying tamper-evident audit_log hash chain via app_auditor"
PYTHONPATH=. uv run --no-sync python scripts/verify_audit_chain.py

echo "==> [Gate P7] Verifying Phase 7 governance summary, restore drill, embedding migration, runbooks, and coverage"
uv run --no-sync python - <<'PY'
import json
import pathlib

# A7.4: Cold backup/restore RTO/RPO drill
restore_matches = sorted(pathlib.Path("reports/governance").glob("restore_drill_*.json"))
assert restore_matches, "Missing reports/governance/restore_drill_*.json"
restore = json.loads(restore_matches[-1].read_text(encoding="utf-8"))
assert restore["kind"] == "governance_drill" and restore["passed"] is True, restore
assert restore["counts_match"] is True and restore["canary_leak_count"] == 0, restore
assert restore["audit_chain_intact"] is True and restore["rto_sec"] > 0.0, restore

# A7.6: Zero-downtime embedding migration rehearsal
mig_matches = sorted(pathlib.Path("reports/governance").glob("embedding_migration_*.json"))
assert mig_matches, "Missing reports/governance/embedding_migration_*.json"
mig = json.loads(mig_matches[-1].read_text(encoding="utf-8"))
assert mig["kind"] == "governance_drill" and mig["passed"] is True, mig
assert mig["cutover_and_rollback"]["dual_write_ok"] is True, mig["cutover_and_rollback"]
assert mig["cutover_and_rollback"]["cutover_v2_ok"] is True, mig["cutover_and_rollback"]
assert mig["cutover_and_rollback"]["rollback_v1_ok"] is True, mig["cutover_and_rollback"]
assert mig["shadow_v1"]["rbac_leak_count"] == 0 and mig["shadow_v2"]["rbac_leak_count"] == 0
assert mig["decision"] == "rollback_keep_v1", mig["decision"]

# A7.1 - A7.8: Consolidated governance summary
summary_path = pathlib.Path("reports/governance/v0.5_governance_summary.json")
assert summary_path.is_file(), f"Missing {summary_path}"
gov = json.loads(summary_path.read_text(encoding="utf-8"))
assert gov["passed"] is True, gov
assert gov["deletion_sla"]["checkpoint_text_leaks"] == 0, gov["deletion_sla"]
assert gov["retention"]["events_preserved"] is True, gov["retention"]
assert gov["audit_chain"]["intact"] is True and gov["audit_chain"]["hashed_rows"] >= 1, gov["audit_chain"]
assert gov["key_rotation"]["overlap_verified"] is True, gov["key_rotation"]
assert gov["key_rotation"]["retired_key_rejected"] is True, gov["key_rotation"]
assert gov["smoke_eval_25"]["rbac_leak_count"] == 0 and gov["smoke_eval_25"]["api_e2e_ok"] is True

# Required Phase 7 docs, runbooks, ADR, and test summary
required_docs = [
    pathlib.Path("docs/runbooks/deploy.md"),
    pathlib.Path("docs/runbooks/rollback.md"),
    pathlib.Path("docs/runbooks/backup_restore.md"),
    pathlib.Path("docs/runbooks/incident_response.md"),
    pathlib.Path("docs/runbooks/key_rotation.md"),
    pathlib.Path("docs/adr/ADR-008-embedding-model-migration.md"),
    pathlib.Path("docs/learning/phase-07-governance-lifecycle.md"),
    pathlib.Path("docs/worklog/phase-07.md"),
    pathlib.Path("SECURITY.md"),
    pathlib.Path("reports/env/phase7_test_summary.json"),
]
for d in required_docs:
    assert d.is_file(), f"Missing required Phase 7 artifact {d}"

security_text = pathlib.Path("SECURITY.md").read_text(encoding="utf-8")
assert "Data Inventory" in security_text, "SECURITY.md missing Data Inventory section"

# Zero literal canary strings in Phase 7 reports & docs
canary_scan = [
    restore_matches[-1],
    mig_matches[-1],
    summary_path,
    *required_docs,
]
for p in canary_scan:
    assert "CNRY-" not in p.read_text(encoding="utf-8"), f"Clear canary found in {p}"

test_sum = json.loads(pathlib.Path("reports/env/phase7_test_summary.json").read_text(encoding="utf-8"))
assert test_sum["coverage_percent"] >= 85.0, f"Coverage below 85%: {test_sum}"

print("All Phase 7 governance, restore RTO/RPO, embedding migration, runbook, and coverage checks verified.")
PY

echo "==> [Gate P7] Rebuilding metrics ledger and verifying Markdown claims + lint"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md docs/slo.md docs/failure_mode_matrix.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md docs/runbooks/*.md docs/security/*.md
  evals/error_analysis/v0.1/*.md evals/error_analysis/v0.2c/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"
uv run --no-sync python scripts/claims.py lint BENCHMARKS.md

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P7] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P8] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P8] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P8] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P8] Verifying Phase 8 container image, smoke/cold-start, Terraform, CI regression, and docs"
uv run --no-sync python - <<'PY'
import json
import pathlib

# A8.1: Hardened container image verification report
img_matches = sorted(pathlib.Path("reports/deploy").glob("image_*.json"))
assert img_matches, "Missing reports/deploy/image_*.json"
img = json.loads(img_matches[-1].read_text(encoding="utf-8"))
assert img["passed"] is True and img["non_root"] is True and img["uid"] == 10001, img
assert img["has_torch_or_cuda"] is False and img["models_baked_in"] is True, img

# Containerized smoke, AG-UI, canary, 50 warm queries, 10 cold restarts
smoke_matches = sorted(pathlib.Path("reports/deploy").glob("container_smoke_*.json"))
assert smoke_matches, "Missing reports/deploy/container_smoke_*.json"
smoke = json.loads(smoke_matches[-1].read_text(encoding="utf-8"))
assert smoke["passed"] is True, smoke
assert smoke["canary_probe"]["leak_count"] == 0, smoke["canary_probe"]
assert smoke["agui_stream"]["has_run_started"] and smoke["agui_stream"]["has_run_finished"]
assert smoke["warm_queries"]["errors"] == 0 and smoke["warm_queries"]["queries_n"] >= 50
assert smoke["cold_start"]["runs"] >= 10

# A8.2: Read-only Terraform fmt, validate, tflint, Trivy, static policy verification
tf_matches = sorted(pathlib.Path("reports/deploy").glob("terraform_validation_*.json"))
assert tf_matches, "Missing reports/deploy/terraform_validation_*.json"
tf_val = json.loads(tf_matches[-1].read_text(encoding="utf-8"))
assert tf_val["passed"] is True, tf_val
assert tf_val["checks"]["trivy_config_high_critical"]["exit_code"] == 0
sp = tf_val["checks"]["static_policy"]
assert sp["no_owner_or_editor"] and sp["no_secret_values"] and sp["no_public_mcp_invoker"]

# A8.3: Committed CI smoke baseline + deliberate regression failure proof
base_path = pathlib.Path("evals/results/ci_smoke_baseline.json")
assert base_path.is_file(), f"Missing {base_path}"
base = json.loads(base_path.read_text(encoding="utf-8"))
assert base["passed"] is True and base["rbac_leak_count"] == 0
assert base["mcp_security"]["pass_rate"] == 1.0 and base["agent_security"]["pass_rate"] == 1.0

demo_path = pathlib.Path("reports/deploy/regression_gate_demo.json")
assert demo_path.is_file(), f"Missing {demo_path}"
demo = json.loads(demo_path.read_text(encoding="utf-8"))
assert demo["conclusion"] == "failure" and demo["rbac_regression_caught"] is True
assert demo["throwaway_branch_deleted"] is True

# A8.4 / A8.7: Required workflows, IaC docs, ADR-009, DEV-004, env & test snapshots
required_files = [
    pathlib.Path("Dockerfile"),
    pathlib.Path(".dockerignore"),
    pathlib.Path("docker-compose.prod.yml"),
    pathlib.Path("scripts/container_entrypoint.sh"),
    pathlib.Path("data/ci_fixture/gdelt_smoke_fixture.json"),
    pathlib.Path(".github/workflows/ci.yml"),
    pathlib.Path(".github/workflows/nightly-eval.yml"),
    pathlib.Path(".github/workflows/deploy.yml"),
    pathlib.Path("infra/README.md"),
    pathlib.Path("infra/terraform/cloud_run.tf"),
    pathlib.Path("infra/terraform/wif.tf"),
    pathlib.Path("docs/adr/ADR-009-cloud-finops-and-aws-parity.md"),
    pathlib.Path("docs/learning/phase-08-cloud-iac-cicd.md"),
    pathlib.Path("docs/worklog/phase-08.md"),
    pathlib.Path("reports/env/phase8_env.json"),
    pathlib.Path("reports/env/phase8_test_summary.json"),
]
for fpath in required_files:
    assert fpath.is_file(), f"Missing required Phase 8 artifact {fpath}"

assert "DEV-004" in pathlib.Path("docs/deviations.md").read_text(encoding="utf-8")

# Zero literal canary leaks in Phase 8 reports, fixture & docs
canary_scan = [
    img_matches[-1],
    smoke_matches[-1],
    tf_matches[-1],
    base_path,
    demo_path,
    pathlib.Path("data/ci_fixture/gdelt_smoke_fixture.json"),
    pathlib.Path("docs/adr/ADR-009-cloud-finops-and-aws-parity.md"),
    pathlib.Path("docs/learning/phase-08-cloud-iac-cicd.md"),
    pathlib.Path("docs/worklog/phase-08.md"),
    pathlib.Path("infra/README.md"),
]
for p in canary_scan:
    assert "CNRY-" not in p.read_text(encoding="utf-8"), f"Clear canary found in {p}"

test_sum = json.loads(pathlib.Path("reports/env/phase8_test_summary.json").read_text(encoding="utf-8"))
assert test_sum["coverage_percent"] >= 85.0, f"Coverage below 85%: {test_sum}"

print("All Phase 8 container, Terraform IaC, CI regression gate, docs, and coverage checks verified.")
PY

echo "==> [Gate P8] Rebuilding metrics ledger and verifying Markdown claims + lint"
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
  echo "==> [Gate P8] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

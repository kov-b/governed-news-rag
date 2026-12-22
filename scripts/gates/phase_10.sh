#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P10] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P10] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P10] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P10] Verifying Phase 10 README, architecture PNG, BENCHMARKS, interview & resume kit, ADRs, and release gate"
uv run --no-sync python - <<'PY'
import json
import pathlib
import subprocess

required = [
    pathlib.Path("README.md"),
    pathlib.Path("BENCHMARKS.md"),
    pathlib.Path("docs/architecture.md"),
    pathlib.Path("docs/architecture.png"),
    pathlib.Path("docs/interview_defense.md"),
    pathlib.Path("docs/resume_bullets.md"),
    pathlib.Path("docs/resume_bullets_clean.md"),
    pathlib.Path("docs/release_gate.md"),
    pathlib.Path("docs/worklog/phase-10.md"),
    pathlib.Path("scripts/render_architecture_png.py"),
]
for fpath in required:
    assert fpath.is_file(), f"Missing Phase 10 deliverable: {fpath}"

# Valid PNG header check
png_bytes = pathlib.Path("docs/architecture.png").read_bytes()
assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n" and len(png_bytes) > 50_000, "Invalid architecture.png"

# Resume bullets clean copy matches stripped output and contains zero [src: tags
stripped = subprocess.check_output(
    ["uv", "run", "--no-sync", "python", "scripts/claims.py", "strip", "docs/resume_bullets.md"],
    text=True,
)
clean_actual = pathlib.Path("docs/resume_bullets_clean.md").read_text(encoding="utf-8")
assert clean_actual == stripped, "docs/resume_bullets_clean.md out of sync with claims.py strip"
assert "[src:" not in clean_actual, "Unsourced tag remnant found in docs/resume_bullets_clean.md"

# All 10 ADRs present and accepted
adr_files = sorted(pathlib.Path("docs/adr").glob("ADR-*.md"))
assert len(adr_files) >= 10, f"Expected >= 10 ADRs, got {len(adr_files)}"
for adr in adr_files:
    assert "accepted" in adr.read_text(encoding="utf-8").lower(), f"ADR not accepted: {adr}"

# Progress & Engineering log complete through Phase 10 / Entry #11
prog = pathlib.Path("docs/progress.md").read_text(encoding="utf-8")
for pnum in range(11):
    assert f"| P{pnum} |" in prog, f"Missing P{pnum} row in docs/progress.md"
assert "| P10 |" in prog and "gate passed" in prog.split("| P10 |")[1].splitlines()[0]
assert "## Entry #11" in pathlib.Path("docs/engineering_log.md").read_text(encoding="utf-8")

# Zero literal canary leaks in release docs
for p in (
    pathlib.Path("README.md"),
    pathlib.Path("docs/interview_defense.md"),
    pathlib.Path("docs/resume_bullets.md"),
    pathlib.Path("docs/resume_bullets_clean.md"),
    pathlib.Path("docs/release_gate.md"),
    pathlib.Path("docs/worklog/phase-10.md"),
):
    assert "CNRY-" not in p.read_text(encoding="utf-8"), f"Clear canary literal found in {p}"

test_sum = json.loads(pathlib.Path("reports/env/phase9_test_summary.json").read_text(encoding="utf-8"))
assert test_sum["coverage_percent"] >= 85.0
print("All Phase 10 packaging, architecture PNG, ADRs, resume strip, and release gate checks verified.")
PY

echo "==> [Gate P10] Rebuilding metrics ledger and verifying Markdown claims + lint"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(
  README.md BENCHMARKS.md SECURITY.md CHANGELOG.md
  docs/scoping.md docs/data_card.md docs/progress.md docs/deviations.md
  docs/metrics_ledger.md docs/engineering_log.md docs/slo.md docs/failure_mode_matrix.md
  docs/interview_defense.md docs/resume_bullets.md docs/release_gate.md
  docs/worklog/*.md docs/adr/*.md docs/learning/*.md docs/runbooks/*.md docs/security/*.md
  docs/reviews/*.md evals/error_analysis/v0.1/*.md evals/error_analysis/v0.2c/*.md evals/error_analysis/v1.1/*.md
)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"
uv run --no-sync python scripts/claims.py lint README.md BENCHMARKS.md docs/resume_bullets.md

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P10] Running gitleaks secret scan"
  gitleaks detect --source . --redact
fi

echo "==> [Gate P10] PASS"

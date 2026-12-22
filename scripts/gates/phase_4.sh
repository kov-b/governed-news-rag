#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P4] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P4] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P4] Running make check (privacy, ruff, ruff format, mypy --strict, pytest + >=85% cov)"
make check

echo "==> [Gate P4] Verifying MCP security suite report, tools.lock.json, 200-call latency benchmark, and Phase 4 docs"
uv run --no-sync python - <<'PY'
import json
import pathlib
from gdelt_intel.mcp_server.tools import build_tool_manifest

sec_matches = sorted(pathlib.Path("reports/security").glob("mcp_suite_*.json"))
assert sec_matches, "Missing reports/security/mcp_suite_*.json"
sec = json.loads(sec_matches[-1].read_text(encoding="utf-8"))
assert sec["kind"] == "security_suite"
assert sec["summary"]["total"] >= 30 and sec["summary"]["failed"] == 0, sec["summary"]

lock_path = pathlib.Path("config/tools.lock.json")
assert lock_path.is_file(), "Missing config/tools.lock.json"
lock_data = json.loads(lock_path.read_text(encoding="utf-8"))
live_manifest = build_tool_manifest()
assert lock_data["manifest_sha256"] == live_manifest["manifest_sha256"], (
    f"Lockfile SHA-256 mismatch: {lock_data['manifest_sha256']} != {live_manifest['manifest_sha256']}"
)
forbidden_fields = {"tenant_id", "role", "auth_ctx", "user_id"}
for tool in live_manifest["tools"]:
    props = set(tool.get("input_schema", {}).get("properties", {}).keys())
    overlap = props & forbidden_fields
    assert not overlap, f"Identity field leaked into tool schema {tool['name']}: {overlap}"

lat_matches = sorted(pathlib.Path("reports/mcp").glob("latency_*.json"))
assert lat_matches, "Missing reports/mcp/latency_*.json"
lat = json.loads(lat_matches[-1].read_text(encoding="utf-8"))
assert lat["kind"] == "mcp_benchmark"
assert lat["total_calls"] == 200 and lat["total_errors"] == 0, lat
for tname in ("hybrid_search", "query_event_metrics"):
    assert lat["tools"][tname]["p95_ms"] < 5000.0, f"{tname} p95_ms >= 5000ms"

for p in (
    "docs/adr/ADR-005-mcp-server-architecture.md",
    "docs/security/owasp_control_map.md",
    "docs/learning/phase-04-secure-mcp-server.md",
    "reports/env/phase4_test_summary.json",
):
    path_obj = pathlib.Path(p)
    assert path_obj.is_file(), f"Missing {p}"
    assert "CNRY-" not in path_obj.read_text(encoding="utf-8"), f"Clear canary found in {p}"

summary = json.loads(pathlib.Path("reports/env/phase4_test_summary.json").read_text(encoding="utf-8"))
assert summary["coverage_percent"] >= 85.0, f"Coverage below 85%: {summary}"

print("All Phase 4 MCP security, lockfile, latency, docs, and coverage checks verified.")
PY

echo "==> [Gate P4] Rebuilding metrics ledger and verifying Markdown claims + lint"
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
  echo "==> [Gate P4] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

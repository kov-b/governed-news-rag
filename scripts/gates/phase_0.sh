#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P0] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P0] Running make check (privacy, ruff, mypy --strict, pytest + coverage)"
make check

echo "==> [Gate P0] Running claims.py unit tests"
uv run pytest -q tests/unit/test_claims.py

echo "==> [Gate P0] Starting API server for live smoke check"
SMOKE_PORT=18080
UVICORN_LOG="$(mktemp)"
uv run uvicorn gdelt_intel.api.main:create_app --factory --host 127.0.0.1 --port "${SMOKE_PORT}" >"${UVICORN_LOG}" 2>&1 &
API_PID=$!

cleanup() {
  if kill -0 "${API_PID}" >/dev/null 2>&1; then
    kill "${API_PID}" >/dev/null 2>&1 || true
    wait "${API_PID}" >/dev/null 2>&1 || true
  fi
  rm -f "${UVICORN_LOG}"
}
trap cleanup EXIT

for _ in $(seq 1 30); do
  if uv run python -c "import httpx; r = httpx.get('http://127.0.0.1:${SMOKE_PORT}/health', timeout=1.0); raise SystemExit(0 if r.status_code == 200 else 1)" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

echo "==> [Gate P0] Exercising /health and /whoami and writing reports/env/phase0_smoke.json"
TOKEN="$(uv run python scripts/mint_token.py --tenant acme_corp --role analyst --user alice --aud api)"
uv run python - "${SMOKE_PORT}" "${TOKEN}" <<'PY'
import datetime as dt
import json
import pathlib
import sys
import time
import httpx

port = int(sys.argv[1])
token = sys.argv[2]
base = f"http://127.0.0.1:{port}"

t0 = time.perf_counter()
h = httpx.get(f"{base}/health", timeout=2.0)
health_ms = round((time.perf_counter() - t0) * 1000.0, 2)
assert h.status_code == 200, f"/health returned {h.status_code}: {h.text}"
assert h.json() == {"status": "ok", "dependencies": {"postgres": "ok", "redis": "ok"}}

t1 = time.perf_counter()
w_auth = httpx.get(f"{base}/whoami", headers={"Authorization": f"Bearer {token}"}, timeout=2.0)
whoami_ms = round((time.perf_counter() - t1) * 1000.0, 2)
assert w_auth.status_code == 200, f"/whoami auth returned {w_auth.status_code}: {w_auth.text}"
assert w_auth.json() == {"tenant_id": "acme_corp", "role": "analyst", "user_id": "alice"}

w_unauth = httpx.get(f"{base}/whoami", timeout=2.0)
assert w_unauth.status_code == 401, f"/whoami unauth returned {w_unauth.status_code}"

payload = {
    "schema_version": "1.0",
    "kind": "deploy_check",
    "phase": "P0",
    "created_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "health_status_code": h.status_code,
    "whoami_auth_status_code": w_auth.status_code,
    "whoami_unauth_status_code": w_unauth.status_code,
    "health_latency_ms": health_ms,
    "whoami_latency_ms": whoami_ms,
    "passed": True,
}
out = pathlib.Path("reports/env/phase0_smoke.json")
if out.exists():
    out = pathlib.Path("/tmp/phase0_smoke_latest.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {out} (health={h.status_code}, whoami_auth={w_auth.status_code}, whoami_unauth={w_unauth.status_code})")
PY

echo "==> [Gate P0] Rebuilding metrics ledger and verifying Markdown claims"
uv run python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(docs/worklog/*.md docs/scoping.md docs/metrics_ledger.md docs/engineering_log.md docs/adr/*.md docs/learning/*.md)
uv run python scripts/claims.py verify "${MD_FILES[@]}"

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P0] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

echo "==> [Gate P0] PASSED"

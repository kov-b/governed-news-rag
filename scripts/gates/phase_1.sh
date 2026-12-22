#!/usr/bin/env bash
set -euo pipefail

export PATH="/Applications/Docker.app/Contents/Resources/bin:${PATH}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

echo "==> [Gate P1] Ensuring local Postgres and Redis containers are healthy"
docker compose up -d --wait

echo "==> [Gate P1] Applying SQL migrations idempotently to live and eval DBs"
uv run --no-sync python -m gdelt_intel.db.migrate --target both

echo "==> [Gate P1] Running make check (privacy, ruff, mypy --strict, pytest + coverage)"
make check

echo "==> [Gate P1] Verifying EXPLAIN summary assertions"
uv run --no-sync python - <<'PY'
import json, pathlib
p = pathlib.Path("reports/explain/phase1_explain_summary.json")
assert p.is_file(), "Missing reports/explain/phase1_explain_summary.json"
data = json.loads(p.read_text(encoding="utf-8"))["plans"]
assert data["vector_iterative_ef40"]["uses_hnsw_index"] is True
assert data["vector_iterative_ef40"]["rows_returned"] == 20
assert data["vector_iterative_ef100"]["rows_returned"] == 20
assert (
    data["vector_iterative_ef100"]["uses_hnsw_index"] is True
    or data["vector_iterative_ef100_forced"]["uses_hnsw_index"] is True
)
assert (
    data["fts_gin"]["uses_gin_index"] is True
    or (data["fts_gin_bypassrls"]["uses_gin_index"] is True and bool(data["fts_gin"].get("rls_barrier_note")))
)
print("EXPLAIN summary assertions passed.")
PY

echo "==> [Gate P1] Verifying frozen snapshot manifest & eval DB parity"
uv run --no-sync python - <<'PY'
import json, pathlib
import psycopg
from gdelt_intel.config import Settings
manifests = sorted(pathlib.Path("data/snapshots").glob("*.manifest.json"))
assert manifests, "No committed snapshot manifest found under data/snapshots/"
manifest = json.loads(manifests[-1].read_text(encoding="utf-8"))
eval_maint = Settings().database_url_maint.get_secret_value().rsplit("/", 1)[0] + "/gdelt_rag_eval"
with psycopg.connect(eval_maint) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM documents WHERE deleted_at IS NULL")
        doc_count = cur.fetchone()[0]
        assert doc_count == manifest["table_counts"]["documents"], (
            f"Eval DB documents {doc_count} != manifest {manifest['table_counts']['documents']}"
        )
print(f"Snapshot parity verified for {manifest['snapshot_id']} ({doc_count} docs).")
PY

echo "==> [Gate P1] Rebuilding metrics ledger and verifying Markdown claims"
uv run --no-sync python scripts/build_ledger.py
shopt -s nullglob
MD_FILES=(README.md SECURITY.md CHANGELOG.md docs/scoping.md docs/data_card.md docs/progress.md docs/metrics_ledger.md docs/engineering_log.md docs/worklog/*.md docs/adr/*.md docs/learning/*.md)
uv run --no-sync python scripts/claims.py verify "${MD_FILES[@]}"

if command -v gitleaks >/dev/null 2>&1; then
  echo "==> [Gate P1] Running gitleaks scan"
  gitleaks detect --source . --no-banner
fi

echo "==> [Gate P1] PASSED"

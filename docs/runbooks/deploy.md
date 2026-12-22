# Deployment Runbook — `gdelt-intel-rag`

## 1. Local Docker Compose Deployment (Phases 0–7)

1. **Start infrastructure services (`postgres`, `redis`, optional `--profile observability`):**
   ```bash
   docker compose up -d --wait
   ```
2. **Initialize PostgreSQL least-privilege roles (fresh instance only):**
   ```bash
   bash db/init_db.sh
   ```
3. **Apply idempotent SQL migrations (`0001` through latest) cleanly to live & eval DBs:**
   ```bash
   uv run python -m gdelt_intel.db.migrate --target both
   ```
4. **Verify static checks, unit + integration + security tests (`>= 85%` coverage):**
   ```bash
   make check
   ```
5. **Start Stateless MCP Tool Server (`port 8001`) and API Gateway (`port 8000`):**
   ```bash
   uv run uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app --factory --host 127.0.0.1 --port 8001
   uv run uvicorn gdelt_intel.api.main:app --host 127.0.0.1 --port 8000
   ```
6. **Post-deploy smoke verification:**
   - `GET http://127.0.0.1:8000/health` returns `200` (`postgres: ok`, `redis: ok`).
   - `GET http://127.0.0.1:8001/health` returns `200` (`stateless: true`).
   - Run `PYTHONPATH=. uv run python scripts/verify_audit_chain.py` confirming `intact: true`.

## 2. Cloud Deployment (Phase 8 Cloud Run + Terraform + WIF)

Full infrastructure provisioning and FinOps instructions live in [`infra/README.md`](../../infra/README.md).

### Initial Provisioning (`infra/terraform/`)
1. Run one-time GCS backend & API bootstrap (`infra/terraform/bootstrap/`), build/push initial container image (`gdelt-intel-rag`), and apply `infra/terraform/` cleanly (`terraform plan` -> `terraform apply`).
2. Populate Secret Manager versions out-of-band with `gcloud secrets versions add` (`gdelt-intel-database-url-*`, `gdelt-intel-redis-url`, `gdelt-intel-gemini-api-key`, `gdelt-intel-jwt-private-key`, `gdelt-intel-jwt-jwks`) — **never** commit secret values to Git or Terraform state.
3. Run schema migrations and seed ingestion jobs:
   ```bash
   gcloud run jobs execute gdelt-intel-migrate --region=us-central1 --wait
   gcloud run jobs execute gdelt-intel-ingest --region=us-central1 --wait
   ```

### Continuous Canary Rollout (`.github/workflows/deploy.yml`)
1. Triggered on release tags `v*` (or `workflow_dispatch`) using keyless **Workload Identity Federation** (`WIF_PROVIDER` + `WIF_SERVICE_ACCOUNT`) — zero long-lived JSON keys.
2. Builds & pushes immutable tag to Artifact Registry, runs `gdelt-intel-migrate`, updates `gdelt-intel-ingest` & `gdelt-intel-mcp` (internal-only ingress), and deploys `gdelt-intel-api` with `--no-traffic --tag canary`.
3. Runs `scripts/cloud_smoke.py --api-url <CANARY_URL> --mcp-url <MCP_URL> --expect-mcp-blocked` (verifies `/health`, 4 identities `/whoami` + `/query`, AG-UI `/stream`, 0 canary leaks, and private MCP `403`/`404` rejection).
4. Shifts traffic progressively `10%` (`--to-revisions=<NEW>=10,<PREV>=90`, 30s soak) -> `100%` (`--to-latest`).

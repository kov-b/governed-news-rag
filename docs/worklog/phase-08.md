# Worklog — Phase 8: Cloud Deployment, IaC & CI/CD Regression Gate (`v1.0.0`)

- **Branch:** `phase-8-cloud-iac-cicd` (`pyproject.toml` bumped `0.5.0 -> 1.0.0`)
- **Key Deliverables:**
  - Added `MCP_USE_GOOGLE_ID_TOKEN` + `X-Serverless-Authorization` metadata ID-token fetch/caching in `MCPClient`, with unit tests in `tests/unit/test_cloud_runtime.py`.
  - Built hardened non-root multi-stage `Dockerfile` (`UID 10001`, baked ONNX models, `scripts/container_entrypoint.sh`, `.dockerignore`, `docker-compose.prod.yml`) and recorded `reports/deploy/image_20261213T074352Z.json`.
  - Authored `scripts/cloud_smoke.py` and executed full containerized smoke (`4` identities, `0` canary leaks, AG-UI SSE, `50` warm DEV queries, `10` container cold restarts) -> `reports/deploy/container_smoke_20261213T074805Z.json`.
  - Authored full GCP Terraform IaC (`infra/terraform/`, `bootstrap/`, `infra/README.md`) and validated `fmt`, `validate`, `tflint`, and `trivy config` read-only (`reports/deploy/terraform_validation_20261213T074759Z.json`, zero live `apply`/`destroy` per `DEV-004`).
  - Built committed CI fixture (`data/ci_fixture/gdelt_smoke_fixture.json`), `scripts/build_ci_fixture.py`, `scripts/load_ci_fixture.py`, `scripts/run_ci_smoke_eval.py`, `scripts/regression_gate.py`, `evals/results/ci_smoke_baseline.json`, `.github/workflows/{ci,nightly-eval,deploy}.yml`, and `tests/unit/test_regression_gate.py`.
  - Proved regression blocking on throwaway branch `demo/regression-gate-proof` (`reports/deploy/regression_gate_demo.json`, run `49085751125`), deleted branch locally & remotely, documented `DEV-004`, `ADR-009`, `BENCHMARKS.md §13`, `CHANGELOG.md`, `docs/progress.md`, `docs/engineering_log.md` (`#09`), and passed Gate P8 (`scripts/gates/phase_8.sh`).

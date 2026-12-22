# Phase 0 Worklog — Scoping, Foundation & Evidence System

### Step 0.1 — Contract and docs skeleton · 2026-12-09 02:53 UTC · commit f785044
- **Why:** Establish the engineering, security, and evidence contract (`AGENTS.md`, workflows, templates), privacy guardrails, and the remote repository before any application code or metrics exist (§P0.1).
- **What I did:**
  - Extracted the starter kit (`AGENTS.md`, `.env.example`, `.agents/workflows/*.md`, `docs/templates/*.md`, `docs/progress.md`, `docs/PROJECT_SPEC.md`) into the repository root and verified parity with `docs/PROJECT_SPEC.md` Part 2.
  - Created `CLAUDE.md -> AGENTS.md` symlink, `.gitignore`, `.pre-commit-config.yaml`, `scripts/privacy_check.py`, `CHANGELOG.md`, `docs/engineering_log.md`, `docs/debug_journal.md`, `docs/deviations.md`, `evals/results/README.md`, and directory placeholders.
  - Initialized Git (`main`) with a no-reply commit address, verified zero privacy violations via `scripts/privacy_check.py`, created the public GitHub repo, pushed `main`, and branched `phase-0-foundation`.
- **Inputs:** `gdelt-intel-rag-starter-kit.zip` (20 files extracted; `KIT_README.md` omitted per `§S9`), `docs/PROJECT_SPEC.md` Part 2 (`§B1–§B5`).
- **Outputs:** `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `.pre-commit-config.yaml`, `scripts/privacy_check.py`, `.agents/workflows/*.md`, `docs/templates/*.md`, `docs/progress.md`, `docs/engineering_log.md`, `docs/debug_journal.md`, `docs/deviations.md`, `CHANGELOG.md`, `evals/results/README.md`, the public GitHub repository.
- **Results:** `scripts/privacy_check.py` passed (`34` candidate files scanned, `0` violations).
- **How much / how fast:** Initial bootstrap commit `f785044` (`34` files, `3,297` insertions).
- **Difficulties:** none.
- **Decisions:** Added `scripts/privacy_check.py` as a local pre-commit check and CI gate (ahead of Step 0.7) to guarantee zero personal identifiers or personal emails enter git history or GitHub.
- **Next:** Draft `docs/scoping.md`, `docs/architecture.md`, `SECURITY.md`, `ADR-000`, and `ADR-001` in Step 0.2.

### Step 0.2 — Scoping and architecture drafts · 2026-12-09 02:56 UTC · commit pending
- **Why:** Establish product scope, persona, trust boundaries, security invariant placeholders, and initial ADRs prior to writing application code (§P0.2).
- **What I did:**
  - Created `docs/scoping.md` (persona, 5 core use cases, non-goals, risks, launch criteria, and `claims:ignore`-wrapped `§M2` target hypotheses marked `HUMAN: confirm`).
  - Created `docs/architecture.md` with Mermaid context and container diagrams, trust boundaries TB1–TB4, and the MCP / AG-UI / A2A protocol boundary table.
  - Created `SECURITY.md` stub mapping invariants `S1`–`S13` with `test: pending` placeholders.
  - Created `docs/adr/ADR-000-record-architecture-decisions.md` and `docs/adr/ADR-001-stack-baseline.md` (to be enriched with pinned versions in Step 0.8).
- **Inputs:** `docs/PROJECT_SPEC.md` (`§S1`, `§S2`, `§S4`, `§S8`, `§M2`).
- **Outputs:** `docs/scoping.md`, `docs/architecture.md`, `SECURITY.md`, `docs/adr/ADR-000-record-architecture-decisions.md`, `docs/adr/ADR-001-stack-baseline.md`.
- **Results:** `scripts/privacy_check.py` passed; no numeric measurement claims added yet (`§M2` targets marked inside `claims:ignore`).
- **How much / how fast:** 5 documentation artifacts created cleanly.
- **Difficulties:** none.
- **Decisions:** Marked both `ADR-000` and `ADR-001` as `proposed` per `.agents/workflows/adr.md` so the human reviewer promotes them to `accepted`.
- **Next:** Configure the Python 3.12 `uv` project, `pyproject.toml`, and `Makefile` in Step 0.3.

### Step 0.3 — Python project · 2026-12-09 03:00 UTC · commit pending
- **Why:** Set up the `uv`-managed Python 3.12 package layout (`src/gdelt_intel/`), strict linting/typing gates (`ruff` + `mypy --strict`), pytest markers, and `Makefile` (§P0.3).
- **What I did:**
  - Created `.python-version` (`3.12`), `pyproject.toml` (only Phase 0 dependencies + dev tools), `README.md` stub (required by hatchling build metadata), `src/gdelt_intel/__init__.py`, `src/gdelt_intel/py.typed`, and `Makefile`.
  - Ran `uv sync` to resolve and lock dependencies into `uv.lock`.
  - Verified `scripts/privacy_check.py`, `ruff check`, `ruff format --check`, and `mypy --strict src`.
- **Inputs:** Python 3.12.4, `uv 0.13.1`, Phase 0 dependency list from `§P0.3`.
- **Outputs:** `.python-version`, `pyproject.toml`, `uv.lock`, `README.md`, `Makefile`, `src/gdelt_intel/__init__.py`, `src/gdelt_intel/py.typed`.
- **Results:** `ruff check`, `ruff format --check`, `mypy --strict src` (`1` source file), and `scripts/privacy_check.py` (`46` candidate files) all passed.
- **How much / how fast:** `51` resolved packages (`49` installed into `.venv`).
- **Difficulties:** `hatchling` build metadata required `README.md` to exist; added a minimal Phase 0 `README.md` stub (with zero untagged metrics) and re-ran `uv sync` cleanly.
- **Decisions:** Added `/Applications/Docker.app/Contents/Resources/bin` to `PATH` inside `Makefile` so `docker compose` works reliably across macOS shells.
- **Next:** Configure local PostgreSQL + pgvector and Redis containers, roles, and idle RAM measurement in Step 0.4.

### Step 0.4 — Local infrastructure · 2026-12-09 03:02 UTC · commit pending
- **Why:** Provision local PostgreSQL 18 + pgvector and Redis 7 containers with least-privilege roles and separate live/eval databases (§P0.4).
- **What I did:**
  - Inspected `pgvector/pgvector:pg18` (`PGDATA=/var/lib/postgresql/18/docker`, volume `/var/lib/postgresql`) and `redis:7-alpine`.
  - Created `db/roles.sql` and `db/init_db.sh` defining `app_owner`, `app_writer`, `app_reader`, `app_checkpoint`, `app_auditor` (`NOBYPASSRLS`) and `app_maint` (`BYPASSRLS` for offline scripts only), creating `gdelt_rag_live` and `gdelt_rag_eval` with `vector` extension.
  - Created `docker-compose.yml` (`shm_size: 256mb`, `mem_limit: 1g` for Postgres; `maxmemory 128mb` + `allkeys-lru` for Redis) and `scripts/record_container_stats.py`.
  - Brought up containers (`docker compose up -d --wait`) and recorded idle memory stats.
- **Inputs:** `pgvector/pgvector:pg18` (`sha256:63e9cea029fb`), `redis:7-alpine` (`sha256:7f7d30b7fdd0`), `.env` (copied locally from `.env.example`, gitignored).
- **Outputs:** `docker-compose.yml`, `db/roles.sql`, `db/init_db.sh`, `scripts/record_container_stats.py`, `reports/env/phase0_container_stats.json`.
- **Results:** Both containers healthy; `6` `app_*` roles verified (`app_reader` has `rolsuper=f`, `rolbypassrls=f`); Postgres idle RAM 30.12 <!--[src:reports/env/phase0_container_stats.json#containers[0].mem_mib]--> MiB, Redis idle RAM 9.76 <!--[src:reports/env/phase0_container_stats.json#containers[1].mem_mib]--> MiB.
- **How much / how fast:** Combined idle RAM 39.88 <!--[src:reports/env/phase0_container_stats.json#total_idle_ram_mib]--> MiB (`6.2` s container startup wait).
- **Difficulties:** Avoided two PostgreSQL 18 init pitfalls: (1) mounted volume at `/var/lib/postgresql` rather than `/var/lib/postgresql/data` per `pg18` image layout; (2) used `psql` `\gexec` outside `$$` blocks so `:'password'` variables interpolate safely.
- **Decisions:** Used `pgvector/pgvector:pg18` directly (no `pg17` fallback needed on `arm64`); mounted `db/init_db.sh` as `/docker-entrypoint-initdb.d/01-roles.sh` with `db/roles.sql` at `/opt/db/roles.sql` so Docker entrypoint does not execute `roles.sql` twice.
- **Next:** Implement `config.py`, `auth/context.py`, `auth/tokens.py`, `db/pool.py`, `api/main.py`, and Phase 0 unit/security/integration tests in Step 0.5.

### Step 0.5 — Configuration, identity and API skeleton · 2026-12-09 03:11 UTC · commit pending
- **Why:** Implement typed configuration, out-of-band ES256 JWT authentication, least-privilege async DB pools, and the `/health` and `/whoami` endpoints (§P0.5, Invariants `S1`, `S3`, `S11`).
- **What I did:**
  - Implemented `src/gdelt_intel/config.py` (`Settings` with `SecretStr`, URL/threshold/pool bounds, and empty-string coercion for optional `.env.example` fields).
  - Implemented `src/gdelt_intel/logging.py` (`structlog` JSON logging with `trace_id` injection and sensitive-field redaction).
  - Implemented `src/gdelt_intel/auth/context.py` (`RequestAuthContext`, `allowed_roles`, `visibility_params`) and `src/gdelt_intel/auth/tokens.py` (`ensure_keypair`, `mint_token`, `TokenVerifier` rejecting `alg=none`, HS256 key confusion, wrong `iss`/`aud`, bad signatures, future `nbf`, expired tokens, and missing/invalid claims), plus `scripts/mint_token.py`.
  - Implemented `src/gdelt_intel/db/pool.py` (`DatabasePools` with lifespan-managed reader/writer `AsyncConnectionPool`s and `statement_timeout`) and `src/gdelt_intel/api/main.py` (`GET /health` with 1 s dependency timeouts, `GET /whoami`).
  - Added 18 unit, security, and integration tests (`test_config.py`, `test_auth_context.py`, `test_logging.py`, `test_auth_tokens.py`, `test_health_and_roles.py`) and updated `SECURITY.md`.
- **Inputs:** `.env.example`, `.env`, local Postgres (`gdelt_rag_live`, `gdelt_rag_eval`) and Redis containers.
- **Outputs:** `src/gdelt_intel/{config,logging}.py`, `src/gdelt_intel/auth/{__init__,context,tokens}.py`, `src/gdelt_intel/db/{__init__,pool}.py`, `src/gdelt_intel/api/{__init__,main}.py`, `scripts/mint_token.py`, 5 test modules, `SECURITY.md`.
- **Results:** `make check` passed: `18` tests passed (`94.02%` line+branch coverage on `src/gdelt_intel`), `mypy --strict src` clean (`10` files), `ruff check` and `ruff format --check` clean, `scripts/privacy_check.py` passed (`65` files).
- **How much / how fast:** Full `make check` suite completed in `1.04` s for `18` tests. (Unit/integration details will be cited from JSON reports after Steps 0.7–0.8.)
- **Difficulties:** (1) `structlog.get_logger(logger=...)` collided with `wrap_logger`'s positional `logger` parameter — fixed to `component=name`; (2) `pyjwt` rejected JWK-shaped bytes passed to `jwt.encode(..., algorithm="HS256")`, so the HS256 key-confusion test constructs the raw HMAC-SHA256 JWT header/payload/signature directly to verify `TokenVerifier` rejects it; (3) removed deprecated `ORJSONResponse` default class in FastAPI `0.166.0`.
- **Decisions:** Used an unreachable localhost port (`redis://127.0.0.1:6399/0`) in `test_health_returns_503_when_redis_unreachable` inside a real `create_app()` lifespan so `/health` 503 degradation runs identically locally and in GitHub Actions service containers without stopping shared containers.
- **Next:** Implement `scripts/claims.py`, `scripts/build_ledger.py`, and ≥ 20 tests in Step 0.6.

### Step 0.6 — Evidence tooling · 2026-12-09 03:18 UTC · commit pending
- **Why:** Enforce machine-verified zero-fabrication rules on all numeric claims and auto-generate `docs/metrics_ledger.md` from committed JSON artifacts (§P0.6, `docs/templates/claims_syntax.md`).
- **What I did:**
  - Implemented `scripts/claims.py` (`verify`, `lint`, `strip`) supporting JSON path traversal (`a.b[i]`), subtraction (`-`), ratios (`/`), relative changes (`rel()`), `ROUND_HALF_UP` rounding, sign matching, code/ignore masking, and confidence-phrase exemptions.
  - Implemented `scripts/build_ledger.py` to scan `evals/results/*.json` and `reports/**/*.json` and emit `docs/metrics_ledger.md` with verified `[src:...]` tags.
  - Added `tests/fixtures/sample_results.json` and `tests/unit/test_claims.py` (21 unit test cases covering all claim forms, errors, masking, lint, strip, and ledger generation).
  - Removed inline backticks around `[src:...]` numbers in Step Note 0.4 so `claims.py verify` checks them directly.
- **Inputs:** `docs/templates/claims_syntax.md`, `tests/fixtures/sample_results.json`, `reports/env/phase0_container_stats.json`.
- **Outputs:** `scripts/claims.py`, `scripts/build_ledger.py`, `docs/metrics_ledger.md`, `tests/fixtures/sample_results.json`, `tests/unit/test_claims.py`.
- **Results:** `claims.py verify` passed on `docs/worklog/phase-00.md`, `docs/scoping.md`, and `docs/metrics_ledger.md`; `make check` passed (`39` total tests, `21` claims/ledger unit tests, `94.02%` coverage on `src/gdelt_intel`, `mypy --strict` clean, `ruff` clean).
- **How much / how fast:** `39` tests executed in `1.08` s.
- **Difficulties:** Initial `[src:...]` regex `[^\]]+` terminated early on list-index brackets such as `containers[0].mem_mib`; updated `CLAIM_RE`, `SRC_TAG_RE`, and `strip_file` to `(?:[^\[\]]|\[\d+\])+` so indexed paths verify and strip cleanly.
- **Decisions:** Exempted `"95% CI"`, `"95% upper bound"`, and `"95% confidence"` inside `claims.py lint` per `docs/templates/claims_syntax.md`.
- **Next:** Configure SHA-pinned GitHub Actions CI (`.github/workflows/ci.yml`) and `scripts/gates/phase_0.sh` in Step 0.7.

### Step 0.7 — CI workflow and Phase 0 gate · 2026-12-09 03:21 UTC · commit pending
- **Why:** Automate continuous verification with SHA-pinned GitHub Actions (Postgres + Redis service containers, privacy guard, lint, strict mypy, tests, claims check, gitleaks, pip-audit) and implement `scripts/gates/phase_0.sh` (§P0.7).
- **What I did:**
  - Resolved full 40-character commit SHAs for `actions/checkout`, `astral-sh/setup-uv`, and `gitleaks/gitleaks-action` and authored `.github/workflows/ci.yml`.
  - Implemented `scripts/gates/phase_0.sh` to validate container health, run `make check`, run `test_claims.py`, launch `uvicorn` on port `18080`, exercise `/health` and `/whoami` (authorized and unauthorized), save `reports/env/phase0_smoke.json`, rebuild `docs/metrics_ledger.md`, verify claims, and run `gitleaks`.
  - Ran `make gate P=0` and `pip-audit` locally.
- **Inputs:** `.github/workflows/ci.yml`, `scripts/gates/phase_0.sh`, `db/init_db.sh`.
- **Outputs:** `.github/workflows/ci.yml`, `scripts/gates/phase_0.sh`, `reports/env/phase0_smoke.json`, updated `docs/metrics_ledger.md`.
- **Results:** `make gate P=0` passed (`39` tests, `94.02%` coverage); live smoke `/health` returned 200 <!--[src:reports/env/phase0_smoke.json#health_status_code]--> in 27.03 ms <!--[src:reports/env/phase0_smoke.json#health_latency_ms]-->, `/whoami` with valid ES256 token returned 200 <!--[src:reports/env/phase0_smoke.json#whoami_auth_status_code]--> in 34.88 ms <!--[src:reports/env/phase0_smoke.json#whoami_latency_ms]-->, `/whoami` without token returned 401 <!--[src:reports/env/phase0_smoke.json#whoami_unauth_status_code]-->; `gitleaks` (`0` leaks across `7` commits) and `pip-audit` (`0` vulnerabilities) passed.
- **How much / how fast:** `39` tests completed in `1.09` s; live smoke `/health` + `/whoami` completed under `35` ms each.
- **Difficulties:** none.
- **Decisions:** Used `gitleaks/gitleaks-action` pinned by commit SHA and `uv run --with pip-audit pip-audit` in CI rather than adding security scanners as runtime dependencies.
- **Next:** Capture the environment snapshot (`reports/env/phase0_env.json`), update `ADR-001`, and complete the Phase 0 gate & Engineering Log / Learning Note in Step 0.8.

### Step 0.8 — Environment snapshot and ADR-001 citations · 2026-12-09 03:26 UTC · commit pending
- **Why:** Record exact resolved package pins, container image digests, host environment metadata, and test/coverage summary JSONs, and cite them inside `ADR-001` (§P0.8).
- **What I did:**
  - Implemented `scripts/env_snapshot.py` and `scripts/record_test_summary.py`, generating `reports/env/phase0_env.json` and `reports/env/phase0_test_summary.json` with zero personal paths or usernames.
  - Updated `docs/adr/ADR-001-stack-baseline.md` with verified `[src:...]` citations pointing to `phase0_env.json`, `phase0_container_stats.json`, and `phase0_smoke.json`.
  - Fixed `tests/unit/test_config.py` to clear `APP_ENV` from the environment before checking defaults so CI (`APP_ENV=ci`) passes identically to local runs.
  - Updated `scripts/gates/phase_0.sh` so re-runs do not overwrite the committed `reports/env/phase0_smoke.json` artifact.
- **Inputs:** `uv.lock`, Docker images `pgvector/pgvector:pg18` and `redis:7-alpine`, `pytest` coverage report.
- **Outputs:** `scripts/env_snapshot.py`, `scripts/record_test_summary.py`, `reports/env/phase0_env.json`, `reports/env/phase0_test_summary.json`, updated `docs/adr/ADR-001-stack-baseline.md`, updated `docs/metrics_ledger.md`.
- **Results:** 51 <!--[src:reports/env/phase0_env.json#resolved_package_count]--> packages resolved (8.0 <!--[src:reports/env/phase0_env.json#ram_gb]--> GB host RAM); 39 <!--[src:reports/env/phase0_test_summary.json#tests_passed]--> tests passed with 94.02% <!--[src:reports/env/phase0_test_summary.json#coverage_ratio]--> coverage; `make gate P=0` passed.
- **How much / how fast:** Full test suite passed in under `1` s; `pgvector/pgvector:pg18` image is 715.67 <!--[src:reports/env/phase0_env.json#docker_images[0].size_mb]--> MB and `redis:7-alpine` is 58.77 <!--[src:reports/env/phase0_env.json#docker_images[1].size_mb]--> MB.
- **Difficulties:** First GitHub Actions CI run (`48218945605`) failed on `test_settings_loads_defaults_and_parses_tools` because the workflow sets `APP_ENV=ci`; fixed via `monkeypatch.delenv("APP_ENV", raising=False)` in the unit test.
- **Decisions:** Kept `phase0_smoke.json` immutable on subsequent `make gate P=0` runs by writing live re-verification output to `/tmp/phase0_smoke_latest.json`.
- **Next:** Complete `/log-phase 0` (Engineering Log Entry #01, Learning Note `phase-00`, `CHANGELOG.md`, `docs/progress.md`) and verify GitHub Actions CI is green.

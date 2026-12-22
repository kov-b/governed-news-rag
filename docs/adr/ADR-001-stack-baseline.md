# ADR-001: Technology Stack Baseline (Phase 0)

- **Status:** accepted
- **Date / author:** 2026-12-09 · repository maintainer

## Context and constraints
Phase 0 establishes the runtime, storage, authentication, and verification foundation for `gdelt-intel-rag`. Hardware and budget constraints require:
- Local development within `<= 3 GB` active RAM for application and data containers.
- CPU-only execution (no PyTorch/CUDA runtime dependencies).
- Strict async I/O on request paths, strict static typing (`mypy --strict`), and least-privilege PostgreSQL roles prepared for Row-Level Security (`RLS`).

## Decision drivers and non-goals
- Pin a reproducible Python 3.12+ toolchain managed exclusively with `uv`.
- Enforce security invariants (`S1`, `S3`, `S11`) from day one rather than retrofitting JWT auth or database role separation later.
- Non-goal in Phase 0: installing or scaffolding Phase 1–9 ML/agent libraries (`fastembed`, `google-genai`, `langgraph`, `opentelemetry-*`) prior to the phases that justify them.

## Options considered (with measurements and src tags where empirical)
1. **Python 3.12 + `uv` + FastAPI + `psycopg` 3 async pool + `pgvector/pgvector:pg18` + `redis:7-alpine`:**
   - Single async PostgreSQL driver (`psycopg[binary,pool]`) compatible with raw parameterised SQL, pgvector, and future `langgraph-checkpoint-postgres`.
   - Measured baseline (8.0 <!--[src:reports/env/phase0_env.json#ram_gb]--> GB host RAM, 51 <!--[src:reports/env/phase0_env.json#resolved_package_count]--> resolved packages): combined idle container RAM is 39.88 <!--[src:reports/env/phase0_container_stats.json#total_idle_ram_mib]--> MiB (Postgres 30.12 <!--[src:reports/env/phase0_container_stats.json#containers[0].mem_mib]--> MiB, Redis 9.76 <!--[src:reports/env/phase0_container_stats.json#containers[1].mem_mib]--> MiB), well inside the 3 GB budget.
   - Image sizes: `pgvector/pgvector:pg18` (`sha256:63e9cea029fb69c2afb405eadc3e39e40d0619028d7745d203c04fd3352d3f2d`) is 715.67 <!--[src:reports/env/phase0_env.json#docker_images[0].size_mb]--> MB and `redis:7-alpine` (`sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe`) is 58.77 <!--[src:reports/env/phase0_env.json#docker_images[1].size_mb]--> MB on `arm64`.
2. **ORM-based stack (SQLAlchemy + asyncpg) + separate vector store:**
   - Rejected: obscures exact SQL ACL predicates (`S2`), splits transactional integrity across stores, and complicates `set_config(..., true)` transaction-local RLS auditing (`S3`).
3. **HS256 symmetric JWTs instead of ES256 asymmetric JWTs:**
   - Rejected: symmetric secrets shared between API and downstream MCP servers weaken boundary isolation; ES256 with JWKS `kid` lookup enables safe key rotation (`Phase 7`) and public-key verification without sharing signing keys.

## Chosen option and rationale
Adopt the §S8 baseline stack incrementally per phase, starting in Phase 0 with:
- **Runtime & tooling:** Python `3.12.4` via `uv 0.13.1`, `ruff 0.17.6`, `mypy 2.4.1` (`--strict`), `pytest 9.2.0` + `pytest-asyncio 1.5.0` + `pytest-cov 7.1.0`.
- **Web & validation:** `fastapi 0.166.0`, `uvicorn 0.56.0`, `pydantic 2.14.4`, `pydantic-settings 2.16.4`, `orjson 3.13.0`, `structlog 26.1.0`.
- **Data & auth:** `psycopg 3.3.10` (`psycopg-pool 3.3.4`), `redis 8.2.0`, `httpx 0.29.0`, `pyjwt 2.15.1` (`cryptography 51.0.1`, ES256 + JWKS).
- **Local containers:** `pgvector/pgvector:pg18` and `redis:7-alpine` (no `pg17` fallback needed; `arm64` images healthy).

See `reports/env/phase0_env.json` for all 51 <!--[src:reports/env/phase0_env.json#resolved_package_count]--> resolved package pins and image digests.

## Security and privacy consequences
- `pyjwt[crypto]` configured strictly for `ES256` with `iss`, `aud`, `exp`, `nbf`, and JWKS `kid` lookup mitigates `alg=none` and HS/RS algorithm-confusion attacks (`S1`).
- Least-privilege Postgres roles (`app_owner`, `app_writer`, `app_reader`, `app_checkpoint`, `app_auditor`, `app_maint`) ensure `app_reader` cannot bypass RLS or own tables (`S3`).

## Reliability and performance consequences
- Async `psycopg_pool.AsyncConnectionPool` and `redis.asyncio` avoid blocking the FastAPI event loop; `/health` checks enforce 1 s per-dependency timeouts.

## Cost and operational consequences
- All Phase 0 components run locally at `$0` cloud cost and low RAM footprint.

## Reversibility and migration path
- `uv.lock` and `docker-compose.yml` isolate dependency and container pins. Upgrading Python or Postgres major versions requires a migration test and updating `ADR-001` (or superseding it).

## Validation plan and evidence
- `reports/env/phase0_env.json` (Step 0.8), `reports/env/phase0_container_stats.json` (Step 0.4), `reports/env/phase0_smoke.json` (Step 0.7 — `/health` 200 <!--[src:reports/env/phase0_smoke.json#health_status_code]--> in 27.03 ms <!--[src:reports/env/phase0_smoke.json#health_latency_ms]-->, `/whoami` 200 <!--[src:reports/env/phase0_smoke.json#whoami_auth_status_code]--> in 34.88 ms <!--[src:reports/env/phase0_smoke.json#whoami_latency_ms]-->), and passing `make gate P=0`.

## Revisit trigger and owner
- **Trigger:** Dependency incompatibility, `pgvector/pgvector:pg18` availability issue on `arm64`, or Phase 8 Cloud Run packaging review.
- **Owner:** Project maintainer.

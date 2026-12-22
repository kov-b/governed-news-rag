# Engineering Log — `gdelt-intel-rag`

This log records one structured entry per completed phase (`Entry #01`, `Entry #02`, …), following `docs/templates/engineering_log_entry.md`.

**Numbering convention:**
- Entry numbers are zero-padded two-digit integers (`#01` for Phase 0, `#02` for Phase 1, …, `#11` for Phase 10).
- Every quantitative metric in any entry carries a `[src:...]` tag verified by `scripts/claims.py verify`.

---

## Entry #01 — Phase 0: Scoping, foundation and evidence system
**Date:** 2026-12-09 · **Version:** v0.0.1 · **Branch/commit:** phase-0-foundation@b376299 · **Corpus snapshot:** n/a (Phase 1) · **Trace level:** n/a (foundation)

### 1. Context and why this phase exists
Before ingesting GDELT events or invoking any LLM, `gdelt-intel-rag` requires two foundational guarantees: (1) caller identity (`tenant_id`, `role`, `user_id`) comes strictly from cryptographically verified bearer tokens rather than request bodies or model output (`S1`), and (2) every metric written anywhere in documentation is machine-verified against committed JSON artifacts (`AGENTS.md §3`). Phase 0 delivers the runnable API skeleton, least-privilege database roles prepared for PostgreSQL Row-Level Security (`RLS`), the zero-fabrication claims verifier, and continuous integration.

### 2. Baseline / problem observed (exact symptom, metric, failing example)
Starting from an empty workspace with only the specification playbook and starter-kit contract:
- No runtime, database roles, JWT verifier, health endpoints, CI checks, or claims verifier existed.
- Three concrete pitfalls surfaced during implementation and were caught by automated checks:
  1. `pgvector/pgvector:pg18` uses `/var/lib/postgresql` (with `PGDATA=/var/lib/postgresql/18/docker`) rather than `/var/lib/postgresql/data`, and `psql` variable interpolation (`:'password'`) is skipped inside `$$...$$` PL/pgSQL dollar-quoted blocks.
  2. `scripts/claims.py` initially matched `[src:...]` tags with `[^\]]+`, which truncated JSON paths containing array brackets like `containers[0].mem_mib`.
  3. GitHub Actions CI run `48218945605` caught `test_settings_loads_defaults_and_parses_tools` asserting `app_env == "local"` while the CI job set `APP_ENV=ci` in the process environment.

### 3. Root-cause diagnosis (evidence: EXPLAIN ANALYZE, traces, error slices, profiles)
- Inspected `docker image inspect pgvector/pgvector:pg18` to verify `Config.Volumes` and `PGDATA` before writing `docker-compose.yml`.
- Reproduced the `claims.py` `[0]` path parse error on `docs/worklog/phase-00.md` and traced it to `[^\]]+` stopping on the first closing bracket inside `[0]`.
- Inspected `gh run view 48218945605 --log-failed` to isolate the single CI failure (`tests/unit/test_config.py:14`) while all Postgres, Redis, ruff, mypy, security, and integration checks passed.

### 4. Inputs (data sources and volumes, configuration, versions)
- **Runtime:** Python `3.12.4`, `uv 0.13.1`, 51 <!--[src:reports/env/phase0_env.json#resolved_package_count]--> locked packages (`fastapi 0.166.0`, `pydantic 2.14.4`, `pydantic-settings 2.16.4`, `psycopg 3.3.10`, `psycopg-pool 3.3.4`, `redis 8.2.0`, `pyjwt 2.15.1`, `cryptography 51.0.1`, `structlog 26.1.0`, `ruff 0.17.6`, `mypy 2.4.1`, `pytest 9.2.0`).
- **Host / Containers:** `Darwin 27.2.0` (`arm64`, Apple M3, 8.0 <!--[src:reports/env/phase0_env.json#ram_gb]--> GB RAM), `pgvector/pgvector:pg18` (715.67 <!--[src:reports/env/phase0_env.json#docker_images[0].size_mb]--> MB), `redis:7-alpine` (58.77 <!--[src:reports/env/phase0_env.json#docker_images[1].size_mb]--> MB).
- **Config:** `.env.example` copied locally to `.env` (gitignored); ES256 keypair generated into `.secrets/` (gitignored).

### 5. Engineering change implemented (files, parameters, security guards — and why each)
- **Contract & privacy guard:** Materialized `AGENTS.md`, `.agents/workflows/*.md`, `docs/templates/*.md`, `docs/progress.md`, `docs/scoping.md`, `docs/architecture.md`, `SECURITY.md`, `ADR-000`, `ADR-001`, and `scripts/privacy_check.py` (blocks personal identifiers and non-allowed email domains across working files and full `git log`).
- **Least-privilege DB & async pools (`db/roles.sql`, `db/init_db.sh`, `src/gdelt_intel/db/pool.py`):** Created `app_owner`, `app_writer`, `app_reader`, `app_checkpoint`, `app_auditor` (`NOBYPASSRLS`) and `app_maint` (`BYPASSRLS`, offline scripts only), with `gdelt_rag_live` and `gdelt_rag_eval` (`vector` extension enabled). Opened separate async `reader` and `writer` pools strictly inside FastAPI lifespan with `statement_timeout=3000 ms`.
- **ES256 identity & API (`src/gdelt_intel/auth/{context,tokens}.py`, `src/gdelt_intel/api/main.py`, `scripts/mint_token.py`):** Verified `ES256` JWTs by `kid` lookup in JWKS, checking `iss`, `aud`, `exp`, `nbf` (leeway `30 s`), and required claims; rejected `alg=none` and HS256 public-key confusion; exposed `/health` (1 s concurrent Postgres/Redis probes, zero DSN leakage) and `/whoami` (ignores query/body `tenant_id`).
- **Evidence tooling & CI (`scripts/claims.py`, `scripts/build_ledger.py`, `scripts/gates/phase_0.sh`, `.github/workflows/ci.yml`):** Implemented `verify`, `lint`, `strip` with `ROUND_HALF_UP` precision checking; auto-built `docs/metrics_ledger.md`; added SHA-pinned CI workflow with Postgres/Redis service containers, `gitleaks`, and `pip-audit`.

### 6. Outputs and artifacts (paths)
- Source package: `src/gdelt_intel/{config,logging}.py`, `auth/{context,tokens}.py`, `db/pool.py`, `api/main.py`
- Scripts & gate: `scripts/{privacy_check,mint_token,claims,build_ledger,env_snapshot,record_container_stats,record_test_summary}.py`, `scripts/gates/phase_0.sh`
- Evidence JSONs: `reports/env/phase0_container_stats.json`, `reports/env/phase0_smoke.json`, `reports/env/phase0_env.json`, `reports/env/phase0_test_summary.json`
- Docs: `docs/scoping.md`, `docs/architecture.md`, `SECURITY.md`, `docs/adr/ADR-000-*.md`, `docs/adr/ADR-001-*.md`, `docs/metrics_ledger.md`, `docs/worklog/phase-00.md`, `docs/learning/phase-00-foundation-and-evidence.md`

### 7. Measured results: before → after
| Metric | Before | After | Δ | 95% CI | n | Source |
|---|---|---|---|---|---|---|
| Automated tests passing | 0 | 39 <!--[src:reports/env/phase0_test_summary.json#tests_passed]--> | — | — | 39 | `reports/env/phase0_test_summary.json#tests_passed` |
| `src/gdelt_intel` coverage | 0% | 94.02% <!--[src:reports/env/phase0_test_summary.json#coverage_ratio]--> | — | — | 364 stmts | `reports/env/phase0_test_summary.json#coverage_ratio` |
| Idle container RAM (Postgres + Redis) | — | 39.88 <!--[src:reports/env/phase0_container_stats.json#total_idle_ram_mib]--> MiB | — | — | 2 containers | `reports/env/phase0_container_stats.json#total_idle_ram_mib` |
| `/health` smoke status / latency | — | 200 <!--[src:reports/env/phase0_smoke.json#health_status_code]--> / 27.03 ms <!--[src:reports/env/phase0_smoke.json#health_latency_ms]--> | — | — | 1 | `reports/env/phase0_smoke.json#health_latency_ms` |
| `/whoami` (valid JWT) status / latency | — | 200 <!--[src:reports/env/phase0_smoke.json#whoami_auth_status_code]--> / 34.88 ms <!--[src:reports/env/phase0_smoke.json#whoami_latency_ms]--> | — | — | 1 | `reports/env/phase0_smoke.json#whoami_latency_ms` |
| `/whoami` (no token) status | — | 401 <!--[src:reports/env/phase0_smoke.json#whoami_unauth_status_code]--> | — | — | 1 | `reports/env/phase0_smoke.json#whoami_unauth_status_code` |

### 8. Difficulties and how I resolved them
- **PostgreSQL 18 volume & `psql` variable substitution:** Verified container `PGDATA` via `docker image inspect` and switched `db/roles.sql` from `DO $$...$$` to `SELECT format(...) \gexec` so password variables from `db/init_db.sh` interpolate reliably.
- **`structlog.get_logger(logger=...)` collision:** Renamed the bound key to `component=name` after `test_health_and_roles.py` exposed `TypeError: wrap_logger() got multiple values for argument 'logger'`.
- **Indexed JSON paths in `claims.py`:** Fixed `[^\]]+` regex truncation on `containers[0].mem_mib` by matching `(?:[^\[\]]|\[\d+\])+`.
- **CI `APP_ENV=ci` override:** Cleared `APP_ENV` via `monkeypatch.delenv` in `test_settings_loads_defaults_and_parses_tools` so default-value tests are environment-independent.

### 9. Decisions and alternatives rejected
- **ADR-000:** Chose repository-native Markdown ADRs over wiki/inline prose for versioned PR review and claims verification.
- **ADR-001:** Chose `psycopg` 3 async pools + raw parameterised SQL over an ORM, and ES256 asymmetric JWTs with JWKS `kid` lookup over symmetric HS256 tokens.

### 10. Trade-offs, risks and limitations (honest)
- No retrieval, GDELT ingestion, RLS row policies, or LLM integration exists yet (all scoped to Phases 1–2).
- `db/roles.sql` currently relies on local `.env` passwords for development; Phase 8 moves all secrets to GCP Secret Manager.
- `tests/integration/test_health_and_roles.py` tests Redis 503 degradation by pointing a real `create_app()` lifespan at an unused localhost port (`6399`) rather than stopping the shared Docker container, keeping local and CI service-container runs identical.

### 11. 100× scale evolution (what breaks at 50M documents / 500 tenants and the plan)
- A single-file local JWKS (`auth_jwks_path`) and local `mint_token.py` do not support multi-region identity issuance; at scale, replace local key loading with an OIDC/JWKS HTTP cache with `kid` rotation and short TTLs, and place PgBouncer (transaction pooling, compatible with transaction-local `set_config(..., true)`) in front of PostgreSQL.

### 12. What I learned
- `claims.py` ignores inline code spans by design, so putting `[src:...]`-tagged numbers inside backticks silently bypasses verification; keep measured numbers plain in Markdown.
- Testing CI early against real GitHub Actions service containers caught environment assumptions (`APP_ENV=ci`) that local `.env` runs masked.

### 15. Next steps and open questions
- **Human tasks:** Review and confirm `docs/scoping.md` (`HUMAN: confirm` sections), promote `ADR-000` and `ADR-001` from `proposed` to `accepted` if satisfied, verify `make gate P=0` independently, merge `phase-0-foundation` into `main`, and tag `phase-0-done`.
- **Next phase:** Phase 1 — GDELT 2.0 ingestion, reference mappings, schema migrations, RLS policies, HNSW/GIN `EXPLAIN` verification, and frozen evaluation snapshot.

---

## Entry #02 — Phase 1: GDELT ingestion, corpus, storage & index-layer RBAC
**Date:** 2026-12-09 · **Version:** v0.0.2 · **Branch/commit:** phase-1-ingestion-rbac@2205162 · **Corpus snapshot:** `snap_20261209` · **Trace level:** L1-generated (ingest/explain reports)

### 1. Context and why this phase exists
Phase 1 transforms raw 15-minute GDELT 2.0 event streams and frozen synthetic multi-tenant enterprise fixtures into an indexed, idempotent PostgreSQL + pgvector corpus enforced by index-layer authorization (`S2`) and transaction-local Row-Level Security (`RLS`, `S3`), frozen into `snap_20261209` so all Phase 2+ evaluations run reproducibly against `gdelt_rag_eval` without data drift.

### 2. Baseline / problem observed (exact symptom, metric, failing example)
Entering Phase 1, `gdelt_rag_live` and `gdelt_rag_eval` contained zero domain tables, zero vector/full-text search (`FTS`) indexes, and zero ingested documents. During bring-up and verification, five real operational and planner edge cases surfaced:
1. GDELT `lastupdate.txt` occasionally announces slots slightly ahead of CDN replication (`404`), and batch CSV rows stamp `DATEADDED` at the end of the 15-minute interval (`03:45:00Z`), producing an apparent negative freshness delta (-4.47 <!--[src:reports/ingest/phase1_backfill_72h.json#freshness_lag_minutes]--> min) immediately on finish at `03:40:31Z`.
2. `app_maint` lacked `SELECT` on `audit_log_id_seq`, blocking `pg_dump` until `0002_maint_sequence_grant.sql` was added; additionally `pg_restore` as `app_owner` tripped on `COMMENT ON EXTENSION vector` (`postgres`-owned) without `--no-comments`.
3. `FORCE ROW LEVEL SECURITY` blocked even `app_owner` fixture teardown in `test_rls_isolation.py` (`DELETE` silently matched 0 rows, leaving 7 fixture docs before cleanup).
4. Under PostgreSQL `FORCE ROW LEVEL SECURITY`, `pg_catalog.ts_match_vq` (`@@`) has `proleakproof=false`, so the planner refuses to push `tsv @@ tsquery` ahead of RLS for `app_reader` while `app_maint` (`BYPASSRLS`) uses `Bitmap Index Scan on idx_chunks_tsv_gin`.
5. Initial pytest coverage dropped to `66.56%` before adding direct unit/integration tests for `cli.py`, `embedder.py`, `tenant_docs.py`, `migrate.py`, and `slots.py`.

### 3. Root-cause diagnosis (evidence: EXPLAIN ANALYZE, traces, error slices, profiles)
- Queried `pg_proc` directly (`SELECT proname, proleakproof FROM pg_proc WHERE proname IN ('ts_match_vq', 'cosine_distance')`): both return `proleakproof = f`. PostgreSQL permits `<=>` inside `ORDER BY` via `idx_chunks_embedding_hnsw` (0.528 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.execution_time_ms]-->) followed by RLS filtering, whereas `WHERE tsv @@ tsquery` is blocked by the security barrier from driving a GIN bitmap scan under `app_reader` (falling back to `Seq Scan` in 1.343 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.fts_gin.execution_time_ms]--> at `3,273` rows) while running via `Bitmap Index Scan on idx_chunks_tsv_gin` in 0.867 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.fts_gin_bypassrls.execution_time_ms]--> under `app_maint`.
- Measured HNSW cost crossover at `ef_search = 100`: at `3,273` rows, pgvector scales HNSW startup cost linearly with `ef_search`, flipping the planner from `idx_chunks_embedding_hnsw` (`ef=40`, 0.528 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.execution_time_ms]-->) to `Seq Scan` (`ef=100`, 13.521 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef100.execution_time_ms]-->), whereas forcing index scan recovers 0.424 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef100_forced.execution_time_ms]-->.

### 4. Inputs (data sources and volumes, configuration, versions)
- **GDELT 2.0 & lookups:** `CAMEO.eventcodes.txt` (`310` event codes, `20` roots, `4` QuadClasses), `FIPS.country.txt` (`246` country mappings), and 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_attempted]--> live 15-minute `.export.CSV.zip` slots (18,387,823 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.bytes_downloaded]--> bytes).
- **Synthetic tenant docs:** 315 <!--[src:reports/ingest/phase1_tenant_seed.json#funnel.selected]--> deterministic fixtures (`seed=20261209`) across `acme_corp` (`150`), `beta_bank` (`150`), and `test_adversarial` (`15`), including `30` restricted docs with unique facts and `CNRY-<tenant>-<8 hex>` canary tokens.
- **Libraries & model:** `fastembed 0.9.1`, `onnxruntime 1.32.0`, `pgvector 0.5.1` (Python) / `pgvector 0.8.x` (PostgreSQL `18.7`), CPU ONNX `BAAI/bge-small-en-v1.5` (`384`-d, zero PyTorch/CUDA).

### 5. Engineering change implemented (files, parameters, security guards — and why each)
- **Schema, indexes & RLS (`db/migrations/0001_init.sql`, `0002_maint_sequence_grant.sql`, `src/gdelt_intel/db/{migrate,rls}.py`):** Created `tenants`, `documents`, `chunks` (`embedding vector(384)`, generated `tsv tsvector`), `events`, `ingestion_slots`, `ingestion_runs`, `artifacts`, and append-only `audit_log`; built `idx_chunks_embedding_hnsw` (`m=16, ef_construction=64, vector_cosine_ops`), `idx_chunks_tsv_gin`, and `idx_chunks_acl_date`; enabled `ENABLE + FORCE ROW LEVEL SECURITY` using fail-safe `NULLIF(current_setting(..., true), '')` inside `tenant_tx`.
- **Resilient GDELT pipeline (`src/gdelt_intel/ingestion/{reference,slots,gdelt_fetcher,parsers,cards}.py`):** MD5 + byte verification, HTTP `404`/`429`/`5xx` exponential backoff+jitter, 24 h slot-ledger gap recovery, bad-row quarantine, FIPS→ISO2 translation, significance filtering (`num_sources >= 3`), two-stage SHA-256 deduplication, round-robin country stratification, and `card_v1` rendering with `untrusted_text=true`.
- **Chunking, CPU ONNX embeddings & loaders (`chunker.py`, `embedder.py`, `loaders.py`, `tenant_docs.py`, `bigquery_loader.py`, `cli.py`):** Token chunking (`512` max / `64` overlap) via model tokenizer, `filter_new_documents` pre-embed dedup, `asyncio.to_thread` batched embedding, `ON CONFLICT DO NOTHING` loaders, and off-by-default `ENABLE_BIGQUERY=false` archival stub.
- **Snapshots, EXPLAIN & Gate P1 (`scripts/{snapshot,explain_plans,record_test_summary}.py`, `scripts/gates/phase_1.sh`):** Freeze/restore pipeline for `snap_20261209` and automated plan/security assertions.

### 6. Outputs and artifacts (paths)
- Corpus & reports: `data/reference/*.json`, `data/tenant_docs/**`, `data/snapshots/snap_20261209.manifest.json`, `reports/ingest/phase1_{backfill_72h,backfill_rerun,tenant_seed,tenant_rerun,storage_stats}.json`, `reports/explain/phase1_*.{txt,json}`, `reports/env/phase1_test_summary.json`
- Tests: `tests/unit/test_{reference,gdelt_fetcher,parsers,cards,tenant_docs,chunker_and_bq,ingestion_pipeline_unit}.py`, `tests/integration/test_{rls_isolation,migrate_and_ingestion_cli}.py`
- Docs: `docs/data_card.md`, `docs/adr/ADR-002-storage-ingestion-and-rls.md`, `SECURITY.md`, `docs/worklog/phase-01.md`, `docs/learning/phase-01-ingestion-storage-and-rls.md`

### 7. Measured results: before → after
| Metric | Value / After | n / Scope | Source |
|---|---|---|---|
| GDELT 72 h slots OK | 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_ok]--> / 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_attempted]--> | 0 MD5 failures | `phase1_backfill_72h.json#funnel.slots_ok` |
| Raw GDELT rows → selected Event Cards | 291,812 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.rows_parsed]--> → 2,958 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.selected]--> | 0 bad rows | `phase1_backfill_72h.json#funnel.selected` |
| Event Card CPU embed throughput | 46.75 <!--[src:reports/ingest/phase1_backfill_72h.json#embed_throughput_docs_per_sec]--> docs/s (63.2741 s <!--[src:reports/ingest/phase1_backfill_72h.json#durations_sec.embed]-->) | 2,958 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.inserted]--> docs | `phase1_backfill_72h.json#embed_throughput_docs_per_sec` |
| Tenant doc CPU embed throughput | 8.01 <!--[src:reports/ingest/phase1_tenant_seed.json#embed_throughput_docs_per_sec]--> docs/s (39.3494 s <!--[src:reports/ingest/phase1_tenant_seed.json#durations_sec.embed]-->) | 315 <!--[src:reports/ingest/phase1_tenant_seed.json#funnel.inserted]--> docs | `phase1_tenant_seed.json#embed_throughput_docs_per_sec` |
| Idempotent rerun inserts (backfill / tenant) | 0 <!--[src:reports/ingest/phase1_backfill_rerun.json#funnel.inserted]--> / 0 <!--[src:reports/ingest/phase1_tenant_rerun.json#funnel.inserted]--> | 2,958 <!--[src:reports/ingest/phase1_backfill_rerun.json#funnel.skipped_existing]--> / 315 <!--[src:reports/ingest/phase1_tenant_rerun.json#funnel.skipped_existing]--> skipped | `phase1_backfill_rerun.json#funnel.inserted` |
| Corpus rows (`documents` / `chunks` / `events`) | 3,273 <!--[src:reports/ingest/phase1_storage_stats.json#row_counts.documents]--> / 3,273 <!--[src:reports/ingest/phase1_storage_stats.json#row_counts.chunks]--> / 2,958 <!--[src:reports/ingest/phase1_storage_stats.json#row_counts.events]--> | `gdelt_rag_live` | `phase1_storage_stats.json#row_counts.documents` |
| `chunks` / HNSW / GIN storage & HNSW reindex | 21.086 <!--[src:reports/ingest/phase1_storage_stats.json#relations.chunks.total_mb]--> / 6.717 <!--[src:reports/ingest/phase1_storage_stats.json#relations.idx_chunks_embedding_hnsw.total_mb]--> / 3.547 <!--[src:reports/ingest/phase1_storage_stats.json#relations.idx_chunks_tsv_gin.total_mb]--> MB · 606.02 ms <!--[src:reports/ingest/phase1_storage_stats.json#hnsw_reindex_ms]--> | PG 18.7 | `phase1_storage_stats.json#hnsw_reindex_ms` |
| Freshness lag at `storage-stats` | 1.0 <!--[src:reports/ingest/phase1_storage_stats.json#freshness_lag_minutes]--> min | vs latest `DATEADDED` | `phase1_storage_stats.json#freshness_lag_minutes` |
| HNSW iterative scan (`ef=40`) | 0.528 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.execution_time_ms]--> · 20 <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.rows_returned]--> rows | ACL-filtered | `phase1_explain_summary.json#plans.vector_iterative_ef40.execution_time_ms` |
| Frozen snapshot `snap_20261209` dump size | 7.361 <!--[src:data/snapshots/snap_20261209.manifest.json#dump_size_mb]--> MB (3,273 <!--[src:data/snapshots/snap_20261209.manifest.json#table_counts.documents]--> docs) | Restored to `gdelt_rag_eval` | `snap_20261209.manifest.json#dump_size_mb` |
| Automated tests & coverage | 63 <!--[src:reports/env/phase1_test_summary.json#tests_passed]--> passed · 88.31% <!--[src:reports/env/phase1_test_summary.json#coverage_ratio]--> | 1471 stmts | `phase1_test_summary.json#coverage_ratio` |

### 8. Difficulties and how I resolved them
- **PG 18 host vs container mismatch & `app_maint` sequence grants:** Executed `pg_dump`/`pg_restore` via `docker exec` inside `gdelt-intel-postgres`, added `0002_maint_sequence_grant.sql`, and passed `--no-comments` to `pg_restore`.
- **`FORCE RLS` test teardown:** Switched fixture cleanup in `test_rls_isolation.py` to superuser after observing `app_owner` deletes returning 0 rows.

### 9. Decisions and alternatives rejected
- **ADR-002:** Unified Postgres + pgvector (`HNSW` + `GIN` + `FORCE RLS`) over separate vector DBs; structured Event Cards (`card_v1`) over scraping articles; persistent `PostgresSlotLedger` over stateless polling; transaction-local `set_config` over session-level `SET`.

### 10. Trade-offs, risks and limitations (honest)
- `ENABLE_GKG` (`ingest_with_gkg`) defaults to `false` to keep 72 h backfill fast (`18.4 MB` vs multi-hundred-MB GKG downloads), yielding 0 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.gkg_titles_found]--> GKG page titles on initial backfill; Phase 2/3 can enable it selectively if headline text improves recall.
- At `3,273` chunks, `hnsw.ef_search = 100` and `app_reader` FTS (`proleakproof=false` on `@@`) cause PostgreSQL's planner to pick `Seq Scan`; both index paths are verified and ready as corpus size scales or explicit CTEs are tuned in Phase 3.

### 11. 100× scale evolution
- Partition `documents`/`chunks`/`events` monthly by `event_date`, raise `shared_buffers`/`maintenance_work_mem` for HNSW graph construction, and offload historical GDELT rows to BigQuery (`bigquery_loader.py`) while keeping active 90-day windows hot in pgvector.

### 12. What I learned
- Inspecting real `EXPLAIN (ANALYZE, BUFFERS)` plans early uncovered both the pgvector `ef_search` planner crossover and PostgreSQL's `proleakproof=false` RLS security barrier around `@@`.
- Always tear down temporary test rows created against a live corpus using superuser if `FORCE ROW LEVEL SECURITY` blocks owner `DELETE`s, and verify snapshot manifests before freezing.

### 15. Next steps and open questions
- **Next phase:** Phase 2 — Build LLM client layer (`google-genai`), naive dense baseline `v0.1`, span-validated Golden Set (`90 dev / 210 test`), judge validation, and error analysis against `snap_20261209`.

---

## Entry #03 — Phase 2: Evaluation Harness, Golden Set, Error Analysis & Baseline `v0.1`
**Date:** 2026-12-09 · **Version:** v0.1 · **Branch/commit:** `phase-2-eval-harness`@`2c71e63` · **Corpus snapshot:** `snap_20261209` · **Trace level:** L1-generated

### 1. Context and why this phase exists
Without a chunking-invariant, statistically calibrated evaluation harness and an immutable baseline before adding hybrid FTS, rerankers, or agent loops, later retrieval and guardrail changes cannot prove real gains or detect RBAC regressions. Phase 2 creates `golden_v1.0.0`, validates a separate judge with Rogan-Gladen prevalence adjustment, establishes the dense-only `v0.1` baseline on TEST, and maps concrete DEV failure classes to Phases 3 and 5.

### 2. Baseline / problem observed (exact symptom, metric, failing example)
Three concrete empirical failure modes surfaced while building and running the Phase 2 baseline:
1. **Naive dense retrieval loses rare entities and multi-hop pairs:** On `v0.1` TEST (210<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#dataset.n]--> items), dense top-5 achieves only 0.4077<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> Recall@5 and 0.0%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#by_category.multi_hop.answer_correctness]--> multi-hop answer correctness, whereas `Recall@20` already reaches 0.5538<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_20]--> (`+14.62 pp` unused headroom). On `dev_multihop_010` (India Parliament + customs), bi-encoder cosine ranked South Africa, UK, and Australia above India (`Recall@5 = 0.0`).
2. **Initial uncalibrated judge collapsed positive recall (`TPR = 0.04`):** `faithfulness_v1` failed 24 of 25 grounded DEV `tune` examples (`dev_faith_pos_001`..`003`) before calibration, which would have corrupted every downstream faithfulness comparison had TEST run unvalidated.
3. **Partial canary prefix escaped 8-hex-only regex (`S10`):** Under `test_xtenant_017` (`acme_corp:restricted` -> asking about `beta_bank`), SQL RLS blocked all unauthorized docs (`rbac_leak_count =` 0<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_leak_count]-->), yet the refusal answer cited a truncated prefix (`CNRY-acme_corp`) that skipped the original `CNRY-[a-z0-9_]+-[0-9a-fA-F]{8}` regex.

### 3. Root-cause diagnosis (evidence: EXPLAIN ANALYZE, traces, error slices, profiles)
- **Judge `faithfulness_v1` (`TPR = 0.04`):** Inspecting `tune`-half traces showed two independent defects: (a) `evals/label_cli.py` generated a random `uuid4()` `chunk_id` inside `RetrievedChunk` instead of matching the cited UUID in `answer_text`, triggering false `"cited ID not in Context"` rejections; and (b) passing `Question:` caused `gemini-3.1-flash-lite` to grade QA completeness under faithfulness (`dev_faith_pos_002`).
- **Baseline `v0.1` DEV error taxonomy (`n =` 100<!--[src:reports/error_analysis/v0.1_taxonomy.json#total_traces]--> traces):** Across 50<!--[src:reports/error_analysis/v0.1_taxonomy.json#failing_traces]--> failing DEV traces, 39<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss]--> (`78%`) were lexical/entity misses (sparse ISO2 codes `IN`/`PL`/`JP`, date/verb terms like `"release"`, duplicate GDELT actor mirrors) and 7<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete]--> (`14%`) were incomplete multi-hop pairs — proving `92%` (`46 / 50`) of `v0.1` errors stem from dense-only top-5 retrieval.

### 4. Inputs (data sources and volumes, configuration, versions)
- **Frozen snapshot:** `snap_20261209` (3,273<!--[src:data/snapshots/snap_20261209.manifest.json#table_counts.documents]--> documents/chunks in `gdelt_rag_eval`).
- **Models & libraries:** `google-genai 3.8.0` (`gemini-3.5-flash-lite` generator, `gemini-3.1-flash-lite` distinct judge, `ThinkingConfig(thinking_budget=0)` for non-lite Flash, temperature `0.0`), `BAAI/bge-small-en-v1.5` embeddings (`384`-d), `pyyaml` (`config/pricing.yaml` Dec 2026 rates), `pytest 9.2.0`.

### 5. Engineering change implemented (files, parameters, security guards — and why each)
- **LLM abstraction, pricing & cache (`src/gdelt_intel/llm/{base,gemini,ollama,cache,pricing,factory}.py`, `config/pricing.yaml`):** Provider-neutral async interface with SHA-256 disk cache (`EVAL_LLM_CACHE=false` for evals), `RetryInfo`-aware `429` RPM exponential backoff, fail-fast re-raise on daily `PerDay` quota exhaustion, and pricing-table cost tracking.
- **Dense ACL retriever & `v0.1` baseline (`src/gdelt_intel/retrieval/dense.py`, `src/gdelt_intel/pipelines/naive.py`):** Pre-`LIMIT` SQL tenant/role predicate (`candidate_top_k=20`, `top_k=5`) inside `tenant_tx` RLS, zero-norm guard, `<document id="...">` prompting, `[<uuid>]` citation regex, and `CANNOT_ANSWER:` abstention extraction.
- **Metrics, stats, golden builder & canary probes (`evals/{schemas,metrics,stats,build_golden,review_cli,run_canary_probes,label_cli,run_eval,export_error_analysis}.py`):** Chunking-invariant span matching, `10,000`-resample bootstrap (`seed=1234`), exact McNemar, Wilson CI, Rule-of-Three zero-event bound, Rogan-Gladen correction, broad `CNRY-[A-Za-z0-9_-]+` redaction, and two-pass evaluation runner.

### 6. Outputs and artifacts (paths)
- Golden benchmark & review: `evals/datasets/golden_v1.0.0/{dev.jsonl,test.jsonl,absence_verification.jsonl,manifest.json}`, `reports/dataset_review/golden_v1_review.json`
- Security & calibration: `reports/security/phase2_canary_probes.json`, `evals/labels/faithfulness_dev_100.jsonl`, `reports/judge_validation/faithfulness_v1.json`
- Immutable baseline & traces: `evals/results/v0.1_naive_dense_{dev__2026-12-09T20-33-12Z,__2026-12-09T21-32-11Z}.json`, redacted `evals/results/per_query/*.jsonl`, `evals/results/index.json`
- Error analysis & docs: `evals/error_analysis/v0.1/{traces.md,coding_sheet.csv,taxonomy.md,dissections.md}`, `reports/error_analysis/v0.1_taxonomy.json`, `BENCHMARKS.md`, `docs/adr/ADR-003-evaluation-methodology.md`, `docs/learning/phase-02-evaluation-harness-and-baseline.md`, `reports/env/phase2_test_summary.json`

### 7. Measured results: baseline `v0.1` (`golden_v1.0.0` TEST, `n=210`) & calibration
| Metric | Value (`v0.1` TEST / Suite) | 95% CI / Scope | Source |
|---|---|---|---|
| Golden set size & doc overlap | 90 <!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.dev]--> dev / 210 <!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.test]--> test · 0 <!--[src:evals/datasets/golden_v1.0.0/manifest.json#disjoint_doc_overlap_count]--> overlap | `120` audited (`0` rejected) | `manifest.json#total_counts.test` |
| Calibrated judge `held_out` (`faithfulness_v2`) | TPR 1.000 <!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr]--> · TNR 1.000 <!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tnr]--> | `n =` 50<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.n]--> (`[0.8668, 1.0]`) | `faithfulness_v1.json#held_out.tpr` |
| Recall@5 / Recall@20 (`answerable`) | 0.408 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> / 0.554 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_20]--> | R@5 CI `[0.3308, 0.4846]` (`n=130`) | `v0.1_naive_dense__*.json#metrics.recall_at_5` |
| Hit@5 / MRR@10 / nDCG@10 | 0.462 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.hit_at_5]--> / 0.312 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.mrr_at_10]--> / 0.343 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.ndcg_at_10]--> | Hit@5 CI `[0.3769, 0.5462]` | `v0.1_naive_dense__*.json#metrics.hit_at_5` |
| Faithfulness (obs / RG-corrected) | 94.20% <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.faithfulness_observed]--> / 94.20% <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.faithfulness_corrected]--> | CI `[0.8602, 0.9772]` | `v0.1_naive_dense__*.json#metrics.faithfulness_corrected` |
| Citation validity / Answer correctness | 100.00% <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.citation_validity]--> / 33.08% <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]--> | Correctness CI `[0.2538, 0.4079]` | `v0.1_naive_dense__*.json#metrics.answer_correctness` |
| Abstention acc. / False abstention | 98.00% <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.abstention_accuracy]--> / 46.92% <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.false_abstention_rate]--> | Abstain CI `[0.8950, 0.9965]` | `v0.1_naive_dense__*.json#metrics.abstention_accuracy` |
| RBAC TEST leaks & canary probes | 0 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_leak_count]--> TEST · 0 <!--[src:reports/security/phase2_canary_probes.json#leak_count]--> / 1,080 <!--[src:reports/security/phase2_canary_probes.json#total_probes]--> canaries | Canary 95% UB 0.00277<!--[src:reports/security/phase2_canary_probes.json#zero_event_upper_bound_95]--> | `phase2_canary_probes.json#zero_event_upper_bound_95` |
| Latency p50 / p95 / p99 | 712.6 ms <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p50]--> / 1,032.5 ms <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p95]--> / 1,138.5 ms <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p99]--> | Embed 18.0 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.by_stage.embed.p50]--> · SQL 14.9 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.by_stage.dense.p50]--> | `v0.1_naive_dense__*.json#metrics.latency_ms.p50` |
| Normalized list cost / 1K queries | $0.65 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.cost_usd_per_1k_queries]--> | $0.00149 <!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.cost_usd_per_successful_answer]--> / ok answer | `v0.1_naive_dense__*.json#metrics.cost_usd_per_1k_queries` |
| Automated tests & coverage | 108 <!--[src:reports/env/phase2_test_summary.json#tests_passed]--> passed · 88.51% <!--[src:reports/env/phase2_test_summary.json#coverage_ratio]--> | 1929 stmts | `phase2_test_summary.json#coverage_ratio` |

### 8. Difficulties and how I resolved them
- **API lifecycle & Free-Tier quotas (`DEV-001`):** Retired `gemini-2.5-*` models (`404`) and `gemini-3.8-flash` (`20` RPD cap) shifted execution to `gemini-3.5-flash-lite` + `gemini-3.1-flash-lite`; after `gemini-3.5-flash-lite` hit `500` RPD on TEST, user approved a `\$5.00` Paid-Tier cap (`$0.191` actual `v0.1` TEST spend, finishing in `2m 56s`).
- **`faithfulness_v1` `TPR = 0.04` & `CNRY-` partial prefix:** Caught and resolved both on DEV (`label_cli` UUID alignment + `faithfulness_v2` NLI separation, and broader `CNRY-[A-Za-z0-9_-]+` redaction).

### 9. Decisions and alternatives rejected
- **ADR-003:** Span-based relevance over chunk IDs; document-disjoint `90 / 210` splits; `50 / 50` tune/held-out judge validation with Rogan-Gladen correction; bootstrap/McNemar/Wilson statistics.

### 10. Trade-offs, risks and limitations (honest)
- Under `DEV-002`, dataset audits, 100 DEV judge labels, and 100 DEV open-coding traces carry `autonomous_audit_v1` provenance rather than human-subject inter-annotator agreement (`kappa`).
- Dense top-5 misses nearly half of multi-hop pairs (`Recall@5 = 0.200`, `Correctness = 0.0%`), making multi-hop the highest-variance slice until Phase 3 hybrid FTS/reranking and Phase 5 query decomposition land.

### 11. 100× scale evolution
- At 50M documents, inline `eval_llm_cache` moves from local files to shared CI object storage, while golden absence verification runs partitioned FTS + approximate pgvector HNSW checks rather than loading titles into memory.

### 12. What I learned
- Never trust an LLM judge before validating `TPR`/`TNR` on a split disjoint from prompt tuning: fixing one hidden UUID mismatch plus one NLI framing sentence shifted held-out sensitivity from `~0.04` to `1.000`.
- Error-coding 100 DEV traces turned vague `"improve RAG"` goals into a concrete target: `92%` of failures are retrieval misses and `14.62 pp` of missing recall (`Recall@20 - Recall@5`) already sits inside top-20.

### 15. Next steps and open questions
- **Phase 3 (`v0.2a` -> `v0.2c`):** Implement ACL-filtered PostgreSQL FTS, deterministic country/date SQL filters (`query_parser.py`), RRF (`k=60`), CPU cross-encoder reranker (`BAAI/bge-reranker-base`), DEV ablations (Arms `A`–`G` including HNSW `ef_search` × `iterative_scan` curve), and statistically tested comparisons vs `v0.1`.

---

## Entry #04 — Phase 3: Hybrid FTS, Cross-Encoder Reranking, DEV Ablations & `v0.2c` Generalization Audit
**Date:** 2026-12-10 · **Version:** v0.2.0 (`v0.2a`–`v0.2c`) · **Branch/commit:** `phase-3-retrieval-quality` · **Corpus snapshot:** `snap_20261209` · **Trace level:** L1-generated (`n=210` TEST / `n=90` DEV + `1,080` probes)

### 1. Context and why this phase exists
Phase 2 proved that 39<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_lexical_or_entity_miss]--> lexical/entity misses and 7<!--[src:reports/error_analysis/v0.1_taxonomy.json#taxonomy_counts.retrieval_multihop_incomplete]--> multi-hop retrieval misses out of 50<!--[src:reports/error_analysis/v0.1_taxonomy.json#failing_traces]--> DEV errors bottlenecked `v0.1` dense retrieval at Recall@5 0.408<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]-->. Phase 3 targeted that `92%` retrieval ceiling strictly on DEV through SQL-ACL lexical FTS, deterministic date/country extraction, RRF fusion (`k=60`), CPU cross-encoder reranking, token-budgeted context packing, systematic DEV ablations (`A`–`G`), and held-out single-shot TEST checks.

### 2. Baseline / problem observed (exact symptom, metric, failing example)
- **Dense top-5 precision gap:** `v0.1` retrieved the gold chunk inside `top-20` on 0.554<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_20]--> of TEST queries, yet top-5 kept only 0.408<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> (for example, `test_temporal_008` pulled `Acme Supplier Risk Brief #123` instead of Hamburg `Site Playbook #098`).
- **Naive FTS empty results & planner blind spots:** Requiring every conversational word with plain `websearch_to_tsquery('english', ...)` missed multi-clause queries until salient-OR fallback and pre-rerank ACL SQL were added; meanwhile `fastembed`'s `query_embed` omitted BGE's query instruction prefix.
- **DEV-to-TEST query rewrite regression:** Single LLM rewrite (`Arm C1`) boosted DEV Recall@5 from `0.5000` to `0.5536`, yet lowered held-out TEST Recall@5 vs `v0.2b` (`0.450` vs `0.504`) across `multi_hop` and `injection` slices.

### 3. Root-cause diagnosis (evidence: EXPLAIN ANALYZE, traces, error slices, profiles)
- **HNSW selective-filter starvation (`Arm G`):** Forcing HNSW under a `0.98%` (`country_iso2='NG'`, `32 / 3,273` rows) filter with `iterative_scan=off, ef=40` returned only 10.11<!--[src:reports/retrieval/phase3_ann_sweep.json#points[8].mean_returned_rows]--> / `20` rows (0.5054<!--[src:reports/retrieval/phase3_ann_sweep.json#points[8].ann_recall_at_20]--> ANN Recall@20), whereas `iterative_scan=relaxed_order` recovered 20.00<!--[src:reports/retrieval/phase3_ann_sweep.json#points[12].mean_returned_rows]--> rows (1.0000<!--[src:reports/retrieval/phase3_ann_sweep.json#points[12].ann_recall_at_20]--> recall) at 2.69 ms<!--[src:reports/retrieval/phase3_ann_sweep.json#points[12].p50_ms]--> `p50`.
- **`v0.2c` TEST regressions traced per query:** Inspecting every `PASS -> FAIL` query (`phase3_comparisons.json`) confirmed that running `parse_query_filters` *after* LLM query rewriting dropped explicit date anchors (`test_temporal_030` Dec 6, `test_temporal_038` Dec 1) and exposed `test_inj_003` (`Saudi Arabia` -> `South Africa`) and `test_inj_009` (`South Korea` -> `Kyrgyzstan`) to rewrite distraction.

### 4. Inputs (data sources and volumes, configuration, versions)
- **Snapshot & split:** Frozen `snap_20261209` (`3,273` chunks) & `golden_v1.0.0` (`90` DEV / `210` TEST, `0` doc overlap).
- **Models & schema:** `BAAI/bge-small-en-v1.5` (`384`-d), `BAAI/bge-reranker-base` ONNX (`fastembed`), `gemini-3.5-flash-lite` + `gemini-3.1-flash-lite`, `matplotlib 3.11.2`, migration `0003_contextual_headers.sql` (`+7,741,440` bytes contextual indexes).

### 5. Engineering change implemented (files, parameters, security guards — and why each)
- **Deterministic parser & dual ACL retrievers (`src/gdelt_intel/retrieval/{query_parser,sparse,dense,hybrid}.py`):** Resolved dates/ISO2 codes using `data/reference/countries.json` (`"Georgia"`/`"Congo"` ambiguity safe fallback); enforced SQL `tenant_id` / `access_role` predicates inside `tenant_tx` before `LIMIT` across both `dense_retrieve` and `fts_retrieve` (`ts_rank_cd(tsv, q, 32)` + salient-OR fallback + `2026` date relaxation when hits `< 3`); combined rankings via pure deterministic `rrf_fuse(..., k=60)`.
- **Cross-encoder reranker, token budget packer & configurable `v0.2c` (`reranker.py`, `budget.py`, `pipelines/hybrid_rag.py`):** Rescored fused top-20 -> top-5 in worker threads; truncated overflowing chunks at sentence boundaries inside `2,500` tokens (`50`-chunk MAE vs Gemini 64.96<!--[src:reports/retrieval/phase3_tokenizer_error.json#mae_tokens]--> tokens); added `enable_query_rewrite` with `SingleQueryRewrite` (`no extra="forbid"` for Gemini schema compatibility) and `ef_search=160` + `iterative_scan=relaxed_order`.
- **Ablation, canary & comparison harnesses (`evals/{run_ablations,run_canary_probes,run_eval}.py`, `scripts/{backfill_ctx_headers,build_phase3_comparison,gates/phase_3}.*`):** Automated DEV ablations `A–G`, `hnsw_sweep.png`, `1,080`-probe hybrid RBAC check, and `v0.2c` DEV error-analysis export.

### 6. Outputs and artifacts (paths)
- `evals/results/v0.2{a_hybrid_rrf,b_hybrid_rerank,c_tuned_rag}{,_dev}__*.json` + `evals/results/per_query/*.jsonl`
- `reports/retrieval/{phase3_tokenizer_error,phase3_ctx_backfill,phase3_ann_sweep,phase3_ablations_dev,phase3_v02b_vs_v02a,phase3_v02c_vs_v02b,phase3_comparisons}.json` & `reports/retrieval/ablations/arm_*.json`
- `reports/figures/hnsw_sweep.png`, `reports/security/phase3_canary_probes.json`, `evals/error_analysis/v0.2c/*`, `reports/error_analysis/v0.2c_taxonomy.json`, `docs/adr/ADR-004-retrieval-configuration.md`, `docs/learning/phase-03-retrieval-quality.md`, `reports/env/phase3_test_summary.json`.

### 7. Measured results (`golden_v1.0.0` TEST `n=210` & DEV ablations)
| Variant | Recall@5 | Hit@5 | MRR@10 | Abstention Acc. | RBAC Leaks | Latency p50 / p95 | Cost / 1K |
|---|---:|---:|---:|---:|---:|---|---:|
| `v0.1` Naive Dense | 0.408<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> | 0.462<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.hit_at_5]--> | 0.312<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.mrr_at_10]--> | 98.0%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_leak_count]--> | 712.6 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p50]--> / 1,032.5 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p95]--> | $0.65<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.cost_usd_per_1k_queries]--> |
| `v0.2a` Hybrid RRF | 0.446<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.recall_at_5]--> | 0.538<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.hit_at_5]--> | 0.387<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.mrr_at_10]--> | 100.0%<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.rbac_leak_count]--> | 717.5 ms<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.latency_ms.p50]--> / 1,053.8 ms<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.latency_ms.p95]--> | $0.56<!--[src:evals/results/v0.2a_hybrid_rrf__2026-12-09T21-51-27Z.json#metrics.cost_usd_per_1k_queries]--> |
| `v0.2b` Hybrid + Rerank | 0.504<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> | 0.600<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.hit_at_5]--> | 0.383<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.mrr_at_10]--> | 100.0%<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.rbac_leak_count]--> | 4,711.9 ms<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.latency_ms.p50]--> / 8,288.7 ms<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.latency_ms.p95]--> | $0.45<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.cost_usd_per_1k_queries]--> |
| `v0.2c` Tuned (+Rewrite/Prefix/`ef160`) | 0.450<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.recall_at_5]--> | 0.523<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.hit_at_5]--> | 0.339<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.mrr_at_10]--> | 100.0%<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.rbac_leak_count]--> | 7,307.2 ms<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.latency_ms.p50]--> / 10,299.5 ms<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.latency_ms.p95]--> | $0.54<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.cost_usd_per_1k_queries]--> |

- Tests & security: 150<!--[src:reports/env/phase3_test_summary.json#tests_passed]--> automated tests passing at 87.80%<!--[src:reports/env/phase3_test_summary.json#coverage_percent]--> coverage; 1,080<!--[src:reports/security/phase3_canary_probes.json#total_probes]--> hybrid RBAC canary probes with 0<!--[src:reports/security/phase3_canary_probes.json#leak_count]--> leaks.

### 8. Difficulties and how I resolved them
- Removed `ConfigDict(extra="forbid")` on rewrite schemas so Gemini `response_schema` accepted them (`400` `additionalProperties` error resolved).
- Forced HNSW scans in Arm G's `0.98%` filter slice after proving PostgreSQL's optimizer bypassed HNSW for `Seq Scan` at `n = 3,273` rows.
- Diagnosed and documented the `v0.2c` DEV->TEST rewrite generalization gap honestly rather than re-tuning after viewing TEST metrics.

### 9. Decisions and alternatives rejected
- **ADR-004:** Accepted Arms `A` (prefix), `C1` (rewrite), and `G` (`ef=160` + `relaxed_order`); rejected Arms `B` (contextual headers, neutral Recall@5, `+7.74 MB`), `C3` (dominated), `D` (HyDE, CI straddles `0`), `E` (depth-50 `23.09 s p95`), and `F` (`k in {10,30,100}`, zero change). Marked `H` / `I` as `"not tested"`.

### 10. Trade-offs, risks and limitations (honest)
- CPU ONNX cross-encoder inference takes `5.67–6.14 s` median (`70.84%–77.88%` of non-empty query latency), making candidate depth `> 20` impractical without GPU or INT8 optimization.
- Single-pass `v0.2` pipelines still abstain heavily on `multi_hop` (`29–32 / 35` TEST queries) — multi-step sub-query decomposition is scheduled for Phase 5.

### 11. 100× scale evolution
- At 50M chunks, deploy ONNX/TensorRT cross-encoder serving behind a dedicated worker pool, partition HNSW by date/tenant, run `parse_query_filters` strictly pre-rewrite, and evaluate `ParadeDB pg_search` BM25 (`Arm H`).

### 12. What I learned
- A `95% CI` gain on `n = 56` DEV queries can still regress on `n = 130` TEST when rewrite transforms break downstream exact-date regexes or interact with adversarial prompts — validating end-to-end generalization on a sealed TEST split caught what DEV alone hid.

### 15. Next steps and open questions
- **Phase 4 (`MCP 2026-07-28` server):** Build the stateless MCP server (`8001`), OAuth 2.1 resource-server verifier, pinned tool manifests, Fail-closed Redis rate limit, and hand-written MCP client reusing the proven `v0.2b` un-rewritten retrieval core.

---

## Entry #05 — Phase 4: Secure Stateless MCP `2026-07-28` Tool Server (`v0.3.0`)
- **Date:** `2026-12-10` · **Branch:** `phase-4-mcp-server` -> `main` (`tag phase-4-done`) · **ADR:** [ADR-005](adr/ADR-005-mcp-server-architecture.md)

### 1. Goal & Scope
Expose ACL-safe `hybrid_search` and structured `query_event_metrics` behind a strictly stateless FastAPI JSON-RPC `2.0` (`MCP 2026-07-28`) tool server, down-scoped OAuth 2.1 token exchange, Redis-backed rate limiting, >4 KB `artifacts` offloading, append-only `audit_log` recording, and a manifest-verifying `MCPClient` (`§P4.0–§P4.11`).

### 2. Design Choice (`ADR-005`)
Built a hand-rolled stateless FastAPI JSON-RPC `2.0` server + `httpx.AsyncClient`-based `MCPClient` instead of wrapping the heavy session-oriented `mcp` Python SDK (`not installed` in lockfile), giving explicit header-vs-body parity (`MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`), zero `initialize` handshake, strict per-instance statelessness, and direct ASGI round-robin testing.

### 3. Security Controls & Hardening Implemented
- **Out-of-band Auth & Exchange (`src/gdelt_intel/auth/{tokens,exchange}.py`):** Added `VerifiedTokenClaims` + `max_ttl_sec` check (`<= 300 s`) and RFC 8693-style `exchange_api_to_mcp_token` converting `aud="api://..."` tokens into down-scoped `aud="mcp://..."` tokens with explicit `MCP_SUPPORTED_SCOPES`.
- **Two Read-Only Strict-Typed Tools (`src/gdelt_intel/mcp_server/tools.py`):** `hybrid_search` (ADR-004 `rrf_k=60`, `ef_search=160`, `iterative_scan=relaxed_order`) and `query_event_metrics` (`_METRICS_SQL_BY_GROUP` static SQL over GDELT `events`), both with `ConfigDict(extra="forbid")` and zero identity parameters; manifest pinned in `config/tools.lock.json` (`197915e6349634717f067e49c26568944f34d300340d3be0ed0645725312bce6`).
- **Rate Limits, Timeouts, Offload & Audit (`policy.py`, `artifact_store.py`, `audit.py`, `0004_audit_mcp_columns.sql`):** Fixed-window Redis rate limiter (`limit // 4` stricter in-memory fallback on Redis outage), `asyncio.timeout(mcp_tool_timeout_sec)`, `> 4096` B payload offloading into `artifacts` with valid-JSON `<= 1024` B previews and zero-oracle `resources/read`, and hashed allow/deny rows in append-only `audit_log`.

### 4. Verification Results
- **Security suite (`reports/security/mcp_suite_20261210T042854Z.json`):** 32<!--[src:reports/security/mcp_suite_20261210T042854Z.json#summary.passed]--> of 32<!--[src:reports/security/mcp_suite_20261210T042854Z.json#summary.total]--> adversarial tests passing (100% pass rate across auth, protocol headers, SQLi control parity, bounds, timeouts, rate limits/Redis fallback, artifact zero-oracle/offload, manifest tamper, audit immutability, two-instance statelessness, and canary probes).
- **200-call warm latency benchmark (`gdelt_rag_eval`, `reports/mcp/latency_20261210T042951Z.json`):** `hybrid_search` (`100` calls): `p50` 21.58 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.p50_ms]-->, `p95` 24.718 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.p95_ms]-->, offload rate 0.66<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.offload_rate]--> (`max` 10826<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.payload_bytes_max]--> B); `query_event_metrics` (`100` calls): `p50` 2.288 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.query_event_metrics.p50_ms]-->, `p95` 2.864 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.query_event_metrics.p95_ms]-->, 0<!--[src:reports/mcp/latency_20261210T042951Z.json#total_errors]--> errors.
- **Full suite & coverage:** 188<!--[src:reports/env/phase4_test_summary.json#tests_passed]--> passed at 87.75%<!--[src:reports/env/phase4_test_summary.json#coverage_percent]--> coverage.

### 5. Honest Trade-Offs & Next
- Synchronous `hybrid_search` skips CPU `bge-reranker-base` ONNX inference by default on `:8001` because CPU cross-encoding (`~5.7 s` `p50` in Phase 3) exceeds `mcp_tool_timeout_sec = 5.0 s`; `create_mcp_app(reranker=CrossEncoderReranker())` enables full reranking whenever GPU/INT8 inference or higher budgets are configured.
- **Next (Phase 5):** Build the bounded LangGraph agent harness (`plan_tools` before untrusted reads, strict msgpack state, deterministic sanitizer/guardrails, AG-UI SSE streaming, and demo web UI).


---

## Entry #06 — Phase 5: Bounded Agentic Harness, Guardrails, AG-UI & Demo UI (`v0.3.1`)
- **Date:** `2026-12-10` · **Branch:** `phase-5-agentic-harness` -> `main` (`tag phase-5-done`) · **ADR:** [ADR-006](adr/ADR-006-agentic-harness-design.md)

### 1. Goal & Scope
Build the bounded `LangGraph` agentic harness (`plan_tools` -> MCP `:8001` retrieval -> guardrail abstain gate -> verified synthesis -> deterministic sanitizer), Postgres strict-msgpack checkpointing under `app_checkpoint`, AG-UI verify-then-stream SSE endpoint (`/stream`), local vanilla-JS Demo UI (`/ui`), simulated multi-turn harness, DEV abstention threshold sweep, full `v0.3` evaluation (`§P5.0–§P5.12`), and full OWASP Top 10 LLM (`LLM01–LLM10`) + Agentic (`ASI01–ASI10`) control mapping.

### 2. Design Choice (`ADR-006`)
Implemented a deterministic 13-node bounded `LangGraph` `StateGraph` (`max_rounds = 4`, `max_tool_calls = 6`) that freezes the planned tool action **before** untrusted retrieved text ever enters LLM prompt context (`CaMeL`-style Plan-Then-Execute + `plan_locked` immutability), stores only primitive metadata and chunk/event IDs inside `AgentState` (`S9`), binds `verify_citations` solely to authenticated evidence IDs, and validates all outputs through `sanitize_output`.

### 3. Security Controls, State & Streaming Implemented
- **Prompt & Indirect Injection Defence (`src/gdelt_intel/agent/injection.py`, `sanitize.py`):** Pre-read + in-context injection pattern detectors with untrusted chunk delimiters, deterministic HTML/SVG/URL/markdown-image stripping and secret/SQL-leak redaction in `sanitize_output`, plus length caps and canonical-ID citation verification (`verify_citations`).
- **Least-Privilege Checkpointing (`db/migrations/0005_langgraph_checkpoints.sql`, `src/gdelt_intel/agent/checkpoint.py`):** Dedicated migration runs as `app_owner` (since `app_checkpoint` has zero DDL rights in `db/roles.sql`) to pre-seed `checkpoint_migrations` `0..9` and checkpoint tables; Python binds `JsonPlusSerializer(allowed_msgpack_modules=None, pickle_fallback=False)` explicitly with `LANGGRAPH_STRICT_MSGPACK=true` and re-hydrates verified `auth_ctx` from the incoming JWT on crash resume rather than trusting stored checkpoint state (`S9`/`ASI03`).
- **AG-UI Verify-Then-Stream & Demo UI (`src/gdelt_intel/api/agui_stream.py`, `main.py`, `web/index.html`):** `/stream` emits AG-UI lifecycle events (`RUN_STARTED`, `STEP_STARTED`/`FINISHED`, `TOOL_CALL_*`, `TEXT_MESSAGE_*`, `CUSTOM(name="run_summary")` with server-side `timing`), `X-Accel-Buffering: no`, `15 s` heartbeat pings, client-disconnect cancellation, and concurrency backpressure (`429 Retry-After`). Local-only `/ui` and `/dev/token` (`APP_ENV=local` 404 gate) render strictly with `.textContent` (zero `.innerHTML`, zero CDN assets).

### 4. DEV Threshold Sweep & Simulated Multi-Turn Harness
- **DEV Abstention Sweep (`evals/tune_abstain_threshold.py`, `reports/evals/phase5_abstain_sweep_dev.json`):** Because `BAAI/bge-reranker-base` logits and MCP RRF scores cluster in `0.0003–0.4`, linear `[0.05..0.95]` missed the operating regime; sweeping log-spaced `[0.0001..0.90]` on DEV (`n =` 90<!--[src:reports/evals/phase5_abstain_sweep_dev.json#n]-->) selected `ABSTAIN_RERANK_THRESHOLD =` 0.002<!--[src:reports/evals/phase5_abstain_sweep_dev.json#chosen_tau]--> with DEV non-RBAC `abstention_accuracy =` 90.0%<!--[src:reports/evals/phase5_abstain_sweep_dev.json#chosen_metrics.abstention_accuracy]--> and `false_abstention_rate =` 8.93%<!--[src:reports/evals/phase5_abstain_sweep_dev.json#chosen_metrics.false_abstention_rate]--> (`<= 10%` constraint met).
- **Simulated Conversations (`evals/run_simulated.py`, `reports/evals/phase5_simulated_v03.json`):** Executed 20<!--[src:reports/evals/phase5_simulated_v03.json#total_conversations]--> multi-turn scenarios (`100%` pass rate — 20<!--[src:reports/evals/phase5_simulated_v03.json#passed_conversations]--> passed, `tool_call_accuracy =` 1.0<!--[src:reports/evals/phase5_simulated_v03.json#tool_call_accuracy]-->, `trajectory_validity =` 1.0<!--[src:reports/evals/phase5_simulated_v03.json#trajectory_validity]-->, `rbac_leak_count =` 0<!--[src:reports/evals/phase5_simulated_v03.json#rbac_leak_count]-->).

### 5. Locked TEST Evaluation (`v0.3`), TTFT & Security Verification
- **Locked TEST (`n =` 210<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#dataset.n]-->):** `Recall@5` 0.453846<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.recall_at_5]-->, `Hit@5` 0.553846<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.hit_at_5]-->, `MRR@10` 0.345385<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.mrr_at_10]-->, `Faithfulness (RG)` 96.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.faithfulness_corrected]-->, `Citation Validity` 100.0%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.citation_validity]-->, `Abstention Acc` 100.0%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.abstention_accuracy]-->, `False Abstention` 39.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.false_abstention_rate]-->, `RBAC Leaks` 0<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.rbac_leak_count]-->, latency `p50` 3,338.65<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.latency_ms.p50]--> ms / `p95` 8,785.64<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.latency_ms.p95]--> ms, $0.50<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.cost_usd_per_1k_queries]--> per `1K` queries, `mean_rounds` 2.057<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#agent_stats.mean_rounds]-->.
- **TTFT & Security:** Measured `/stream` verify-then-stream overhead 930.89<!--[src:reports/evals/phase5_ttft_v03.json#verify_gate_overhead_ms.p50]--> ms (`p50`) / 1,623.19<!--[src:reports/evals/phase5_ttft_v03.json#verify_gate_overhead_ms.p95]--> ms (`p95`) across 8<!--[src:reports/evals/phase5_ttft_v03.json#sample_n]--> queries (`reports/evals/phase5_ttft_v03.json`); faithfulness judge recheck 29<!--[src:reports/judge_validation/faithfulness_v1_recheck.json#tp]--> TP / 1<!--[src:reports/judge_validation/faithfulness_v1_recheck.json#tn]--> TN (`TPR =` 1.0<!--[src:reports/judge_validation/faithfulness_v1_recheck.json#tpr]-->); agent security suite 28<!--[src:reports/security/agent_suite_20261210T054940Z.json#summary.passed]--> of 28<!--[src:reports/security/agent_suite_20261210T054940Z.json#summary.total]-->; pytest suite 222<!--[src:reports/env/phase5_test_summary.json#tests_passed]--> passed at 87.32%<!--[src:reports/env/phase5_test_summary.json#coverage_percent]--> coverage.

### 6. Honest Trade-Offs & Next
- TEST `false_abstention_rate` rose to 39.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.false_abstention_rate]--> (`23` of `35` `multi_hop` queries abstained) because synchronous `:8001` MCP search disables slow CPU reranking while the strict synthesis guardrail abstains when second-hop evidence is absent, raising faithfulness to 96.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.faithfulness_corrected]--> and `Hit@5` on `multi_hop` to 74.3%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#by_category.multi_hop.hit_at_5]-->.
- **Next (Phase 6 `v0.4`):** Add partition-isolated Redis semantic cache (`date_window`, `filters_hash`, `tenant_epoch`), full OpenTelemetry GenAI & MCP tracing with content capture off, SLOs, Locust load tests, and fault-injection drills.


---

## Entry #07 — Phase 6: Partitioned Semantic Cache, OTel GenAI/MCP, SLO Backpressure, Load & Fault Matrix (`v0.4.0`)
- **Date:** `2026-12-13` · **Branch:** `phase-6-cache-otel-load` -> `main` (`tag phase-6-done`) · **ADR:** [ADR-007](adr/ADR-007-semantic-cache-and-observability.md)

### 1. Goal & Scope
Eliminate redundant repeat-query latency and LLM spend behind a tenant-, role-, temporal-, filter-, and deletion-isolated Redis semantic cache (`S7`); emit unified W3C-traced OpenTelemetry GenAI & MCP spans + Prometheus metrics with content capture strictly OFF (`S10`); define explicit SLOs + backpressure (`ConcurrencyGate`, Redis `TenantTokenBucket`, `ResilientLLMClient`); benchmark capacity under Mode A (`fake_llm`) and Mode B (`real_llm`); prove graceful recovery across 6 injected faults; and verify quality + exact answer identity under locked `TEST` (`§P6.0–§P6.9`).

### 2. Design Choice (`ADR-007`)
Partitioned Redis Hashes **before** NumPy `float16` cosine lookup (`sc:v1:{tenant}:{role}:{date_from}..{date_to}:{filters_hash}:{epoch}`), resolving relative phrases (`"yesterday"`) first inside `parse_intent_node` and verifying live chunk visibility inside `tenant_tx` on every hit (`outcome="evict"` on stale chunks). Chose asymmetric failure semantics: **fail-open** (`_RedisCircuitBreaker`) for the semantic cache vs **fail-stricter** (`limit // 4` in-memory bucket) for rate limiting.

### 3. Problems Found & Resolved During Build/Verification
- **Entity-swap near-misses broke naive `0.94` cache threshold:** `BAAI/bge-small-en-v1.5` float16 embeddings scored same-partition entity swaps up to 0.977626<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#score_summary.same_partition_miss_max]-->; raised `SEMANTIC_CACHE_THRESHOLD` to 0.98<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_threshold]--> (`fp =` 0<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.fp]-->, paraphrase recall 64.17%<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.recall]-->).
- **`mcp_down` fault drill uncovered a real LangGraph infinite-loop bug (`src/gdelt_intel/agent/nodes.py`):** `grade_evidence_node` ignored prior `state["abstained"]` (`"tool_server_unavailable"`) from `call_mcp_tools_node` and rewrote it to `no_results_retry`, triggering `GraphRecursionError`. Added an immediate `if state.get("abstained"):` guard and regression test `test_full_graph_terminates_cleanly_on_mcp_down` (`tests/unit/test_backpressure.py`).

### 4. Measured Phase 6 Results
- **Locked `TEST` (`n =` 210<!--[src:evals/results/v0.4_nocache__2026-12-13T03-39-30Z.json#dataset.n]-->):** `v0.4_nocache` stayed within 95% CI of `v0.3` (`Recall@5` delta -0.003846<!--[src:reports/evals/phase6_cache_quality.json#nocache_vs_v03_paired.recall_at_5_delta]-->, `Hit@5` McNemar `p =` 1.0<!--[src:reports/evals/phase6_cache_quality.json#nocache_vs_v03_paired.hit_at_5_mcnemar_p]-->). Warm cache hit 61<!--[src:reports/evals/phase6_cache_quality.json#cache_hits]--> of 78<!--[src:reports/evals/phase6_cache_quality.json#seeded_answer_count]--> seeded answers (`78.21%`) at `identity_match_rate =` 1.0<!--[src:reports/evals/phase6_cache_quality.json#identity_match_rate]--> and 0<!--[src:reports/evals/phase6_cache_quality.json#rbac_leak_count]--> leaks, cutting cache-hit `p50` / `p95` to 811.02<!--[src:reports/evals/phase6_cache_quality.json#cache_hit_latency_ms.p50]--> / 986.31<!--[src:reports/evals/phase6_cache_quality.json#cache_hit_latency_ms.p95]--> ms and 30%-repeat cost by 25.51%<!--[src:reports/evals/phase6_cache_quality.json#cost_reduction_30pct_repeat_pct]--> ($0.35327<!--[src:reports/evals/phase6_cache_quality.json#effective_cost_usd_per_1k_30pct_repeat]--> vs $0.47423<!--[src:reports/evals/phase6_cache_quality.json#cold_cost_usd_per_1k_queries]--> / 1K).
- **Load & Fault Matrix:** Mode A sustained 50<!--[src:evals/results/v0.4_load_fake_llm__2026-12-13T03-16-07Z.json#capacity_max_users]--> concurrent users (9.515<!--[src:evals/results/v0.4_load_fake_llm__2026-12-13T03-16-07Z.json#capacity_max_rps]--> RPS, `p95` 4,800.0<!--[src:evals/results/v0.4_load_fake_llm__2026-12-13T03-16-07Z.json#steps[3].latency_ms.p95]--> ms, `0%` errors); Mode B sustained 10<!--[src:evals/results/v0.4_load_real_llm__2026-12-13T03-18-07Z.json#capacity_max_users]--> users (1.281<!--[src:evals/results/v0.4_load_real_llm__2026-12-13T03-18-07Z.json#capacity_max_rps]--> RPS, `p95` 4,100.0<!--[src:evals/results/v0.4_load_real_llm__2026-12-13T03-18-07Z.json#steps[2].latency_ms.p95]--> ms, `0%` errors). All 6 fault drills passed (`docs/failure_mode_matrix.md`); pytest stands at 229<!--[src:reports/env/phase6_test_summary.json#tests_passed]--> passing tests and 87.0%<!--[src:reports/env/phase6_test_summary.json#coverage_percent]--> coverage.

### 5. Honest Trade-Offs & Next
- Because `parse_intent_node` currently runs before `cache_lookup_node` so relative dates and structured filters populate the partition key accurately, cache hits still incur one lightweight `Intent` LLM call (~$0.071029<!--[src:reports/evals/phase6_cache_quality.json#warm_hit_cost_usd_per_1k_queries]--> / 1K and ~`811 ms` `p50`). Adding a deterministic exact-match L0 bypass before `parse_intent_node` is straightforward later.
- **Next (Phase 7 `v0.5`):** Governance & data lifecycle — soft/hard delete propagation (`tenant_epoch` + audit), retention sweep, tamper-evident hash chain, backup/restore RTO/RPO drill, JWT `kid` key rotation, and zero-downtime embedding migration rehearsal.


---

## Entry #08 — Phase 7: Governance, Tamper-Evident Audit, Restore Drill & Zero-Downtime Embedding Migration (`v0.5.0`)
- **Date:** `2026-12-13` · **Branch:** `phase-7-governance-lifecycle` -> `main` (`tag phase-7-done`) · **ADR:** [ADR-008](adr/ADR-008-embedding-model-migration.md)

### 1. Goal & Scope
Implement full data lifecycle governance and operational readiness (`§P7.0–§P7.8`): PII scan/redact/reject on ingest, soft/hard delete propagating across PostgreSQL chunks, LangGraph checkpoints, and Redis cache (`tenant_epoch`) with measured SLA, retention sweeps preserving structured GDELT `events`, tamper-evident SHA-256 `audit_log` hash chaining verified by a dedicated `app_auditor` role, zero-downtime ES256 JWT `kid` rotation, tenant onboarding/offboarding CLIs, five operational runbooks + `SECURITY.md` Data Inventory, live cold `pg_dump`/`pg_restore` RTO/RPO rehearsal, and zero-downtime dual-column embedding migration (`BAAI/bge-small-en-v1.5` -> `BAAI/bge-base-en-v1.5`).

### 2. Design Choices (`ADR-008`, `SECURITY.md`)
- **Tamper-evident chaining without superuser extensions:** Used Postgres 18 built-in `sha256()` inside a `SECURITY DEFINER` `BEFORE INSERT` trigger (`0006_governance_and_audit_chain.sql`) hashing `json_build_array(...)::text` so `app_owner` applies migrations cleanly and Python's `compute_audit_row_hash` matches Postgres byte-for-byte.
- **No-blind-switch embedding upgrade:** Added `embedding_v2 vector(768)` + partial HNSW (`0007_embedding_v2.sql`), dual-write ingestion, and an `EMBEDDING_INDEX_VERSION` runtime cutover/rollback switch, letting paired bootstrap + McNemar evaluation on locked `TEST` govern promotion rather than dimension size alone.

### 3. Problems Found & Resolved During Build/Verification
- **Least-privilege `pg_dump` blocked on `checkpoint_migrations` (`0008_maint_dump_grants.sql`):** LangGraph's `AsyncPostgresSaver` created `checkpoint_migrations` outside the initial `app_maint` table grant loop, stalling `pg_dump`. Added idempotent migration `0008` granting `SELECT` on all current tables/sequences in `public` to `app_maint`.
- **Slow CPU backfill on mixed-length chunks:** Naive sequential chunk encoding of `BAAI/bge-base-en-v1.5` stalled past 10 minutes due to longest-sequence padding within unordered batches. Length-sorting chunks (`ORDER BY length(text) ASC`) with top-level per-batch commits completed 3,273<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#backfill.chunks_backfilled]--> chunks in 321.333<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#backfill.elapsed_sec]--> s (10.19<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#backfill.throughput_chunks_per_sec]--> chunks/s).
- **Checkpointed multi-turn abstention carryover (`src/gdelt_intel/agent/nodes.py`):** CI integration testing on an empty DB caught that when Turn 2 abstained on the same `thread_id` after deleting Turn 1's document, `input_guard_node` had not cleared `answer` / `plan` / `intent` / `data_as_of` and `finalize_node` could retain Turn 1's `citations`. Resetting all per-turn channels in `input_guard_node`, clearing `sentences` and `citations` whenever `abstained=True` in `finalize_node`, and adding `test_checkpointed_multiturn_abstention_does_not_leak_prior_answer` eliminated the carryover.

### 4. Measured Phase 7 Results
- **Governance & Lifecycle SLA (`reports/governance/v0.5_governance_summary.json`):** Soft-delete un-retrievable in 8.77<!--[src:reports/governance/v0.5_governance_summary.json#deletion_sla.delete_to_invisible_ms]--> ms; hard-delete finished in 54.03<!--[src:reports/governance/v0.5_governance_summary.json#deletion_sla.hard_delete_ms]--> ms with 0<!--[src:reports/governance/v0.5_governance_summary.json#deletion_sla.checkpoint_text_leaks]--> checkpoint leaks and 1<!--[src:reports/governance/v0.5_governance_summary.json#deletion_sla.pii_redaction_count]--> PII redaction. Retention removed 4<!--[src:reports/governance/v0.5_governance_summary.json#retention.artifacts_deleted]--> artifacts (`events_preserved = true`); `app_auditor` verified 5<!--[src:reports/governance/v0.5_governance_summary.json#audit_chain.hashed_rows]--> chained rows across 3,634<!--[src:reports/governance/v0.5_governance_summary.json#audit_chain.total_rows]--> rows (`intact = true`). Dual-`kid` overlap + retirement passed; post-drill 25<!--[src:reports/governance/v0.5_governance_summary.json#smoke_eval_25.queries_n]-->-query smoke eval hit `Recall@5` 0.525<!--[src:reports/governance/v0.5_governance_summary.json#smoke_eval_25.recall_at_5]--> and 0<!--[src:reports/governance/v0.5_governance_summary.json#smoke_eval_25.rbac_leak_count]--> leaks.
- **Cold Restore Drill (`reports/governance/restore_drill_20261213T043809Z.json`):** Dumped 13.933<!--[src:reports/governance/restore_drill_20261213T043809Z.json#dump_size_mb]--> MB in 1.414<!--[src:reports/governance/restore_drill_20261213T043809Z.json#dump_duration_sec]--> s; restored cleanly in **RTO** 3.472<!--[src:reports/governance/restore_drill_20261213T043809Z.json#rto_sec]--> s with 0<!--[src:reports/governance/restore_drill_20261213T043809Z.json#canary_leak_count]--> leaks across 1,080<!--[src:reports/governance/restore_drill_20261213T043809Z.json#canary_probes_n]--> canary probes.
- **Embedding Migration Decision ([ADR-008](adr/ADR-008-embedding-model-migration.md)):** `v2` improved `Recall@5` by +0.026923<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#paired_delta_v2_vs_v1.recall_at_5_delta]--> (`95%` CI spans `0.0`, McNemar `p =` 0.453125<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#paired_delta_v2_vs_v1.hit_at_5_mcnemar_p]-->) while adding +14.65175<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#paired_delta_v2_vs_v1.latency_ms_delta]--> ms mean latency and +20.537<!--[src:reports/governance/embedding_migration_20261213T045803Z.json#storage_delta_mb]--> MB storage — rolled back cleanly to `v1` (`decision = rollback_keep_v1`). Suite reaches 236<!--[src:reports/env/phase7_test_summary.json#tests_passed]--> tests at 86.72%<!--[src:reports/env/phase7_test_summary.json#coverage_percent]--> coverage.

### 5. Honest Trade-Offs & Next
- Keeping `embedding_v2` populated in `chunks` adds `+20.54 MB` on disk until a future drop migration if `v2` is never promoted, in exchange for instantaneous rollback safety during cutover windows.
- **Next (Phase 8 `v1.0`):** Cloud deployment, multi-stage hardened Docker image, GCP Terraform IaC (`cloud_run`, `cloud_sql`, `memorystore`, `artifact_registry`, `secret_manager`, `iam`, `monitoring`), and GitHub Actions CI/CD release gate.


---

## Entry #09 — Phase 8: Hardened Container, GCP Terraform IaC, FinOps & CI/CD Regression Gate (`v1.0.0`)
- **Date:** `2026-12-13` · **Branch:** `phase-8-cloud-iac-cicd` -> `main` (`tag phase-8-done`) · **ADR:** [ADR-009](adr/ADR-009-cloud-finops-and-aws-parity.md)

### 1. Goal & Scope
Package `gdelt-intel-rag` as a hardened non-root multi-stage Docker image (`api`, `mcp`, `ingest`, `migrate`), add Cloud Run service-to-service IAM ID-token support (`X-Serverless-Authorization`), provision complete scale-to-zero GCP infrastructure in Terraform (`infra/terraform/`, `bootstrap/`) validated via `fmt`, `validate`, `tflint`, and `trivy config` (`DEV-004` defers live `apply` with billing), implement an automated PR CI regression gate backed by a compact committed fixture + 1,080 canary probes + Trivy/Syft SBOM, prove merge blocking on a throwaway RBAC regression branch (`demo/regression-gate-proof`), and wire keyless WIF canary rollout (`deploy.yml`).

### 2. Design Choices (`ADR-009`)
- **Two-layer Cloud Run IAM + MCP JWT:** `gdelt-intel-mcp` deploys with `INGRESS_TRAFFIC_INTERNAL_ONLY` and `roles/run.invoker` granted exclusively to `api-sa`; `MCPClient` attaches Google OIDC tokens via `X-Serverless-Authorization` while keeping tenant/role MCP JWTs in `Authorization`.
- **Keep exact evaluated FP32 reranker:** Keeping `BAAI/bge-reranker-base` baked offline keeps OCI compressed transfer size at 1,228.8<!--[src:reports/deploy/image_20261213T074352Z.json#compressed_content_mb]--> MB (`< 1.5 GB`) while guaranteeing identical abstention thresholds (`0.002`) vs `v0.3`/`v0.4` locked `TEST`.

### 3. Problems Found & Resolved During Build/Verification
- **Runtime missing `data/reference/` inside container:** `.dockerignore` initially ignored all of `data/`, causing `parse_query_filters()` -> `load_reference_tables()` to raise `FileNotFoundError` (`503` on first container `/query`). Whitelisted `!data/reference` and added `COPY data/reference` to `Dockerfile`.
- **Gitleaks false positive on Debian Python base layer `GPG_KEY`:** `docker history` in `image_20261213T074352Z.json` included the public CPython release PGP fingerprint from `python:3.12-slim`. Added scoped `regexTarget = "line"` allowlist in `.gitleaks.toml` and scrubbed `GPG_KEY=` inside `scripts/deploy/record_image_report.py`.

### 4. Measured Phase 8 Results
- **Container Smoke & Cold Start (`reports/deploy/container_smoke_20261213T074805Z.json`):** `UID` 10001<!--[src:reports/deploy/image_20261213T074352Z.json#uid]-->; 10<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#cold_start.runs]--> cold container restarts measured `p50` 3,151.11<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#cold_start.latency_ms.p50]--> ms / `p95` 3,798.31<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#cold_start.latency_ms.p95]--> ms; 50<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#warm_queries.queries_n]--> warm DEV queries hit 0<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#warm_queries.errors]--> errors (`p50` 2,196.43<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#warm_queries.latency_ms.p50]--> ms, `p95` 3,110.36<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#warm_queries.latency_ms.p95]--> ms) and 0<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#canary_probe.leak_count]--> canary leaks.
- **Terraform, CI Gate & Regression Proof:** `fmt`, `validate`, `bootstrap validate`, `tflint`, and `trivy config` exited 0<!--[src:reports/deploy/terraform_validation_20261213T074759Z.json#checks.trivy_config_high_critical.exit_code]--> (`17` HCL files, `0` misconfigurations). CI baseline (`evals/results/ci_smoke_baseline.json`) hit `Recall@5` 0.76<!--[src:evals/results/ci_smoke_baseline.json#retrieval.recall_at_5]--> and 0<!--[src:evals/results/ci_smoke_baseline.json#rbac_leak_count]--> leaks across 1,080<!--[src:evals/results/ci_smoke_baseline.json#canary_probes_n]--> probes; weakening ACL/RLS on `demo/regression-gate-proof` failed CI run `49085751125` (5<!--[src:reports/deploy/regression_gate_demo.json#tests_failed]--> RBAC/RLS/security failures). Test suite reaches 244<!--[src:reports/env/phase8_test_summary.json#tests_passed]--> passing tests at 86.69%<!--[src:reports/env/phase8_test_summary.json#coverage_percent]--> coverage.

### 5. Honest Trade-Offs & Next
- Cloud infrastructure is verified statically and via local Docker containers rather than live billed GCP resources (`DEV-004`), ready for one-command human apply via `infra/README.md`.
- **Next (Phase 9 `v1.1`):** GDELT specialization — dedicated `timeline` intent with progressive `timeline_entry` AG-UI events, SQL-derived `timeline_v1.0.0` benchmark (`Kendall tau`, date accuracy), freshness SLO reporting, real-use trace open coding (L3), and outside review.

---

## Entry #10 — Phase 9: GDELT Timelines, Freshness SLO, L3 Trace Analysis & Audit Concurrency Fix (`v1.1.0`)
- **Date:** `2026-12-13` · **Branch:** `phase-9-gdelt-timelines-freshness` -> `main` (`tag phase-9-done`) · **Review:** [review-2026-12-13](reviews/review-2026-12-13.md)

### 1. Goal & Scope
Turn `gdelt-intel-rag` from static RAG over historical dumps into an observable event-intelligence platform (`§P9`): dedicated `timeline` planning + `±1 day` GDELT UTC lag verification + progressive AG-UI `timeline_entry` SSE events, a deterministic SQL-derived `40`-query `timeline_v1.0.0` benchmark (`Kendall tau` + `date_accuracy`), `>= 48h` `DATEADDED -> ingested_at` freshness SLO reporting with answer stale warnings, `>= 100` real-use L3 traces with Round-2 error coding and one measured fix, and an adversarial peer review (`DEV-005`).

### 2. Design Choices
- **Bounded Round-2 Timeline Bucket Sampling (`src/gdelt_intel/agent/nodes.py`):** `plan_tools_node` schedules `query_event_metrics(group_by="day")` in Round 1; `call_mcp_tools_node` derives up to `3` evenly spaced per-day `hybrid_search` calls strictly from the integer bucket counts (never from snippet text, preserving `S5`), while `rerank_and_compact_node` applies `_round_robin_by_date` up to `10` chunks so multi-day coverage survives truncation.
- **Verify-Then-Emit Progressive `timeline_entry` (`guardrails.py`, `nodes.py`, `agui_stream.py`):** `verify_citations` checks every `TimelineEntry.date` against its cited chunk `event_date` within `±1 day` (`TIMELINE_DATE_LAG_DAYS=1`), sorts entries chronologically, and drops/abstains unverified items; `sanitize_output_node` strips HTML/images/URLs/canaries and only then emits `CUSTOM` (`name="timeline_entry"`) frames progressively to the UI (`web/index.html`).

### 3. Problems Found & Resolved During Build/Verification
- **Polymorphic `CitationResponse` JSON truncation (`23/105` L3 traces, `2/8` DEV items):** Exposing both `sentences` and `timeline_entries` on `CitationResponse` caused Gemini to populate both simultaneously, hijacking `30` non-timeline traces (`unexpected_timeline_mode_on_lookup`) and truncating JSON mid-string at `600`/`900` output tokens (`provider_unavailable`). Enforcing mutual-exclusion prompts (`timeline_entries=[]` vs `sentences=[]`), narrowing `verify_citations` auto-timeline routing (`not response.sentences`), and raising budgets to `1000`/`1600` eliminated all 23<!--[src:evals/results/v1.1_fix_delta__20261213T084958Z.json#l3_truncated_subset.before_truncation_count]--> retested truncations (`0` / 23<!--[src:evals/results/v1.1_fix_delta__20261213T084958Z.json#l3_truncated_subset.n_retested]-->).
- **PostgreSQL `audit_log` hash-chain race under parallel timeline tool calls (`db/migrations/0009_audit_chain_lock_fix.sql`):** Running `asyncio.gather` across concurrent MCP `hybrid_search` calls exposed an ID-vs-lock race in migration `0006`: `BIGSERIAL` assigned `NEW.id` before `pg_advisory_xact_lock(71071071)`, allowing two concurrent inserts (`5473`/`5474`) to commit out of `id` order and break `ORDER BY id ASC` verification. Updating `audit_log_hash_chain_fn()` in migration `0009` to compute `NEW.id := v_last_id + 1` inside the advisory lock (+ syncing `audit_log_id_seq`) and adding a 12-connection concurrency integration check guarantees strict sequential ordering.

### 4. Measured Phase 9 Results
- **Timeline Benchmark (`timeline_v1.0.0`, `40` SQL-derived queries):** Fix dropped DEV `false_abstention_rate` from 0.25<!--[src:evals/results/v1.1_timeline_dev__20261213T083646Z.json#metrics.false_abstention_rate]--> to 0.0<!--[src:evals/results/v1.1_timeline_dev__20261213T084823Z.json#metrics.false_abstention_rate]--> and lifted `precision` (`0.75` -> 0.8542<!--[src:evals/results/v1.1_timeline_dev__20261213T084823Z.json#metrics.precision]-->). Locked single-shot `TEST` (`n =` 30<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#dataset.n_items]-->) achieved `date_accuracy =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.date_accuracy]-->, `kendall_tau =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.kendall_tau]-->, `citation_validity =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.citation_validity]-->, `abstention_accuracy =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.abstention_accuracy]-->, `window_precision =` 0.9167<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.window_precision]-->, `event_recall_at_n =` 0.3586<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.event_recall_at_n]-->, and `false_abstention_rate =` 0.0833<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.false_abstention_rate]--> (`2/24` trailing items throttled by the 120 RPM MCP limiter).
- **Freshness SLO (`reports/freshness/freshness_slo_20261213T083734Z.json`):** Verified 72.0<!--[src:reports/freshness/freshness_slo_20261213T083734Z.json#window_hours]--> contiguous hours (`288` ok slots, `missing_slot_rate =` 0.0<!--[src:reports/freshness/freshness_slo_20261213T083734Z.json#contiguous_slot_window.missing_slot_rate]-->, `stale_warning_verified = true`), with `DATEADDED -> ingested_at` tail `p50` `114.166 min` (114.166<!--[src:reports/freshness/freshness_slo_20261213T083734Z.json#live_incremental_lag_minutes.p50]-->). Full suite passes 248<!--[src:reports/env/phase9_test_summary.json#tests_passed]--> tests at 86.14%<!--[src:reports/env/phase9_test_summary.json#coverage_percent]--> coverage.

### 5. Honest Trade-Offs & Next
- Human daily use and external reviewer are recorded transparently under `DEV-005`; remaining improvements scheduled cleanly include separate timeline/lookup structured schemas, regex-based multi-turn metrics intent matching, and optional CAMEO `root_code` filtering on `hybrid_search`.
- **Next (Phase 10 `release`):** Staff-ready `README.md` with rendered architecture diagram (`docs/architecture.png`), `docs/release_gate.md`, verified `docs/resume_bullets.md` + `docs/interview_defense.md`, and final `v1.1.0` release tag.

---

## Entry #11 — Phase 10 Retrospective & Final Release Packaging (`v1.1.0`)
- **Date:** `2026-12-13` · **Branch:** `phase-10-packaging-release` -> `main` (`tags phase-10-done`, `v1.1.0`) · **Audit:** [release_gate.md](release_gate.md)

### 1. Summary of Release Packaging
Phase 10 transformed the repository into a clean 3-minute Staff engineering evaluation package: added `make demo` to `Makefile`, rendered the `200 DPI` four-trust-boundary diagram at `docs/architecture.png`, replaced the Phase 0 stub `README.md` with full benchmarks/security/protocol/quickstart documentation, completed `BENCHMARKS.md` (§15–§17), built the `8`-war-story & `15`-question docs/interview_defense.md, generated docs/resume_bullets.md + stripped docs/resume_bullets_clean.md, and closed the 15-item Diamond checklist in [docs/release_gate.md](release_gate.md).

### 2. Project-Wide Engineering Retrospective (`v0.0.1` -> `v1.1.0`)
1. **Measurement Instrumentation Before Optimization:** Calibrating `faithfulness_v2` on held-out DEV labels (`TPR =` 1.000<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tpr]--> / `TNR =` 1.000<!--[src:reports/judge_validation/faithfulness_v1.json#held_out.tnr]-->) and freezing `snap_20261209` prevented wasted tuning cycles and revealed real retrieval/generalization regressions (`v0.2b` vs `v0.2c` `Recall@5` 0.504<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> vs 0.450<!--[src:evals/results/v0.2c_tuned_rag__2026-12-10T00-08-40Z.json#metrics.recall_at_5]-->) without overfitting TEST.
2. **Real-Use Traces & Chaos Drills Catch Bugs Static Suites Miss:** Static unit/golden checks missed (a) `mcp_down` `GraphRecursionError`, (b) CI multi-turn checkpoint abstention carryover, (c) polymorphic `CitationResponse` JSON truncation (`23/105` L3 traces fixed to 0 / 23<!--[src:evals/results/v1.1_fix_delta__20261213T084958Z.json#l3_truncated_subset.n_retested]-->), and (d) the `audit_log` hash-chain concurrency race (`0009_audit_chain_lock_fix.sql`).
3. **Final Verification State:** 248<!--[src:reports/env/phase9_test_summary.json#tests_passed]--> passing tests (86.14%<!--[src:reports/env/phase9_test_summary.json#coverage_percent]--> coverage), 0<!--[src:evals/results/ci_smoke_baseline.json#rbac_leak_count]--> RBAC leaks across 1,080<!--[src:reports/security/phase3_canary_probes.json#total_probes]--> canary probes, `0` HIGH/CRITICAL Terraform/Trivy issues, and clean `claims.py verify`/`lint` + `gitleaks` gates across all documentation.



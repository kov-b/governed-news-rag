# Changelog

All notable changes to `gdelt-intel-rag` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]
### Added
- Claude as the default LLM through the official Anthropic Python SDK (`src/gdelt_intel/llm/claude.py`, `LLM_PROVIDER=anthropic`, with `LLM_MODEL=claude-opus-5-6`): structured outputs via `messages.parse`, explicit refusal handling with server-side fallback, effort control, thinking headroom on output caps, SDK-owned retries, and Claude prices in `config/pricing.yaml`. Gemini and Ollama remain selectable (ADR-010).
- An Agent Skill served by the MCP server through the MCP Skills extension (SEP-2640, Beta): `skills/list`, `skills/get` and `skill://` reads, advertised in `server/discover`, audited, digest-pinned, and verified by `MCPClient.read_skill_file` (`skills/gdelt-event-research/SKILL.md`, `src/gdelt_intel/mcp_server/skills.py`).
- A "For reviewers" section at the top of `README.md`.
- The eval runners refuse to bias-correct a judge with another judge's validation report (`load_judge_rates` in `evals/judges/faithfulness.py`).
### Fixed
- The scheduled evaluation workflow passed options its runner never had and compared against files that do not exist, so it could not have run. It now measures the agent on Claude through `scripts/claude_eval.sh`, by hand unless the schedule is switched on, and a unit test checks every evaluation command's options.
- `make demo` started the MCP server from a name that does not exist, so every demo question failed; it now uses the same factory as production.
### Changed
- Personal notes are not part of the public repository; CI and the claims workflows no longer list them (`DEV-006`).

## [1.1.0] - 2026-12-13 (Phase 9)
### Added
- Dedicated GDELT `timeline` intent (`src/gdelt_intel/agent/{state,guardrails,nodes}.py`): plans `query_event_metrics(group_by="day")` in Round 1 followed by bounded per-day `hybrid_search` bucket sampling in Round 2, round-robin multi-day reranking, `TimelineEntry` generation, deterministic chronological sorting + `±1 day` GDELT UTC lag verification in `verify_citations`, and progressive post-verification AG-UI `CUSTOM` (`name="timeline_entry"`) streaming (`src/gdelt_intel/api/agui_stream.py`, `web/index.html`).
- Deterministic SQL-derived timeline benchmark (`evals/build_timeline_dataset.py`, `evals/datasets/timeline_v1.0.0/{dev.jsonl,test.jsonl,manifest.json}`) with `40` zero-LLM-gold queries (`10` DEV / `30` TEST) and runner (`evals/run_timeline_eval.py`) computing `event_recall_at_n`, `precision`, `window_precision`, `date_accuracy`, chronological Kendall tau, `citation_validity`, and `abstention_accuracy`.
- Freshness SLO pipeline & answer stale warning (`FRESHNESS_SLO_MINUTES=45` in `src/gdelt_intel/config.py`, `stale_warning` / `stale_reason` on `QueryResponse` and AG-UI `run_summary`, plus `scripts/measure_freshness.py` measuring `DATEADDED -> ingested_at` lag, `missing_slot_rate`, `gap_fill_success_rate`, and stale-warning triggers over `72.0` hours / `288` contiguous 15-minute slots).
- Session tagging & redacted L3 usage trace collection (`QueryRequest.session_tag`, `QUERY_TRACE_LOG_PATH`, `#sessionTagInput` in `web/index.html`, `scripts/run_v11_usage_traces.py`, `scripts/export_usage_traces.py`), Round-2 coding across `105` traces (`evals/error_analysis/v1.1/{traces.md,coding_sheet.csv,taxonomy_v2.md}`), mutual-exclusion schema/token-budget fix (`scripts/measure_v11_fix_delta.py`), adversarial review (`docs/reviews/review-2026-12-13.md`), `DEV-005`, Entry #10, Phase 9 Learning Note, and Gate P9 (`scripts/gates/phase_9.sh`).
- Release packaging (`Phase 10`): `make demo` launcher (`Makefile`), `200 DPI` system architecture diagram (`scripts/render_architecture_png.py`, `docs/architecture.png`), Staff-ready `README.md`, completed `BENCHMARKS.md` (`§15–§17`), `docs/interview_defense.md`, verified `docs/resume_bullets.md` + stripped `docs/resume_bullets_clean.md`, Diamond `docs/release_gate.md`, Entry #11 retrospective, and Gate P10 (`scripts/gates/phase_10.sh`).

## [1.0.0] - 2026-12-13 (Phase 8)
### Added
- Hardened non-root multi-stage container image (`Dockerfile`, `.dockerignore`, `scripts/container_entrypoint.sh`, `docker-compose.prod.yml`) running as `UID 10001` with baked-in offline `BAAI/bge-small-en-v1.5` & `BAAI/bge-reranker-base` weights, `MCP_USE_GOOGLE_ID_TOKEN` Cloud Run `X-Serverless-Authorization` ID-token injection (`src/gdelt_intel/mcp_client/client.py`), and `scripts/cloud_smoke.py` + `scripts/deploy/record_image_report.py`.
- Reproducible GCP Terraform IaC (`infra/terraform/` + `infra/terraform/bootstrap/` + `infra/README.md`) with GCS state backend, Artifact Registry cleanup policy, 4 resource-scoped SAs, Secret Manager secret containers (no values), Cloud Run `api` (`min=0`) & internal-only `mcp` (`INGRESS_TRAFFIC_INTERNAL_ONLY`, Direct VPC egress, `api-sa` invoker only), `ingest` & `migrate` Cloud Run Jobs, Cloud Scheduler (`*/15 * * * *`), conditional Cloud SQL / Memorystore / BigQuery, billing budget alerts, Cloud Monitoring SLO policies, GitHub Workload Identity Federation, and 1-to-1 AWS parity map.
- Committed CI smoke fixture (`data/ci_fixture/gdelt_smoke_fixture.json`, `scripts/build_ci_fixture.py`, `scripts/load_ci_fixture.py`, `scripts/run_ci_smoke_eval.py`), `scripts/regression_gate.py` (`3 pp` Recall@5 floor + zero RBAC/security regression), upgraded `.github/workflows/ci.yml` (with Terraform, Trivy IaC/fs, Syft CycloneDX SBOM artifact), `.github/workflows/nightly-eval.yml`, and WIF canary `.github/workflows/deploy.yml`.
- `DEV-004` (deferred live GCP billing provisioning under autonomous mode), `ADR-009`, Cloud Run deploy/rollback runbook extensions, and Gate P8 (`scripts/gates/phase_8.sh`).

## [0.5.0] - 2026-12-13 (Phase 7)
### Added
- Governance package (`src/gdelt_intel/governance/`): PII scan/redact/reject (`email`, `phone`, `iban`), SHA-256 tamper-evident `audit_log` hash-chain trigger (`0006_governance_and_audit_chain.sql`) + `app_auditor` verifier (`scripts/verify_audit_chain.py`), soft/hard delete propagating across PostgreSQL, LangGraph checkpoints, and Redis `tenant_epoch`, retention sweep preserving structured `events`, ES256 JWKS `kid` rotation/retirement, tenant provisioning & offboarding CLIs (`scripts/provision_tenant.py`, `scripts/offboard_tenant.py`), and dual-column embedding backfill/cutover/rollback (`0007_embedding_v2.sql`).
- Admin document lifecycle API (`/admin/documents`, requiring `role == "restricted"` and `admin == true`), runtime `kill_switch_disable_cache_and_tools` (`503`), EU AI Act Article 50 transparency banner (`#aiNotice` in `web/index.html`), and `0008_maint_dump_grants.sql`.
- Operational runbooks (`docs/runbooks/{deploy,rollback,backup_restore,incident_response,key_rotation}.md`), `SECURITY.md` Data Inventory, `ADR-008`, and Phase 7 drills (`restore_drill`, `embedding_migration`, `v0.5_governance_summary`) with unit + integration governance tests and Gate P7 (`scripts/gates/phase_7.sh`).

## [0.4.0] - 2026-12-13 (Phase 6)
### Added
- Partition-isolated Redis semantic cache (`src/gdelt_intel/cache/semantic_cache.py`) keyed by `sc:v1:{tenant_id}:{role}:{date_from}..{date_to}:{filters_hash}:{tenant_epoch}` with relative date resolution before lookup, `float16` cosine scoring (`SEMANTIC_CACHE_THRESHOLD=0.98` via `evals/tune_cache_threshold.py` zero-FP ROC sweep), mandatory `tenant_tx` RLS evidence visibility re-check + auto-eviction, `900 s` TTL, oldest-first partition cap, and fail-open `_RedisCircuitBreaker` (`tests/integration/test_semantic_cache.py`).
- End-to-end OpenTelemetry GenAI & MCP instrumentation (`src/gdelt_intel/observability/{telemetry,metrics}.py`) propagating W3C `traceparent` across `invoke_agent -> chat {model} -> execute_tool -> MCP client/server tools/call -> retrieval` via `params._meta`, enforcing `OTEL_CAPTURE_CONTENT=false` and `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` (`S10`), low-cardinality Prometheus `/metrics`, `otel-lgtm` compose profile, and `observability/grafana_dashboard.json`.
- Explicit SLO targets (`docs/slo.md`), `ConcurrencyGate` + Redis Lua `TenantTokenBucket` with stricter `limit // 4` in-memory fallback (`src/gdelt_intel/api/rate_limit.py`), `ResilientLLMClient` retry + cooldown circuit breaker (`src/gdelt_intel/llm/resilience.py`), `grade_evidence_node` upstream-abstention pass-through guard, and `tests/unit/test_backpressure.py`.
- Locust load suite (`evals/load/{locustfile,serve_targets,run_load}.py`) across Mode A (`fake_llm`, 1–50 users) & Mode B (`real_llm`, 1–10 users), 6-scenario automated fault-injection matrix (`scripts/faults/run_fault_matrix.py`, `docs/failure_mode_matrix.md`), locked `v0.4` `nocache` vs `cache_warm` TEST evaluation (`evals/run_v04_eval.py`), `ADR-007`, Entry #07, Phase 6 Learning Note, and `scripts/gates/phase_6.sh`.

## [0.3.1] - 2026-12-10 (Phase 5)
### Added
- Bounded checkpointed LangGraph `1.3.1` agent harness (`src/gdelt_intel/agent/{state,injection,guardrails,sanitize,compaction,checkpoint,nodes,graph}.py`) with primitive-only `AgentState` (`snippet_hash` only, zero full text in checkpoints), `plan_tools_node` pre-read ordering, ID-based `verify_citations` (>30% drop abstention), deterministic `sanitize_output`, thread compaction, and `db/migrations/0005_langgraph_checkpoints.sql` under least-privilege `app_checkpoint` + `JsonPlusSerializer(allowed_msgpack_modules=None)`.
- Verify-then-stream AG-UI SSE gateway (`src/gdelt_intel/api/agui_stream.py`, `src/gdelt_intel/api/main.py`) with `POST /query`, `POST /stream` (`X-Accel-Buffering: no`, `15 s` keep-alive, client-disconnect cancellation, `429 Retry-After` concurrency backpressure), and `APP_ENV=local`-gated Demo UI (`web/index.html`, zero `innerHTML`) + `/dev/token`.
- 28 self-contained agent security tests (`tests/security/test_agent_security.py`, `reports/security/agent_suite_20261210T054940Z.json`), 6 core unit tests (`tests/unit/test_agent_core.py`), full 20-row OWASP `LLM01–LLM10` + `ASI01–ASI10` control map (`docs/security/owasp_control_map.md`), and STRIDE + Lethal Trifecta analysis in `SECURITY.md`.
- DEV abstention threshold sweep (`evals/tune_abstain_threshold.py`, `chosen_tau=0.002`, `reports/figures/abstain_threshold_sweep.png`), 20 scripted multi-turn conversations (`evals/simulated/conversations.json`, `evals/run_simulated.py`, `20/20` pass), `/stream` TTFT benchmark (`phase5_ttft_v03.json`), full `v0.3` DEV/TEST evaluation (`evals/run_v03_eval.py`), `ADR-006`, Entry #06, Phase 5 Learning Note, and `scripts/gates/phase_5.sh`.

## [0.3.0] - 2026-12-10 (Phase 4)
### Added
- Stateless FastAPI JSON-RPC `2.0` MCP `2026-07-28` tool server (`src/gdelt_intel/mcp_server/{app,protocol,tools,policy,artifact_store,audit}.py`) with zero session state, header-vs-body consistency (`MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`), explicit ban on legacy `initialize`, W3C `traceparent` extraction, and RFC 9728 protected-resource metadata + CIMD stub.
- Down-scoped RFC 8693-style API-to-MCP token exchange (`src/gdelt_intel/auth/exchange.py`, `TokenVerifier.verify_with_claims(..., max_ttl_sec=...)`) enforcing `aud="mcp://"` and short TTLs (`<= 300 s`).
- Strict schema-validated (`extra="forbid"`, zero identity fields) read-only `hybrid_search` and `query_event_metrics` (`_METRICS_SQL_BY_GROUP` static SQL) tools, fail-closed Redis per-tenant rate limiting with stricter in-memory fallback (`limit // 4`), `> 4 KB` `artifacts` offloading with `<= 1,024`-byte valid-JSON previews and zero-oracle `resources/read`, and hashed append-only `audit_log` recording (`db/migrations/0004_audit_mcp_columns.sql`).
- Pinned manifest generator (`scripts/generate_tools_lock.py`, `config/tools.lock.json`) and hand-written `MCPClient` (`src/gdelt_intel/mcp_client/client.py`) with round-robin multi-instance support, SHA-256 manifest verification, and artifact resolution.
- 32 adversarial MCP security tests (`tests/security/test_mcp_security.py`), security report generator (`scripts/run_mcp_security_report.py`), 200-call warm latency benchmark (`scripts/benchmark_mcp_latency.py`), `ADR-005`, `docs/security/owasp_control_map.md`, updated `SECURITY.md` (`S4`, `S6`, `S8`, `S12`), Entry #05, Phase 4 Learning Note, and `scripts/gates/phase_4.sh`.

## [0.2.0] - 2026-12-10 (Phase 3)
### Added
- Deterministic GDELT country/date filter extractor (`src/gdelt_intel/retrieval/query_parser.py`) reusing `load_reference_tables()` (`"Georgia"`/`"Congo"` ambiguity safe, `36` unit tests) and SQL-ACL PostgreSQL FTS retriever (`src/gdelt_intel/retrieval/sparse.py`, `ts_rank_cd` + salient-OR fallback).
- Pure deterministic Reciprocal Rank Fusion (`src/gdelt_intel/retrieval/hybrid.py`, `rrf_fuse` `k=60`) with `2026` date-filter relaxation (`< 3` hits), CPU ONNX cross-encoder reranker (`src/gdelt_intel/retrieval/reranker.py`, `BAAI/bge-reranker-base`), sentence-boundary token packer (`src/gdelt_intel/retrieval/budget.py`, `50`-sample MAE verified vs Gemini), and configurable `HybridRAGPipeline` (`src/gdelt_intel/pipelines/hybrid_rag.py`) supporting `v0.2a`, `v0.2b`, and `v0.2c`.
- Contextual chunk header migration & backfill tooling (`db/migrations/0003_contextual_headers.sql`, `scripts/backfill_ctx_headers.py`) plus full DEV retrieval ablation suite (`evals/run_ablations.py`, Arms `A–G`), HNSW recall-vs-latency plot (`reports/figures/hnsw_sweep.png`), and hybrid/FTS canary probe support (`evals/run_canary_probes.py`, `1,080` probes, `0` leaks).
- Reproducible TEST progression & comparison generator (`scripts/build_phase3_comparison.py`), `v0.2c` DEV error-analysis delta (`evals/error_analysis/v0.2c/*`), `ADR-004`, updated `BENCHMARKS.md`, Entry #04, Phase 3 Learning Note, and `scripts/gates/phase_3.sh`.

## [0.1.0] - 2026-12-09 (Phase 2)
### Added
- Provider-neutral async `LLMClient` layer (`src/gdelt_intel/llm/{base,gemini,ollama,cache,pricing,factory}.py`) with `ThinkingConfig(thinking_budget=0)` for non-lite thinking Flash models, `RetryInfo`-aware `429` RPM backoff, fail-fast `PerDay` exhaustion handling, SHA-256 disk cache (`EVAL_LLM_CACHE=false` default), and Dec 2026 list rates in `config/pricing.yaml` (`DEV-001`).
- ACL-predicated dense pgvector retriever (`src/gdelt_intel/retrieval/dense.py`) inside `tenant_tx` RLS and baseline `v0.1` `NaiveRAGPipeline` (`src/gdelt_intel/pipelines/naive.py`).
- Strictly document-disjoint `golden_v1.0.0` dataset (`90` dev / `210` test) on frozen `snap_20261209` (`evals/build_golden.py`, `evals/review_cli.py`, `reports/dataset_review/golden_v1_review.json`) plus `1,080` unauthorized canary retrieval probes (`evals/run_canary_probes.py`, `0` leaks).
- Pure chunking-invariant span metrics (`evals/metrics.py` with `CNRY-[A-Za-z0-9_-]+` S10 redaction), statistical significance tests (`evals/stats.py`, `36` unit tests in `tests/unit/test_eval_metrics_and_stats.py`), and calibrated `faithfulness_v2` / `correctness_v1` binary judges (`evals/label_cli.py`, held-out `TPR=1.0` / `TNR=1.0`).
- Immutable `v0.1` baseline TEST evaluation (`evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json`, `0` RBAC leaks), `100`-trace DEV error analysis (`evals/error_analysis/v0.1/{traces.md,coding_sheet.csv,taxonomy.md,dissections.md}`), `BENCHMARKS.md`, `ADR-003`, Entry #03, Phase 2 Learning Note, and `scripts/gates/phase_2.sh`.

## [0.0.2] - 2026-12-09 (Phase 1)
### Added
- Official GDELT 2.0 reference lookups (`data/reference/cameo_events.json` with `310` CAMEO codes, `data/reference/countries.json` with `246` FIPS→ISO2 mappings) via `scripts/build_reference_data.py` and `gdelt_intel.ingestion.reference`.
- PostgreSQL 18 + pgvector schema migrations (`db/migrations/0001_init.sql`, `0002_maint_sequence_grant.sql`), transaction-local `FORCE ROW LEVEL SECURITY` (`gdelt_intel.db.rls.tenant_tx`), and idempotent migration CLI (`gdelt_intel.db.migrate`).
- Resilient GDELT 15-minute feed fetcher and zip/CSV parsers (`slots.py`, `gdelt_fetcher.py`, `parsers.py`) with MD5 checks, backoff+jitter, `ingestion_slots` ledger, and bad-row quarantine.
- Deterministic Event Card renderer (`cards.py`, `render_version="card_v1"`), two-stage deduplication (`GLOBALEVENTID` + content SHA-256), and round-robin country stratification (`untrusted_text=true`).
- `315` deterministic synthetic tenant documents across `acme_corp`, `beta_bank`, and `test_adversarial` (`scripts/generate_tenant_docs.py`, `data/tenant_docs/manifest.json`), including `30` restricted docs with unique facts and `CNRY-<tenant>-<8 hex>` canary tokens.
- Token-aware chunker (`chunker.py`), CPU-only ONNX `fastembed` embedder (`embedder.py`, `BAAI/bge-small-en-v1.5`), batched idempotent loaders (`loaders.py`, `tenant_docs.py`), off-by-default BigQuery archival stub (`bigquery_loader.py`), and `gdelt_intel.ingestion.cli`.
- RLS isolation integration tests (`test_rls_isolation.py`), HNSW/GIN `EXPLAIN (ANALYZE, BUFFERS)` verifier (`scripts/explain_plans.py`), frozen snapshot tooling (`scripts/snapshot.py` creating & restoring `snap_20261209`), and Phase 1 gate (`scripts/gates/phase_1.sh`).
- `ADR-002`, updated `SECURITY.md` (`S2`, `S3`, `S11`, `S12`), `docs/data_card.md`, Engineering Log Entry #02, and Phase 1 Learning Note.

## [0.0.1] - 2026-12-09 (Phase 0)
### Added
- Engineering, security, and evidence contract (`AGENTS.md`, `.agents/workflows/*`, `docs/templates/*`).
- Repository privacy guard (`scripts/privacy_check.py`) and pre-commit hooks (`.pre-commit-config.yaml`).
- Scoping note (`docs/scoping.md`), architecture diagrams (`docs/architecture.md`), `SECURITY.md` invariants matrix, `ADR-000`, and `ADR-001`.
- `uv` Python 3.12 project (`pyproject.toml`, `uv.lock`, `Makefile`) with strict `ruff`, `mypy --strict`, and `pytest` coverage gates.
- Docker Compose stack (`pgvector/pgvector:pg18`, `redis:7-alpine`) and least-privilege PostgreSQL roles (`db/roles.sql`, `db/init_db.sh`).
- Typed `Settings`, structured JSON `structlog` logging with redaction, ES256 JWT `TokenVerifier` + `RequestAuthContext`, lifespan-managed `DatabasePools`, and FastAPI `/health` + `/whoami` endpoints.
- Machine-verified claims CLI (`scripts/claims.py`), metrics ledger builder (`scripts/build_ledger.py`), environment/test snapshot scripts, Phase 0 gate (`scripts/gates/phase_0.sh`), and SHA-pinned GitHub Actions CI (`.github/workflows/ci.yml`).
- Engineering Log Entry #01 and Phase 0 Learning Note.

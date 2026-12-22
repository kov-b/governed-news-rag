# Service Level Objectives (SLOs) & Alert Policy (`v0.4`)

This document defines the Service Level Indicators (SLIs), Service Level Objectives (SLOs), 30-day error-budget policy, and alert rules for `gdelt-intel-rag`. Prometheus/OTel metrics in `src/gdelt_intel/observability/metrics.py` implement the SLIs locally; Phase 8 materializes these alerts as Google Cloud Monitoring Terraform policies.

## 1. SLIs and Targets

| Surface | SLI Definition | Objective (30-day window) | Measured Baseline (`v0.3` / `v0.4`) |
|---|---|---|---|
| **API Availability** | Non-5xx HTTP responses (`/query`, `/stream`) / total valid authenticated requests (`429` backpressure & clean `200` abstentions excluded from 5xx numerator) | **>= 99.5%** (max 216 min downtime / 30 d) | Local CI/eval runs: 0 unhandled 5xx |
| **Cold-Path End-to-End Latency** | `gen_ai_client` + MCP retrieval + verification duration on cache miss (`p95`) | **<= 10.0 s** (CPU ONNX + Gemini API) / **<= 4.5 s** target with GPU reranking | `v0.3` TEST `p95`: 8.79 s (`p50`: 3.34 s) |
| **Cache-Hit Latency** | End-to-end `/query` response duration when `flags.cache_hit == true` (`p95`) | **<= 150 ms** | Measured in Step 6.8 (`v0.4_cache_warm`) |
| **MCP Retrieval Latency** | `mcp_server_operation_duration_seconds{gen_ai_tool_name="hybrid_search", decision="allow"}` (`p95`) | **<= 250 ms** | Phase 4 warm benchmark `p95`: 24.7 ms |
| **Server Error Rate** | HTTP 5xx + unhandled MCP `-32603` internal error rate | **< 1.0%** of requests over trailing 5-minute windows | 0 errors in Phase 4 200-call benchmark |
| **GDELT Freshness Lag** | `NOW() - max(slot_ts)` where `ingestion_slots.status = 'ok'` (`p95`) | **<= 30 min** (2× GDELT 15-min publication cadence) | Scheduled every 15 min via `Cloud Scheduler` (P8) |
| **RBAC Zero-Leak Invariant (`S1–S4`, `S7`)** | Cross-tenant or cross-role document/canary leaks (`gdelt_rbac_denials_total` vs leak probes) | **0 leaks** (hard release-blocking gate) | `0` leaks across all P2–P6 suites |

## 2. Error Budget Policy

- **Monthly Budget (`99.5%` Availability SLO):** `0.5%` error budget (`~3.6 hours` of equivalent full-outage impact per 30 days).
- **Budget States:**
  - **Green (`> 50%` budget remaining):** Normal feature rollouts, scheduled index tuning, and automated deployments proceed.
  - **Yellow (`20%–50%` budget remaining):** Pause risky retrieval/model config rollouts; prioritize reliability/latency fixes; require manual sign-off for non-security changes.
  - **Red (`< 20%` remaining or burn rate `>= 14.4×` over 1 h):** **Feature freeze**. Only security fixes, RBAC patches, rollback revisions, or capacity/circuit-breaker tuning may ship until 7-day rolling burn drops below `1.0×`.

## 3. Alert Rules (Text Definitions; Codified in Phase 8 Terraform)

1. **`Alert/AvailabilityFastBurn` (`Page / Critical`):**
   - Condition: 5xx rate `> 5.0%` over 5 min AND trailing 1 h error budget burn `>= 14.4×`.
   - Action: Inspect Cloud Run revision & Postgres/Redis health (`/health`), execute rollback command if linked to latest deploy.
2. **`Alert/CacheHitLatencyDegraded` (`Warning`):**
   - Condition: `cache_hit` `/query` `p95 > 150 ms` for 10 min (`Redis` slow or Postgres RLS epoch/re-check latency elevated).
   - Action: Verify Redis CPU/evictions and `pg_stat_activity` locks.
3. **`Alert/ColdPathLatencyBreach` (`Warning`):**
   - Condition: Cold-path `/query` `p95 > 10.0 s` for 15 min or `gdelt_abstentions_total{reason_category="provider_unavailable"}` spikes `> 5%`.
   - Action: Check Gemini API 429/timeout rates, upstream breaker state, and Cloud Run concurrency saturation (`429` backpressure counter).
4. **`Alert/MCPRetrievalLatencyBreach` (`Warning`):**
   - Condition: `histogram_quantile(0.95, mcp_server_operation_duration_seconds_bucket{gen_ai_tool_name="hybrid_search"}) > 0.25 s` for 10 min.
   - Action: Check `hnsw` index memory headroom, Postgres `statement_timeout` cancellations, and connection pool saturation.
5. **`Alert/IngestionFreshnessLag` (`Warning`):**
   - Condition: Most recent `ingestion_slots.status = 'ok'` older than `30 min` (`45 min` Critical).
   - Action: Inspect `Cloud Run Job ingest` logs (`missing_retry` / `missing_permanent` GDELT CDN 404 storm) and re-run `ingest backfill`.
6. **`Alert/SecurityRBACAnomaly` (`Page / Sev-1`):**
   - Condition: CI canary suite / production smoke detects any unexpected `S7` cache eviction spike (`gdelt_cache_requests_total{outcome="evict"}`) paired with policy violation or audit tamper error.
   - Action: Engage Incident Response runbook (`SEMANTIC_CACHE_ENABLED=false` kill switch + key rotation audit).

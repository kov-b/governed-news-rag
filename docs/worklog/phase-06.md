# Phase 6 Worklog — Semantic Cache, OpenTelemetry, Load & Fault Resilience (`v0.4.0`)

Branch: `phase-6-cache-otel-load`

### Steps 6.0–6.2 — Partition-isolated Redis semantic cache (`S7`) & DEV threshold ROC sweep · 2026-12-13
- **Why:** Reduce latency and token cost on repeat queries without violating tenant/role isolation, relative date semantics, or deletion SLAs (`§P6.1–§P6.2`).
- **What I did:**
  - Added `numpy`, `opentelemetry-*`, `prometheus-client`, and dev `locust` via `uv add`; bumped `pyproject.toml` to `0.4.0`.
  - Implemented `src/gdelt_intel/cache/semantic_cache.py` (`sc:v1:{tenant_id}:{role}:{date_window}:{filters_hash}:{tenant_epoch}`, float16 NumPy cosine check, mandatory `tenant_tx` RLS chunk visibility check + auto-evict, `ttl_sec=900`, `max_per_partition=256`, 3-error/30 s fail-open `_RedisCircuitBreaker`) and wired `cache_lookup_node` / `finalize_node` into `graph.py`.
  - Authored `evals/tune_cache_threshold.py` + `240`-pair `evals/cache_pairs.jsonl` (`120` paraphrases, `120` must-miss near-misses); observed entity-swap pairs reaching 0.977626<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#score_summary.same_partition_miss_max]-->, so raised `SEMANTIC_CACHE_THRESHOLD` from `0.94` to 0.98<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_threshold]--> (`fp =` 0<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.fp]-->, `recall =` 0.641667<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.recall]-->).
- **Outputs:** `src/gdelt_intel/cache/semantic_cache.py`, `tests/integration/test_semantic_cache.py`, `evals/cache_pairs.jsonl`, `reports/cache/threshold_sweep_20261213T024508Z.json`, `reports/figures/cache_roc.png`.

### Steps 6.3–6.5 — OpenTelemetry GenAI/MCP tracing (`S10`), SLOs & backpressure · 2026-12-13
- **Why:** Stitch gateway -> agent -> LLM -> MCP -> DB into one trace without leaking content (`S10`), formalize SLOs, and bound concurrent load + upstream outages (`§P6.3–§P6.5`).
- **What I did:**
  - Built `src/gdelt_intel/observability/{telemetry,metrics}.py` with W3C `traceparent` via `params._meta`, GenAI/MCP spans and low-cardinality Prometheus metrics (`/metrics`), `otel-lgtm` compose profile, `observability/grafana_dashboard.json`, and `S10` content-capture-off tests (`tests/integration/test_telemetry.py`).
  - Wrote `docs/slo.md`, `ConcurrencyGate` + `TenantTokenBucket` (`src/gdelt_intel/api/rate_limit.py`), and `ResilientLLMClient` (`src/gdelt_intel/llm/resilience.py`) with backoff + circuit breaker + graceful abstention (`tests/unit/test_backpressure.py`).

### Steps 6.6–6.9 — Load testing, 6-scenario fault matrix, `v0.4` TEST eval & Gate P6 · 2026-12-13
- **Why:** Quantify true system headroom (Mode A fake LLM) and live provider throughput (Mode B real LLM), prove recovery across 6 injected faults, and verify cache correctness under locked `TEST` (`§P6.6–§P6.9`).
- **What I did:**
  - Ran `evals/load/run_load.py`: Mode A sustained 50<!--[src:evals/results/v0.4_load_fake_llm__2026-12-13T03-16-07Z.json#capacity_max_users]--> users (9.515<!--[src:evals/results/v0.4_load_fake_llm__2026-12-13T03-16-07Z.json#capacity_max_rps]--> RPS, `p95` 4,800.0<!--[src:evals/results/v0.4_load_fake_llm__2026-12-13T03-16-07Z.json#steps[3].latency_ms.p95]--> ms); Mode B sustained 10<!--[src:evals/results/v0.4_load_real_llm__2026-12-13T03-18-07Z.json#capacity_max_users]--> users (1.281<!--[src:evals/results/v0.4_load_real_llm__2026-12-13T03-18-07Z.json#capacity_max_rps]--> RPS, `p95` 4,100.0<!--[src:evals/results/v0.4_load_real_llm__2026-12-13T03-18-07Z.json#steps[2].latency_ms.p95]--> ms); plotted `reports/figures/load_latency_vs_users.png`.
  - Fixed a real infinite-loop bug in `grade_evidence_node` caught by the `mcp_down` fault drill (early return when `state["abstained"]` is already set) + added regression test in `tests/unit/test_backpressure.py`; re-ran `scripts/faults/run_fault_matrix.py` with all 6 drills passing (`docs/failure_mode_matrix.md`).
  - Executed `evals/run_v04_eval.py --split test`: `nocache` matched `v0.3` within 95% CI, while `cache_warm` achieved `identity_match_rate =` 1.0<!--[src:reports/evals/phase6_cache_quality.json#identity_match_rate]-->, `rbac_leak_count =` 0<!--[src:reports/evals/phase6_cache_quality.json#rbac_leak_count]-->, cache-hit `p95` 986.31<!--[src:reports/evals/phase6_cache_quality.json#cache_hit_latency_ms.p95]--> ms, and 25.51%<!--[src:reports/evals/phase6_cache_quality.json#cost_reduction_30pct_repeat_pct]--> effective 30%-repeat cost reduction.
  - Recorded 229<!--[src:reports/env/phase6_test_summary.json#tests_passed]--> passing tests at 87.0%<!--[src:reports/env/phase6_test_summary.json#coverage_percent]--> coverage, updated `ADR-007`, `BENCHMARKS.md`, `SECURITY.md`, `CHANGELOG.md`, `docs/progress.md`, `docs/engineering_log.md`, and created `scripts/gates/phase_6.sh`.
- **Next:** Pass `make gate P=6`, commit on `phase-6-cache-otel-load`, confirm CI green, merge to `main`, and tag `phase-6-done`.

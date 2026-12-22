# ADR-007: Partition-Isolated Semantic Cache, Backpressure & OpenTelemetry GenAI Observability

- **Status:** Accepted (`Phase 6`, `v0.4.0`, `2026-12-13`)
- **Supersedes / Extends:** [ADR-005](ADR-005-mcp-server-architecture.md), [ADR-006](ADR-006-agentic-harness-design.md)
- **Security Invariants Enforced:** `S7` (partitioned semantic cache + mandatory RLS evidence re-check), `S10` (content-capture-off telemetry), `S1–S4`, `S9`.

## 1. Context
In `v0.3`, every `/query` invocation ran the full multi-step pipeline (`parse_intent` -> MCP retrieval -> cross-encoder rerank -> LLM synthesis -> verification), costing `p50` 3,338.65<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.latency_ms.p50]--> ms and $0.499064<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.cost_usd_per_1k_queries]--> per `1K` queries. Repeating or paraphrased analyst queries over the same 15-minute GDELT cadence waste both LLM tokens and CPU reranker budget.

At the same time, naive semantic caching introduces catastrophic cross-tenant leakage (`LLM02`/`S7`), stale serving after soft deletion, and temporal confusion when relative phrases like `"yesterday"` shift across midnight.

## 2. Decisions

### A. Strict Partition Key Before Vector Similarity (`S7`)
`src/gdelt_intel/cache/semantic_cache.py` partitions Redis Hashes BEFORE computing cosine similarity:
```
sc:v1:{tenant_id}:{role}:{date_from}..{date_to}:{filters_hash}:{tenant_epoch}
```
1. **`date_window`:** Relative phrases (`"yesterday"`, `"past 48 hours"`) are resolved to absolute ISO dates using `reference_date` in `parse_intent_node` before building the partition key.
2. **`filters_hash`:** 16-hex SHA-256 over canonical sorted JSON of `{countries, entities, source_types, task}`.
3. **`tenant_epoch`:** Read live from `tenants.cache_epoch` in PostgreSQL so document deletion, role updates, or tenant offboarding invalidate an entire tenant's cache partitions in `O(1)`.
4. **Payload:** Entries store unit-normalized `float16` embeddings, verified answers, and `evidence_chunk_ids` with `ttl_sec = 900` (matching GDELT's 15-minute slot interval) and `max_per_partition = 256` oldest-first eviction. Only cited, non-abstained, non-canary-redacted answers are stored.

### B. Mandatory RLS Evidence Re-Authorization on Hit
Even inside an exact tenant/role partition, cached entries could reference softly deleted or reclassified chunks. Every candidate hit `>= SEMANTIC_CACHE_THRESHOLD` runs a `COUNT(DISTINCT chunk_id)` check under `tenant_tx(conn, auth_ctx)` enforcing `c.deleted_at IS NULL AND d.deleted_at IS NULL`. Any partial mismatch evicts the Redis hash field immediately (`outcome = "evict"`) and falls back to cold execution.

### C. Threshold Selection Rule (`reports/cache/threshold_sweep_20261213T024508Z.json`)
Swept `tau` in `[0.85, 0.99]` over 240<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#total_pairs]--> DEV-derived pairs (`120` should-hit paraphrases, `120` must-miss near-misses across entity/topic swaps, countries, date windows, roles, and tenants). Chose `SEMANTIC_CACHE_THRESHOLD =` 0.98<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_threshold]--> — the highest-recall threshold achieving **zero false hits** (`fp =` 0<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.fp]-->, `precision =` 1.0<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.precision]-->, paraphrase recall 64.17%<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#chosen_metrics.recall]-->) even against same-partition entity swaps (`same_partition_miss_max =` 0.977626<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#score_summary.same_partition_miss_max]-->).

### D. Fail-Open Cache vs Stricter Rate-Limiter Fallback (`src/gdelt_intel/api/rate_limit.py`)
- **Semantic Cache (`fail-open`):** Cache unavailability affects latency/cost only. Redis errors trigger a 3-failure / 30 s circuit breaker (`outcome = "bypass"`) so `/query` and `/stream` keep serving via cold retrieval + LLM.
- **Rate Limiter (`fail-stricter`):** Security/abuse protection must not open up during a Redis outage, so `TenantTokenBucket` falls back to an in-memory per-tenant bucket capped at `max(1, limit_per_min // 4)`.
- **API Concurrency (`ConcurrencyGate`):** `asyncio.Semaphore` + bounded wait queue (`queue_timeout_sec`) emits HTTP `429` + `Retry-After` on saturation; `ResilientLLMClient` adds exponential backoff retries + cooldown breaker (`abstain_reason = "provider_unavailable"`).

### E. OpenTelemetry GenAI & MCP Tracing with Content Capture OFF (`S10`)
`src/gdelt_intel/observability/telemetry.py` traces `invoke_agent -> chat {model} -> execute_tool {tool} -> MCP client tools/call -> MCP server tools/call -> retrieval` under a single W3C `traceparent` propagated through `params._meta`, exposing Prometheus `/metrics` on internal port `9090`. Both `OTEL_CAPTURE_CONTENT=false` and `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` are enforced programmatically, ensuring zero prompts, chunk text, canary markers, or JWT claims appear in telemetry.

## 3. Alternatives Rejected
- **Global unpartitioned vector cache:** Vulnerable to cross-tenant/cross-role false hits on overlapping paraphrases (`S7` violation).
- **LLM response caching inside Redis without RLS re-check:** Leaves deleted tenant documents servable up to `ttl_sec` (`900 s`), failing deletion SLAs.
- **Lower cosine threshold (`0.90–0.94`):** Scored up to `35` false must-miss hits on same-partition entity swaps (`same_partition_miss_max =` 0.977626<!--[src:reports/cache/threshold_sweep_20261213T024508Z.json#score_summary.same_partition_miss_max]-->).

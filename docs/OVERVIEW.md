# Technical overview

The detail behind the [README](../README.md): protocols, controls, the full results table and the limits.

**Problem & User:** Geopolitical risk and compliance analysts need cited, chronological answers combining **live global GDELT 2.0 events** with **confidential internal tenant policies** — without ever leaking restricted tenant data across organizational boundaries or hallucinating unsupported claims when evidence is missing. `gdelt-intel-rag` (`v1.1.0`) is a production-structured, multi-tenant agentic RAG platform featuring index-layer ACLs + PostgreSQL `FORCE ROW LEVEL SECURITY`, a bounded LangGraph harness (`plan-before-read`, deterministic citation grounding, verify-then-stream AG-UI SSE), a stateless **MCP `2026-07-28`** tool server, partition-isolated Redis semantic caching, OpenTelemetry instrumentation, Terraform IaC for Google Cloud Run, and machine-verified regression gates (`248` tests at 86.14%<!--[src:reports/env/phase9_test_summary.json#coverage_percent]--> coverage, 0<!--[src:evals/results/ci_smoke_baseline.json#rbac_leak_count]--> RBAC leaks).

---

## Architecture & Trust Boundaries

![System Architecture](architecture.png)

*Full interactive Mermaid context, container, and data-flow diagrams live in [docs/architecture.md](architecture.md).*

### Three-Protocol Boundary

| Protocol | Boundary | Enforcement in `gdelt-intel-rag` |
|---|---|---|
| **MCP `2026-07-28`** | Agent <-> Tools & Data (`:8001`) | Stateless HTTP (`POST /mcp`, zero session IDs or legacy `initialize`), strict header-vs-body parity, RFC 8693 API->MCP down-scoped JWT exchange, static SQL templates, `4 KB` Postgres `artifact://` offloading, `tools.lock.json` SHA-256 pinning, Cloud Run `X-Serverless-Authorization` ID-token injection (`src/gdelt_intel/mcp_server/`). |
| **AG-UI SSE** | Agent Backend <-> Client (`:8000`) | Typed SSE (`RUN_STARTED`, `STEP_*`, `TOOL_CALL_*`, `CUSTOM`, `TEXT_MESSAGE_*`, `RUN_FINISHED`) with **verify-then-stream** text gating, progressive post-verification `timeline_entry` emission, `15 s` keep-alives, disconnect cancellation, and safe DOM rendering (`src/gdelt_intel/api/agui_stream.py`, `web/index.html`). |
| **A2A** | Agent <-> External Agents | Architecture boundary specification only ([docs/architecture.md](architecture.md)); no unauthenticated or open delegation endpoint exposed. |

---

## Security Model (8 Enforced Controls)

1. **Out-of-Band Identity (`S1`):** ES256 Bearer JWT verified strictly on `Authorization` into an immutable `RequestAuthContext` (`tenant_id`, hierarchical `role`); request bodies, thread IDs, and LLM tool schemas never carry identity fields ([tests/security/test_auth_tokens.py](../tests/security/test_auth_tokens.py)).
2. **Pre-`LIMIT` Index ACL + `FORCE RLS` Backstop (`S2`, `S3`):** Every vector/FTS SQL query filters `(tenant_id, access_role)` inside pgvector `hnsw.iterative_scan = relaxed_order` under transaction-local `set_config(..., true)` on least-privilege `app_reader` ([tests/integration/test_rls_isolation.py](../tests/integration/test_rls_isolation.py)).
3. **Down-Scoped Stateless MCP & Lockfile Pinning (`S4`, `S6`, `S12`):** RFC 8693 token exchange mints short-lived `aud="mcp://"` tokens; `MCPClient` validates server manifests against `config/tools.lock.json` and enforces zero-oracle artifact reads ([tests/security/test_mcp_security.py](../tests/security/test_mcp_security.py)).
4. **Plan-Before-Read Harness & Neutralized Lethal Trifecta (`S5`):** `plan_tools_node` selects tools before any untrusted snippet text enters memory, zero egress/write tools exist, and untrusted chunks are delimited and scanned ([tests/security/test_agent_security.py](../tests/security/test_agent_security.py)).
5. **Deterministic ID Citation Verification & Timeline Lag Guard (`S13`):** `verify_citations` drops uncited/unauthorized claims (abstaining above `30%` drop) and checks timeline entry dates within `±1` UTC day before `TEXT_MESSAGE_*` or `timeline_entry` SSE emission ([tests/unit/test_timeline_and_freshness.py](../tests/unit/test_timeline_and_freshness.py)).
6. **Partitioned Semantic Cache With Re-Authorization (`S7`):** Redis cache keys bind `(tenant, role, resolved_date_window, filters_hash, tenant_epoch)`, re-verify `tenant_tx` evidence visibility on every hit, and fail open on Redis outages ([tests/integration/test_semantic_cache.py](../tests/integration/test_semantic_cache.py)).
7. **Governance, Deletion SLA & Tamper-Evident Audit (`S8`, `S11`):** PII redaction/rejection on ingest, GDPR soft/hard delete propagating across Postgres + LangGraph checkpoints + Redis `tenant_epoch` (`tenant_id`), zero-downtime `kid` rotation, and PostgreSQL trigger + `0009` advisory lock SHA-256 `audit_log` chain verified by `app_auditor` ([tests/integration/test_governance_lifecycle.py](../tests/integration/test_governance_lifecycle.py)).
8. **OWASP Top 10 `2026` + Agentic `ASI01–ASI10` Traceability:** Complete 20-row control mapping with zero literal secret leaks ([docs/security/owasp_control_map.md](security/owasp_control_map.md), [SECURITY.md](../SECURITY.md)).

---

## Headline Results (`v0.1` -> `v1.1`)

Evaluated on the frozen `snap_20261209` corpus (`3,273` documents across `2,958` GDELT Event Cards and `315` multi-tenant synthetic briefings), document-disjoint `golden_v1.0.0` (`n =` 210<!--[src:evals/datasets/golden_v1.0.0/manifest.json#total_counts.test]--> TEST), and deterministic SQL `timeline_v1.0.0` (`n =` 30<!--[src:evals/datasets/timeline_v1.0.0/manifest.json#counts.test]--> TEST):

| Version | System Configuration | Recall@5 | MRR@10 | Faithfulness (RG) | Abstain Acc. | RBAC Leaks | p50 / p95 Latency | Cost / 1K |
|---|---|---:|---:|---:|---:|---:|---|---|
| `v0.1` | Naive Dense HNSW | 0.408<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> | 0.312<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.mrr_at_10]--> | 94.2%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.faithfulness_corrected]--> | 98.0%<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.rbac_leak_count]--> | 712.6 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p50]--> / 1,032.5 ms<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.latency_ms.p95]--> | $0.65<!--[src:evals/results/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.cost_usd_per_1k_queries]--> |
| `v0.2b` | Hybrid FTS + RRF + `bge-reranker-base` | 0.504<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> | 0.383<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.mrr_at_10]--> | 95.7%<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.faithfulness_corrected]--> | 100.0%<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.rbac_leak_count]--> | 4,711.9 ms<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.latency_ms.p50]--> / 8,288.7 ms<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.latency_ms.p95]--> | $0.45<!--[src:evals/results/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.cost_usd_per_1k_queries]--> |
| `v0.3` | Bounded LangGraph + Stateless MCP | 0.454<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.recall_at_5]--> | 0.345<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.mrr_at_10]--> | 96.2%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.faithfulness_corrected]--> | 100.0%<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.rbac_leak_count]--> | 3,338.65 ms<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.latency_ms.p50]--> / 8,785.64 ms<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.latency_ms.p95]--> | $0.50<!--[src:evals/results/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.cost_usd_per_1k_queries]--> |
| `v0.4` | Warm Semantic Cache (`tau=0.98`, `61` hits) | 0.435<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.recall_at_5]--> | 0.381<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.mrr_at_10]--> | 100.0%<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.faithfulness_corrected]--> | 100.0%<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.abstention_accuracy]--> | 0<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.rbac_leak_count]--> | 3,081.68 ms<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.latency_ms.p50]--> / 6,854.17 ms<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.latency_ms.p95]--> | $0.31<!--[src:evals/results/v0.4_cache_warm__2026-12-13T03-50-04Z.json#metrics.cost_usd_per_1k_queries]--> |

- **Additional `v1.0` & `v1.1` Verification:**
  - **Containerized Runtime (`v1.0`):** `UID` `10001`, 1,228.8<!--[src:reports/deploy/image_20261213T074352Z.json#compressed_content_mb]--> MB OCI transfer image (no PyTorch/CUDA, offline ONNX baked in), 3,151.11 ms<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#cold_start.latency_ms.p50]--> `p50` container cold start, 0<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#warm_queries.errors]--> errors across 50<!--[src:reports/deploy/container_smoke_20261213T074805Z.json#warm_queries.queries_n]--> warm Gemini queries, and `0` HIGH/CRITICAL Terraform issues ([reports/deploy/terraform_validation_20261213T074759Z.json](../reports/deploy/terraform_validation_20261213T074759Z.json)).
  - **Timeline Specialization & Freshness (`v1.1`):** Locked `timeline_v1.0.0` `TEST` achieved `date_accuracy =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.date_accuracy]-->, `kendall_tau =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.kendall_tau]-->, `citation_validity =` 1.0<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.citation_validity]-->, and `precision =` 0.7491<!--[src:evals/results/v1.1_timeline_test__20261213T085157Z.json#metrics.precision]-->. Round-2 analysis of `105` L3 traces eliminated 23<!--[src:evals/results/v1.1_fix_delta__20261213T084958Z.json#l3_truncated_subset.before_truncation_count]--> of `23` JSON truncations (100.0%<!--[src:evals/results/v1.1_fix_delta__20261213T084958Z.json#l3_truncated_subset.truncation_reduction_pct]--> reduction). Freshness audit verified 72.0<!--[src:reports/freshness/freshness_slo_20261213T083734Z.json#window_hours]--> contiguous hours (`0.0` missing slots across `288` slots) and active `stale_warning` triggers.

---

## Quickstart (3 Commands)

```bash
cp .env.example .env    # Set LLM_MODEL=claude-opus-5-6 and ANTHROPIC_API_KEY (or LLM_PROVIDER=gemini / ollama)
make up                 # Start PostgreSQL 18 (pgvector 0.8) and Redis 7
make demo               # Migrate, load demo fixture, launch MCP :8001 + UI at http://localhost:8000/ui
```

Run the full CI verification gate locally:

```bash
make check              # Privacy check, ruff, mypy --strict, pytest (>= 85% coverage)
```

- **Local Console & Demo Walkthrough:** Open `http://localhost:8000/ui` to inspect live AG-UI tool events, progressive `timeline_entry` frames, side-by-side RBAC contrast (`acme_corp/analyst` vs `beta_bank/restricted`), and freshness stale warnings.

---

## Honest Limitations & What Was Not Built

1. **Synthetic Demo Tenants (`DEV-002`, `DEV-005`):** Internal enterprise briefings (`315` docs across `acme_corp`, `beta_bank`, `test_adversarial`), human judge validation/review passes (`autonomous_audit_v1` / `autonomous_audit_v2`), and the `v1.1` adversarial code review (`docs/reviews/review-2026-12-13.md`) were generated/conducted autonomously rather than using external customer data or human-subject studies.
2. **Deferred Live Cloud Billing Provisioning (`DEV-004`):** Hardened container builds (`UID 10001`), 50-query container smoke + 10-run cold-start timing, Terraform `fmt`/`validate`/`tflint`/`trivy`, CI regression gates, and deliberate merge-blocking proof (`demo/regression-gate-proof`) all executed cleanly, while live `terraform apply` and billed `.run.app` deployment remain optional human operator steps via [infra/README.md](../infra/README.md).
3. **Transitive `orjson 3.13.0` Advisory (`DEV-003`):** Direct `orjson` imports were eliminated across the repo; CI `pip-audit` ignores `4` transitive advisories required by upstream `langgraph-checkpoint-postgres` until a patched wheel publishes.
4. **Scheduled `v1.2` Enhancements:** Separate structured LLM output schemas (`SentenceAnswer` vs `TimelineAnswer`), regex multi-turn metrics intent routing, optional CAMEO `root_code` filtering on `hybrid_search`, and A2A runtime endpoints.

---

## Key Documentation & Artifacts

- **Benchmarks & Statistics:** [BENCHMARKS.md](../BENCHMARKS.md) · [docs/metrics_ledger.md](metrics_ledger.md) · [docs/slo.md](slo.md) · [docs/failure_mode_matrix.md](failure_mode_matrix.md)
- **Security & Runbooks:** [SECURITY.md](../SECURITY.md) · [docs/security/owasp_control_map.md](security/owasp_control_map.md) · [docs/runbooks/](runbooks) · [infra/README.md](../infra/README.md)
- **Engineering History & Decisions:** [docs/engineering_log.md](engineering_log.md) · [docs/deviations.md](deviations.md) · [docs/adr/](adr) (ADR-000 to ADR-009) · [docs/reviews/review-2026-12-13.md](reviews/review-2026-12-13.md)
- **Release:** [docs/release_gate.md](release_gate.md) · [CHANGELOG.md](../CHANGELOG.md)

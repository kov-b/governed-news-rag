# Phase 4 Worklog — Secure Stateless MCP `2026-07-28` Tool Server

Branch: `phase-4-mcp-server`

### Step 4.0 — Branch setup & audit schema migration · 2026-12-10 00:25 UTC · commit pending
- **Why:** Start `phase-4-mcp-server` from `main@66d1dd5` (`phase-3-done`), bump package version to `0.3.0`, and add `method` + `offloaded` columns to append-only `audit_log` (`§P4.0`, `§P4.7`).
- **What I did:**
  - Checked out `phase-4-mcp-server` from `main@66d1dd5`, bumped `pyproject.toml` version to `0.3.0`, and updated `uv.lock`.
  - Authored `db/migrations/0004_audit_mcp_columns.sql` and applied it cleanly to `gdelt_rag_live` and `gdelt_rag_eval`.
- **Inputs:** `main@66d1dd5`, `db/migrations/0001_init.sql`.
- **Outputs:** `db/migrations/0004_audit_mcp_columns.sql`, updated `pyproject.toml`, `uv.lock`, `docs/worklog/phase-04.md`.
- **Results:** Migrations applied idempotently to both DBs.
- **How much / how fast:** Completed in `< 5 s`.
- **Difficulties:** none.
- **Decisions:** Proceed with hand-rolled stateless FastAPI JSON-RPC 2.0 MCP `2026-07-28` server (`ADR-005`).
- **Next:** Author `ADR-005`, implement token scopes/exchange (`tokens.py`, `exchange.py`), MCP server modules, and hand-written `MCPClient`.

### Steps 4.1–4.11 — Stateless MCP `2026-07-28` server, client, 32-test security suite, 200-call latency benchmark & docs · 2026-12-10 04:31 UTC · commit pending
- **Why:** Expose ACL-safe hybrid retrieval and structured GDELT metrics over an isolated, stateless, authenticated MCP `2026-07-28` tool boundary (`§P4.1–§P4.11`).
- **What I did:**
  - Extended `src/gdelt_intel/auth/tokens.py` (`VerifiedTokenClaims`, `verify_with_claims(..., max_ttl_sec=...)`) and created `src/gdelt_intel/auth/exchange.py` (`exchange_api_to_mcp_token`, `MCP_SUPPORTED_SCOPES`).
  - Implemented `src/gdelt_intel/mcp_server/{tools,policy,artifact_store,audit,protocol,app}.py` (`hybrid_search`, `query_event_metrics` static SQL, `tenant_tx` RLS, Redis rate limit + stricter `limit // 4` offline fallback, `> 4 KB` `artifacts` offload with `<= 1,024` B valid-JSON preview, hashed `audit_log` allow/deny rows, RFC 9728 metadata, header-vs-body checks, no `initialize`).
  - Generated `config/tools.lock.json` via `scripts/generate_tools_lock.py` and implemented `src/gdelt_intel/mcp_client/client.py` with manifest SHA-256 verification and round-robin transport support.
  - Built 6 unit tests (`tests/unit/test_mcp_protocol_and_policy.py`), 32 adversarial security tests (`tests/security/test_mcp_security.py`), `scripts/run_mcp_security_report.py`, and `scripts/benchmark_mcp_latency.py`.
  - Updated `SECURITY.md` (`S4`, `S6`, `S8`, `S12`), `CHANGELOG.md` (`0.3.0`), `docs/progress.md`, `docs/engineering_log.md` (Entry #05), `docs/security/owasp_control_map.md`, `docs/learning/phase-04-secure-mcp-server.md`, and `scripts/gates/phase_4.sh`.
- **Outputs & verified results:**
  - Security suite: 32<!--[src:reports/security/mcp_suite_20261210T042854Z.json#summary.passed]--> of 32<!--[src:reports/security/mcp_suite_20261210T042854Z.json#summary.total]--> passing (100% pass rate).
  - Warm 200-call latency benchmark (`gdelt_rag_eval`, `reranker=None`): `hybrid_search` `p50` 21.58 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.p50_ms]--> / `p95` 24.718 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.p95_ms]--> (offload rate 0.66<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.offload_rate]-->, max 10826<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.hybrid_search.payload_bytes_max]--> B); `query_event_metrics` `p50` 2.288 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.query_event_metrics.p50_ms]--> / `p95` 2.864 ms<!--[src:reports/mcp/latency_20261210T042951Z.json#tools.query_event_metrics.p95_ms]-->, 0<!--[src:reports/mcp/latency_20261210T042951Z.json#total_errors]--> errors.
  - Full test suite: 188<!--[src:reports/env/phase4_test_summary.json#tests_passed]--> passed, 87.75%<!--[src:reports/env/phase4_test_summary.json#coverage_percent]--> coverage.
- **Next:** Commit `phase-4-mcp-server`, verify GitHub Actions CI green, merge `--no-ff` to `main`, tag `phase-4-done`, and enter Phase 5.

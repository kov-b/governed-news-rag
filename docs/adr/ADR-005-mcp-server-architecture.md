# ADR-005: Hand-Rolled Stateless FastAPI MCP 2026-07-28 Server & Security Controls
- **Status:** accepted
- **Date / author:** 2026-12-10 / repository maintainer

## Context and constraints
Phase 4 exposes exactly two read-only tools (`hybrid_search`, `query_event_metrics`) over HTTP `POST /mcp` on a dedicated ASGI app (`:8001`) aligned with MCP `2026-07-28`:
- Zero server-side sessions (`no initialize`, no `Mcp-Session-Id`, no per-client memory so any backend instance behind a round-robin load balancer serves any request).
- Strict OAuth 2.1 resource-server validation (`Authorization: Bearer <JWT>`, `aud = mcp://gdelt-intel`, `iss = https://auth.local.gdelt-intel.dev`, short TTL `<= MCP_TOKEN_TTL_SEC`, fine-grained scopes `tools:hybrid_search` / `tools:query_event_metrics` / `resources:read`).
- Exact header-vs-body consistency (`MCP-Protocol-Version: 2026-07-28`, `Mcp-Method == body.method`, `Mcp-Name == params.name` on `tools/call`).
- Payload offloading over `HARNESS_MAX_TOOL_BYTES` (`4,096` bytes) into tenant-bound `artifacts` with `<= 1,024`-byte valid-JSON previews and immutable `audit_log` recording.

Checking the project environment (`uv run python -c "import importlib.metadata ..."`): official `mcp` SDK is not installed (`fastapi 0.166.0`, `httpx 0.29.0`, `redis 8.2.0`, `pydantic 2.14.4` are already present).

## Decision drivers and non-goals
- Direct byte-level inspection of HTTP headers vs parsed JSON-RPC body before dispatch so tampered `Mcp-Method` / `Mcp-Name` headers are caught and audited (`deny: header_body_mismatch`) without opaque middleware wrappers.
- Minimal dependency surface and zero session/SSE bookkeeping.
- Non-goal: interactive OAuth consent UI or external IdP integration (token exchange is an in-process RFC 8693-style gateway exchange, clearly documented as simplified).

## Options considered
1. **Option 1: Official `mcp` Python SDK:**
   - Not present in `pyproject.toml`/`uv.lock`; adding the SDK introduces fast-moving session/StreamableHTTP abstractions designed around older sessioned flows (`initialize` / `Mcp-Session-Id`) that would require monkey-patching to enforce `Mcp-Method` / `Mcp-Name` header parity and disable session maps.
2. **Option 2: Hand-rolled Stateless FastAPI JSON-RPC 2.0 Server + Hand-written `httpx` Client (`MCPClient`):**
   - Built directly on `fastapi` + `pydantic` (`extra="forbid"`) + `psycopg` + `redis.asyncio` already in our stack.
   - Zero session dicts, explicit RFC 9728 (`GET /.well-known/oauth-protected-resource`), explicit W3C `traceparent` extraction from `params._meta`, pinned SHA-256 `config/tools.lock.json`, and full testability across two independent `create_mcp_app()` ASGI instances behind a round-robin client.

## Chosen option and rationale
Choose **Option 2 (Hand-rolled FastAPI JSON-RPC 2.0 MCP `2026-07-28` server + hand-written `httpx` `MCPClient`)**. It enforces all wire-level invariants explicitly in ~800 lines of strict-typed Python (`mypy --strict`, `ruff`), adds zero external runtime dependencies, and pairs seamlessly with Redis-backed distributed rate limiting and PostgreSQL RLS + append-only `audit_log`.

## Security and privacy consequences
- **Identity & Confused-Deputy Prevention (`S4`):** Tool schemas omit `tenant_id`, `role`, and `user_id` completely (`extra="forbid"` rejects any injected identity key). Caller claims come strictly from verified `aud = mcp://gdelt-intel` ES256 JWTs minted via `auth/exchange.py`.
- **Oracle & Secret Protection:** Missing, expired, cross-tenant, and cross-role `artifact://<uuid>` reads return identical `-32004` JSON-RPC error payloads; `audit_log` hashes user IDs (`user_hash`) and canonical args (`args_sha256`), never storing raw queries or sensitive text.
- **Tool Poisoning / Rug-Pull Prevention:** `tools/list` returns canonical per-tool and overall `manifest_sha256`; `MCPClient` fails closed with `ManifestMismatchError` whenever server hashes diverge from `config/tools.lock.json`.
- **Parameterized SQL & Subprocess Ban:** `query_event_metrics` dispatches among three static parameterized SQL templates keyed by `group_by` under `SET LOCAL statement_timeout = 3000`.

## Reliability and performance consequences
- Distributed token-bucket / fixed-window rate limiting runs against Redis; when Redis is unreachable, `TenantRateLimiter` degrades fail-closed to a stricter per-instance in-memory cap (`max(1, limit // 4)`), never unbounded access.
- `hybrid_search` executes `ef_search=160` + `iterative_scan=relaxed_order` + CPU cross-encoder reranking capped to short candidate snippets (`<= 512` chars) under `asyncio.timeout(mcp_tool_timeout_sec)`.

## Reversibility and migration path
All protocol routing lives in `src/gdelt_intel/mcp_server/protocol.py` and `app.py`, cleanly decoupled from tool business logic (`tools.py`), policy (`policy.py`), and storage (`artifact_store.py`, `audit.py`). Swapping to an official SDK transport later leaves tools, policy, schemas, `config/tools.lock.json`, and `MCPClient` untouched.

## Validation plan and evidence
1. `>= 30` adversarial security & statelessness tests (`tests/security/test_mcp_security.py`) emitting `reports/security/mcp_suite_<ts>.json`.
2. `200`-call warm latency + offload distribution benchmark (`reports/mcp/latency_<ts>.json`).
3. Round-robin dual-instance statelessness test, fail-closed Redis fallback test, `audit_log` immutability test, and `scripts/gates/phase_4.sh`.

## Revisit trigger and owner
Revisit (`repository maintainer`) if external third-party MCP hosts require SSE/push notifications or if gateway deployment transitions to an external OAuth 2.1 Authorization Server with dynamic DCR / CIMD discovery.

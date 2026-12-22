# System Architecture — `gdelt-intel-rag`

## 1. Context Diagram

```mermaid
flowchart LR
    Analyst["Risk / Intelligence Analyst<br/>(Browser / AG-UI Client)"]
    GDELT["GDELT 2.0 Feeds<br/>(lastupdate.txt, Export, Mentions, GKG)"]
    TenantDocs["Frozen Synthetic Tenant Docs<br/>(acme_corp, beta_bank, test_adversarial)"]
    Gemini["Gemini API<br/>(google-genai)"]
    Platform["gdelt-intel-rag Platform<br/>(API Gateway + Agent + MCP + Postgres + Redis)"]

    Analyst -- "Bearer JWT (ES256) / AG-UI SSE" --> Platform
    GDELT -- "15-min Poll (MD5-verified)" --> Platform
    TenantDocs -- "Seed / Admin Upload" --> Platform
    Platform -- "Bounded Structured Prompts" --> Gemini
```

## 2. Container Diagram & Trust Boundaries

```mermaid
flowchart TB
    subgraph TB1["Trust Boundary 1: Untrusted Client Edge"]
        UI["Demo UI (web/index.html)<br/>Text-only rendering"]
    end

    subgraph TB2["Trust Boundary 2: FastAPI Gateway & Bounded Agent (:8000)"]
        API["FastAPI Gateway<br/>JWT Verify -> RequestAuthContext<br/>/health /whoami /query /stream /admin"]
        Cache["Redis Semantic Cache<br/>Partitioned by (tenant, role, window, filters, epoch)"]
        Agent["LangGraph 1.2 Harness<br/>Plan-before-read, Verify-then-stream"]
        Exchange["Token Exchange<br/>API JWT -> Short-lived MCP JWT"]
    end

    subgraph TB3["Trust Boundary 3: Stateless MCP Tool Server (:8001)"]
        MCP["MCP 2026-07-28 Server<br/>OAuth 2.1 Resource Server<br/>Allowlisted Read-Only Tools + Policy + Audit"]
    end

    subgraph TB4["Trust Boundary 4: Data & State Plane"]
        PG[("PostgreSQL + pgvector<br/>documents, chunks, events, artifacts, audit_log<br/>ACL B-tree + HNSW + GIN + RLS")]
        Redis[("Redis 7<br/>Semantic Cache & Rate Limits")]
        Ingest["Ingestion Worker / Cloud Run Job<br/>Slot Ledger, Dedup, Event Cards, ONNX Embedder"]
    end

    UI -- "HTTPS / Bearer JWT (aud=api://gdelt-intel)" --> API
    API --> Cache
    Cache --> Redis
    API --> Agent
    Agent --> Exchange
    Exchange -- "Bearer MCP JWT (aud=mcp://gdelt-intel)" --> MCP
    MCP -- "app_reader (RLS transaction-local)" --> PG
    MCP -- "Rate Limit" --> Redis
    Agent -- "app_checkpoint (IDs/primitives only)" --> PG
    Ingest -- "app_writer" --> PG
```

## 3. Trust Boundaries Summary

| Boundary | Transition | Security Enforcement |
|---|---|---|
| **TB1: Internet → API Gateway** | Untrusted HTTP request → `RequestAuthContext` | ES256 JWT signature, `iss`, `aud=api://gdelt-intel`, `exp`, `nbf` checked; body/query identity claims ignored (`S1`). |
| **TB2: API Gateway → MCP Server** | User-scoped agent → Tool server | In-process token exchange mints short-lived MCP JWT (`aud=mcp://gdelt-intel`, scoped); auth context never placed in tool schemas or LLM args (`S4`, `S6`). |
| **TB3: App / MCP → PostgreSQL** | Application query → Multi-tenant rows | SQL ACL predicate before `ORDER BY/LIMIT` (`S2`) + `FORCE ROW LEVEL SECURITY` on `app_reader` with transaction-local `set_config(..., true)` (`S3`). |
| **TB4: Ingestion → GDELT 2.0** | External public feed → Corpus | Size + MD5 verification, slot ledger, deterministic event-card rendering, `untrusted_text=true` flagging, zero article scraping. |

## 4. Protocol Boundaries

| Protocol | Boundary | Status in `gdelt-intel-rag` |
|---|---|---|
| **MCP (`2026-07-28`)** | Agent ↔ Tools & Data | Implemented in Phase 4: stateless HTTP (`POST /mcp`), no `initialize` or `Mcp-Session-Id`, routing headers (`MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`), `_meta` context, `artifact://` state handles. |
| **AG-UI** | Agent Backend ↔ UI | Implemented in Phase 5: typed SSE (`RUN_STARTED`, `STEP_*`, `TOOL_CALL_*`, `TEXT_MESSAGE_*`, `CUSTOM`, `RUN_FINISHED`), verify-then-stream semantics. |
| **A2A** | Agent ↔ External Agents | Architecture spec only: static Agent Card and delegation note (not exposed as an active endpoint). |

## 5. Data-Flow Summary
1. **Ingestion (Phase 1+):** Polls GDELT 2.0 feeds, verifies MD5/size, tracks slots in `ingestion_slots`, deduplicates by `GLOBALEVENTID` and content SHA-256, renders deterministic event cards, embeds with CPU ONNX (`fastembed`), and upserts idempotently as `app_writer`.
2. **Query & Retrieval (Phase 2–6):** FastAPI verifies the ES256 JWT into a frozen `RequestAuthContext`, checks per-tenant backpressure and the partitioned Redis semantic cache, runs the bounded LangGraph harness (`plan_tools` before any retrieval), exchanges for an MCP-audience token, calls stateless MCP tools (`hybrid_search` / `query_event_metrics`), reranks, verifies citations deterministically, sanitizes output, and streams verified AG-UI events.

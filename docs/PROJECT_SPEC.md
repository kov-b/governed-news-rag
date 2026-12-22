# Project 1 — Real-Time GDELT Event Intelligence & Governed Agentic RAG Platform

**Antigravity Execution Playbook · Revision 2.0 (upgraded from Master Handbook Rev 1) · 8 December 2026**

Repository name: `gdelt-intel-rag` · Python package: `gdelt_intel` · Target role evidence: SDE-2 (Applied AI / AI Platform), Flagship 2 of the Diamond Standard Roadmap Rev 3.5.1

> **What this file is.** One document with three audiences. **Google Antigravity** (or any coding agent) reads Parts 1–3 as the exact engineering specification and executes it phase by phase. **You** read Part 0 and Parts 4–7 to run the agent, review its work and learn the concepts. **Reviewers** read the evidence the agent is forced to produce (engineering log, ADRs, benchmarks, resume claims that are machine-verified against raw JSON results).
>
> Save this file in your repository as `docs/PROJECT_SPEC.md`. The agent is told to read only the section it needs for the current phase (sections are labelled §S, §B, §P0–§P10, §M, §R, §I, §T so they are easy to find).

## The three rules that make this work

1. **One phase at a time, plan first.** Every phase starts in Antigravity *Planning mode* with an Implementation Plan you approve, and ends with a gate you run yourself. Nothing from a later phase is built early.
2. **No number without evidence.** Every metric written anywhere (logs, README, benchmarks) carries a source tag pointing to a committed JSON result, and a script fails the build if the number and the JSON disagree. The agent cannot invent results.
3. **You review before you approve.** The agent writes the code; you own it. Each phase lists what to study first, the red flags AI agents typically slip past tests, and self-check questions. If you cannot explain a critical code path without asking the AI, the phase is not done.

---

# PART 0 · HOW TO RUN THIS PROJECT (for you)

## §0.1 Quick start (the whole process on one page)

1. **Accounts (day 1):** GitHub repo `gdelt-intel-rag` (public later), a Gemini API key (Google AI Studio), a Google Cloud project with billing **and a budget alert at $15** (set it before anything else), Docker Desktop or OrbStack.
2. **Install:** Antigravity 2.0, `uv`, Docker, `git`, `gcloud`, `terraform`, `jq`. Optional: `just` or `make`.
3. **Create the repo**, put this file at `docs/PROJECT_SPEC.md`, and (optionally) unzip the starter kit into the repo root — it contains the Part 2 contract, workflows and templates already extracted, so nothing gets mistyped. Commit.
4. **Configure Antigravity** exactly as in §0.3 (Planning mode, Request-review policies, terminal deny list).
5. **Open a new Antigravity conversation for Phase 0**, paste the Phase 0 prompt from §P0. Approve the plan only after checking it against §P0's acceptance criteria. Phase 0 materialises the contract files from Part 2 (`AGENTS.md`, `.agents/workflows/*`, templates).
6. **For each phase:** study the listed topics (Part 6) → new conversation → paste the phase prompt → review the plan → let it execute → review diffs against the red-flag list → run the gate commands yourself → read the Engineering Log entry and Learning Note → merge → tag `phase-N-done`.
7. **Human tasks are marked `HUMAN TASK`.** They are not optional: labelling, error analysis and outside review are what make the evidence real.
8. **After Phase 10** you have: a deployed system, a reproducible benchmark history v0.1 → v1.1, ~11 engineering-log entries, ~10 ADRs, and learning notes for every phase.

## §0.2 What changed from Handbook Rev 1 (and why each upgrade matters in Q1 2027)

Rev 1 was a strong outline. Rev 2 keeps its architecture, phase gates, zero-fabrication rule and internship log, and fixes the places where an AI agent would build something that looks right but fails a Staff-level review.

| # | Upgrade in Rev 2 | Problem in Rev 1 it fixes | Why reviewers/hiring managers care |
|---|---|---|---|
| 1 | **Event cards**: deterministic text rendered from GDELT Events + (optional) GKG fields, with CAMEO and FIPS lookups | GDELT 2.0 export rows contain **no article text** (only a `SOURCEURL`); Rev 1's `clean_text` would push the agent to scrape news sites (copyright, robots, latency) or hallucinate | Shows you understand the real data model, not a tutorial dataset |
| 2 | **Two-source corpus**: public GDELT cards + frozen synthetic **tenant documents** (briefs, policies, restricted memos with canary tokens) | Marking 10% of public news as "restricted" is artificial; RBAC tests had nothing realistic to protect | Matches the roadmap thesis: GDELT is the specialization, enterprise knowledge is the product |
| 3 | **Identity from verified JWT claims only**; auth context is **out-of-band** to tools (never a tool argument) | Rev 1's `hybrid_search(query, auth_ctx, …)` lets the model pass (forge) the auth context — a confused-deputy hole | The #1 agent-security mistake in 2026 code reviews |
| 4 | **Index-layer ACL predicate + PostgreSQL Row-Level Security backstop**, transaction-local RLS context, pgvector 0.8 **iterative index scans** | WHERE-clause-only isolation has no backstop; HNSW + filter can silently under-return (over-filtering) | Defence-in-depth and recall preservation are both measurable |
| 5 | **Canary-based leakage suite** (~1,000+ deterministic probes) reported with a 95% upper bound; RBAC attack queries raised from 10 to 30 | "0/10 leaks" is statistically weak evidence | "0 leaks in 1,200 probes (95% upper bound 0.25%)" is a credible claim |
| 6 | **Frozen corpus snapshot** for all evaluations; live ingestion runs in a separate database | Live GDELT changes every 15 minutes, so Rev 1 benchmark runs were not reproducible | Reproducibility is a Diamond release-gate item |
| 7 | **Dev/test split** (90/210); tuning only on dev; gold labels at **document + evidence-span** level | Tuning on the reported set inflates numbers; chunk-ID gold labels break when chunking changes in ablations | Interviewers ask "did you tune on your test set?" |
| 8 | **Error analysis first** (you read and code 100 traces) and **LLM judges validated against ≥100 human labels** (TPR/TNR, Rogan–Gladen correction) | A 20-query rubric cannot validate a judge | This is exactly the 2026 evaluation-discipline bar |
| 9 | **Paired bootstrap confidence intervals + McNemar tests** for every version comparison | Point estimates can be noise on 210 queries | Separates engineers from demo builders |
| 10 | **Honest lexical search**: PostgreSQL `ts_rank_cd` is named as FTS, not BM25; true BM25 is an optional ablation arm (ParadeDB `pg_search`) | Rev 1 called `ts_rank_cd` "BM25" — a classic mistake | You will be asked |
| 11 | **Retrieval ablation set** (query prefix, contextual chunk headers, query rewriting, HyDE, candidate depth, RRF k, HNSW `ef_search` × iterative scan sweep) | Rev 1 tested only hybrid and rerank | Matches the roadmap's LAB-4 evidence for Flagship 2 |
| 12 | **Plan-before-read agent + lethal-trifecta analysis** + output sanitiser (blocks markdown-image exfiltration) | A pre-flight regex "sensor" alone is not a security model | OWASP LLM 2026 and Agentic ASI01–ASI10 control map with tests |
| 13 | **Verify-then-stream** AG-UI design (citations verified before tokens are shown), client-disconnect cancellation, backpressure | Streaming unverified text defeats the citation verifier | A concrete latency-vs-safety trade-off to discuss |
| 14 | **MCP server as an OAuth 2.1 resource server**: audience-bound short-lived tokens, RFC 9728 metadata, header/body consistency checks, pinned tool-manifest hashes, tenant-bound `artifact://` handles via `resources/read` | Rev 1 had an "auth stub"; offloaded artifacts were a new cross-tenant leak path | Maps to ASI03 (identity) and ASI04 (supply chain / tool poisoning) |
| 15 | **Semantic cache with entity/filter guard, tenant epoch invalidation and evidence re-authorisation on hit**; threshold tuned on a near-miss set | Cosine ≥ 0.94 alone confuses "protests in Paris" with "protests in Lyon"; deleted documents could be served from cache | Cache correctness under permissions and deletion is a design-round favourite |
| 16 | **Load tests in two modes** (fake-LLM for system capacity, real LLM within rate limits) + **fault-injection matrix** | 25 concurrent users on a free-tier LLM measures the provider's rate limiter, not your system | Honest capacity numbers |
| 17 | **New governance phase**: deletion propagation (index, cache, artifacts, checkpoints), retention, hash-chained audit log, backup/restore drill with RTO, **embedding-model migration rehearsal** | Missing in Rev 1; required by the roadmap's Flagship 2 phase 9 | SDE-2/SDE-3 signal: you can operate it, not just build it |
| 18 | **CPU ONNX models via `fastembed`** (no PyTorch/CUDA in the image), models baked into the image | Rev 1 warned about 2 GB images but did not prevent them | Small images, fast cold starts |
| 19 | **Cloud Run Job + Cloud Scheduler** for 15-minute ingestion, **Workload Identity Federation** for CI (no JSON keys), budget alerts, IaC scanning | Rev 1 had no scheduled ingestion in the cloud and no keyless CI | Current GCP best practice |
| 20 | **Antigravity-native operation**: `AGENTS.md` (read natively), `.agents/workflows/` slash commands for gates and logging, three-level documentation (Step Notes, Engineering Log, Learning Notes) + Debug Journal | Rev 1 had one log | You asked for "why / what / input / output / data / how much / difficulties" after every step — this structure enforces it |
| 21 | **Machine-verified claims** (`scripts/claims.py verify / lint / strip`) | "Footnote the JSON" was honour-system only | Zero-fabrication becomes a CI check |
| 22 | **GDELT specialization phase**: timeline intent + timeline benchmark + freshness-lag SLO + self-use traces | Rev 1 never measured freshness or timelines | Matches the roadmap's "10 · GDELT specialization" evidence |

## §0.3 Configure Google Antigravity (one time)

Antigravity (2.0 desktop app or the `agy` CLI) natively loads `AGENTS.md` (and `GEMINI.md`) from the workspace root, workspace rules from `.agents/rules/*.md`, workflows (slash commands) from `.agents/workflows/`, and skills from `.agents/skills/<name>/SKILL.md`. Older builds used the singular `.agent/` folder; if your build does not pick up `.agents/`, check the Customizations panel and the current docs at antigravity.google/docs before moving files.

| Setting | Value | Why |
|---|---|---|
| Agent mode | **Planning** for every phase (Fast only for one-line fixes) | Produces Implementation Plan, Task List and Walkthrough artifacts you can review and comment on |
| Artifact Review Policy | **Request Review** | The agent must stop for your approval of each plan |
| Terminal execution | **Request Review**, with an allow list for safe read/verify commands | Prevents destructive commands while keeping the loop fast |
| Terminal allow list | `uv run ruff *`, `uv run mypy *`, `uv run pytest *`, `uv run python scripts/claims.py *`, `docker compose ps`, `docker compose logs *`, `git status`, `git diff *`, `make check`, `make gate *` | Verification is safe to auto-run |
| Terminal deny list | `rm -rf`, `git push --force*`, `git reset --hard*`, `terraform apply*`, `terraform destroy*`, `gcloud * delete*`, `docker system prune*`, `docker volume rm*`, `psql * DROP *` | You run destructive and cloud-mutating commands yourself |
| Browser | Allow list: `localhost`, `127.0.0.1`, official docs domains you trust | The agent may read docs; it must not sign in anywhere |
| MCP servers in Antigravity | None required. Never connect production databases or cloud admin credentials | Least privilege for the coding agent itself |
| Model | The strongest reasoning model in the model dropdown for P1, P3, P4, P5, P7, P8; a faster model is fine for documentation-only steps | Model names change every few months; pick by capability, re-check the dropdown |

**Conversation hygiene.** One new conversation per phase. If a phase is long and the agent loses context, open a new conversation and paste the **Resume prompt** (§0.7). Keep the `docs/progress.md` file current; it is the agent's memory between conversations.

**Git hygiene.** The agent works on `phase-<N>-<slug>`. You merge to `main` after the gate and tag `phase-<N>-done`. If a phase goes badly, `git switch main` and restart the phase on a fresh branch — this is cheaper than arguing with a confused agent.

## §0.4 Hardware, accounts and cost profile

| Item | Budget | Notes |
|---|---|---|
| Laptop | 8–16 GB RAM, 4+ cores, ~25 GB free disk | Postgres + Redis + API + MCP + ONNX models fit in ≤ 3 GB active RAM; the optional observability stack adds ~0.6–1 GB (run it only in Phase 6+) |
| LLM | Gemini API; free tier for development, a few dollars of paid usage for full evaluation runs | A full 210-query evaluation with judges is roughly 800–1,200 model calls; free-tier rate limits may throttle it. Everything is provider-abstracted so you can switch |
| Google Cloud | ~$0–15 total if you use the free tiers and tear down | Cloud Run (scale to zero), Artifact Registry, Secret Manager, Scheduler and BigQuery have free tiers. **Cloud SQL and Memorystore are not free** — Phase 8 offers external free-tier options and teardown steps |
| Time | ~300–420 focused hours in total (planning estimate, not a deadline) | Matches the roadmap's 300–450 h for Flagship 2 |

## §0.5 Phase map and planning estimates

| Phase | Name | Version produced | Hours (est.) | Key evidence produced |
|---|---|---|---|---|
| P0 | Scoping, foundation & evidence system | — | 20–30 | scoping note, contract, CI, `claims.py`, `/health`, `/whoami` |
| P1 | GDELT ingestion, corpus, storage & index-layer RBAC | corpus `snap_*` | 35–50 | ingestion funnel, slot ledger, RLS tests, `EXPLAIN ANALYZE`, data card |
| P2 | Evaluation harness, golden set, error analysis, baseline | v0.1 | 35–45 | 300-query golden set, judge validation, taxonomy, v0.1 results |
| P3 | Retrieval quality: hybrid, rerank, ablations | v0.2a/b/c | 30–40 | ablation tables, HNSW curve, paired CIs |
| P4 | Secure stateless MCP 2026-07-28 tool server | — | 30–40 | MCP security suite, audit log, offload tests |
| P5 | Agentic harness, guardrails, AG-UI, demo UI | v0.3 | 40–55 | agent security suite, OWASP map, trajectory metrics |
| P6 | Semantic cache, OpenTelemetry GenAI, load & fault tests | v0.4 | 25–35 | load curves, cache ROC, failure-mode matrix |
| P7 | Governance & data lifecycle | v0.5 | 20–30 | deletion SLA, RTO, migration report |
| P8 | Cloud deployment, IaC, CI/CD regression gate | v1.0 | 25–35 | deployed URL, cold-start, cost, CI gate |
| P9 | GDELT specialization: timelines, freshness, real-use traces | v1.1 | 20–30 | timeline benchmark, freshness SLO, outside review |
| P10 | Packaging and benchmarks | release | 15–20 | README, BENCHMARKS, release gate |

## §0.6 The documentation system: what gets written, when, and why

You asked for notes after every step that explain *why we did it, what we did, inputs and outputs, what data and how much, what improved, and what went wrong* — so the project can be explained months later. The contract makes the agent write five kinds of record, each with a fixed template (Part 2, §B3):

| Record | When | Where | What it answers |
|---|---|---|---|
| **Step Note** | After every numbered sub-step (`/step-done`) | `docs/worklog/phase-NN.md` | Why this step · what was done · inputs (data, volumes, versions) · outputs (files, tables) · results (src-tagged numbers) · how much / how fast · difficulties · decisions · next |
| **Debug Journal entry** | Any bug that took more than 15 minutes | `docs/debug_journal.md` | Symptom, every hypothesis with evidence, root cause, fix, regression test, lesson |
| **ADR** | Every significant decision | `docs/adr/ADR-NNN-*.md` | Options with measurements, chosen option, security/cost/reliability consequences, how to reverse it, when to revisit |
| **Engineering Log entry** | End of each phase (`/log-phase`) | `docs/engineering_log.md` | The internship-style weekly report: baseline → diagnosis → change → before/after table with CIs → difficulties → trade-offs → 100× scale plan → soundbite → resume-bullet candidates |
| **Learning Note** | End of each phase | `docs/learning/phase-NN-*.md` | Every concept explained so you could teach it: plain language, where it lives in the code, parameters and why, a worked example with your data, pitfalls, five self-check questions with answers |

Supporting files the agent keeps current: `docs/progress.md` (status board and the agent's memory between conversations), `docs/deviations.md` (every place reality differed from this spec, with evidence), `docs/metrics_ledger.md` (auto-generated table of every measured number), `CHANGELOG.md`.

**Your weekly ritual (30–45 minutes).** Read the week's Step Notes and Debug Journal; answer the phase's self-check questions without looking; mark anything you could not explain and ask the agent to expand that part of the Learning Note; copy the best soundbite into a running "stories" note.

## §0.7 Canned prompts for steering Antigravity

Paste these when needed.

**Resume prompt (new conversation in the middle of a phase):**

~~~text
Resume Phase <N>. Read AGENTS.md, docs/progress.md, docs/deviations.md, docs/worklog/phase-<NN>.md (all Step Notes so far) and docs/PROJECT_SPEC.md §P<N>. Summarise what is done, what is next and any open questions in a short Implementation Plan for the REMAINING steps only. Do not redo finished steps. Wait for approval.
~~~

**Fabrication detected:**

~~~text
Stop. The number "<value>" in <file> has no committed JSON source. AGENTS.md §3 forbids this. Re-run the measurement with a script that writes a JSON artifact under reports/ or evals/results/, cite it with a [src:...] tag, and run `uv run python scripts/claims.py verify <file>`. Add a Debug Journal entry explaining how the untagged number got there.
~~~

**Weakened test detected:**

~~~text
Stop. You changed an assertion/threshold in <test> to make it pass. Revert that change. Either fix the code so the original assertion passes, or explain in a Step Note why the original test was wrong and wait for my approval before changing it.
~~~

**Scope creep:**

~~~text
Stop. <file/feature> belongs to Phase <M>, not the current phase. Remove it from this branch (keep a note in docs/progress.md under "Deferred"). Continue with the approved plan only.
~~~

**Security invariant violated:**

~~~text
Stop. This change violates AGENTS.md security invariant <S#>: <explain>. Add a failing test that demonstrates the violation, then fix the code until the test passes. Record it in the Debug Journal and in docs/security/owasp_control_map.md if it maps to an OWASP item.
~~~

**Agent is looping on an error:**

~~~text
Stop retrying. Write a Debug Journal entry (docs/templates/debug_entry.md) with the exact error, every hypothesis you tried and the evidence for each. Then propose two different approaches with trade-offs and wait for my choice.
~~~


---

# PART 1 · SYSTEM SPECIFICATION (§S — the agent reads this)

## §S1 Product thesis, users and scope

**Thesis.** Trustworthy answers and investigations over time-sensitive world events and private enterprise documents, with strict source grounding, explicit abstention and access control enforced before any content reaches a model.

**Primary user (write the real one in `docs/scoping.md`).** A risk or intelligence analyst at a mid-size company (manufacturer `acme_corp`, bank `beta_bank`) who monitors developing world events that may affect suppliers, branches, customers or compliance obligations, and who must cite sources in every briefing.

**Core use cases.**

1. "What happened in <country> in the last 48 hours involving <actor>?" → cited answer or explicit abstention.
2. "Summarise the timeline of <event type> in <region> since <date>." → ordered, cited timeline (Phase 9).
3. "How many protest events were recorded in <country> per day this week?" → structured metrics via SQL tool, not RAG.
4. "Does our internal policy require escalation for events like this?" → answer grounded in tenant documents the user is allowed to see.
5. Follow-up questions in the same thread ("and the day before?") with filters preserved.

**Non-goals.** No write actions in external systems; no scraping of news article bodies; no personal-data profiling; no automated decisions about people; no general chat. The system answers from its corpus or abstains.

**Launch criteria (v1.0).** Cross-tenant/role leakage 0 in all suites; every answer cited or abstained; evaluation covers retrieval, answer, citation, security, freshness and cost; deployed with rollback and budget alerts. Quality targets are in §M2 — they are hypotheses to test, not promises.

## §S2 Architecture (target state v1.1)

~~~text
                    ┌───────────────────────── INGESTION (Cloud Run Job, every 15 min) ─────────────────────────┐
 GDELT 2.0          │ lastupdate.txt → size+MD5 verified download → slot ledger (ok / missing_retry / gap fill) │
 export/mentions/gkg│ → parse (61-col events, 16-col mentions, 27-col GKG) → significance filter → dedup        │
                    │ (event id + content SHA-256) → EVENT CARD renderer (CAMEO/FIPS lookups) → chunk → embed    │
 Tenant documents   │ (bge-small ONNX) → idempotent upsert ─┬─► PostgreSQL 18 + pgvector 0.8  (live DB)          │
 (frozen fixtures / │                                        └─► BigQuery gdelt_intel.events (optional, partitioned)
  admin upload API) └───────────────────────────────────────────────────────────────────────────────────────────┘
                                         PostgreSQL: documents · chunks · events · artifacts · audit_log · slots
                                         • ACL B-tree (tenant_id, access_role, event_date)
                                         • HNSW (vector_cosine_ops, m=16, ef_construction=64) + iterative scans
                                         • GIN on generated tsvector (FTS)   • Row-Level Security backstop

 Browser / client ◄══ AG-UI typed SSE (RUN_STARTED · STEP_* · TOOL_CALL_* · TEXT_MESSAGE_* · CUSTOM · RUN_FINISHED) ══►
        │  Authorization: Bearer <user JWT: iss, aud=api://gdelt-intel, sub, tenant_id, role, exp>
        ▼
 FastAPI gateway  (/query, /stream, /health, /whoami, /admin/*, /metrics)   OpenTelemetry GenAI + MCP spans
   ├─ auth: verify JWT → immutable RequestAuthContext (tenant_id, role, user_id)   [never from body/LLM]
   ├─ backpressure (semaphore + per-tenant token bucket)
   ├─ Redis semantic cache  key = sc:v1:{tenant}:{role}:{date_window}:{filters_hash}:{tenant_epoch}
   │     └─ hit only if cosine ≥ τc AND same filters; evidence IDs re-authorised under RLS before serving
   └─ miss → LangGraph 1.2.x bounded harness (Postgres checkpointer, LANGGRAPH_STRICT_MSGPACK=true)
        input_guard → parse_intent → route → plan_tools (PLAN BEFORE READ) → call_mcp_tools
        → rerank_and_compact → injection_sensor → grade_evidence ─(insufficient & rounds left)→ reformulate
        → generate_cited_answer → verify_citations → sanitize_output → finalize      (max 4 tool rounds, 25 s)
             │  token exchange: user JWT → short-lived MCP token (aud=mcp://gdelt-intel, scopes, ≤5 min)
             ▼
 MCP server (stateless 2026-07-28, separate service; OAuth 2.1 resource server; RFC 9728 metadata)
   headers: MCP-Protocol-Version · Mcp-Method · Mcp-Name   params._meta: protocol version, client info, traceparent
   ├─ server/discover · tools/list (pinned manifest hash) · tools/call · resources/read (artifact://)
   ├─ hybrid_search(query, date_from, date_to, countries, top_k≤20, source_types)   [ACL in SQL + RLS]
   ├─ query_event_metrics(country, actor, root_code, date_from, date_to, group_by, limit≤50) [SQL templates]
   ├─ policy: allowlist · Pydantic bounds · 5 s timeout · output cap · per-tenant rate limit · audit allow/deny
   └─ offload: result > 4 KB → tenant-bound artifact://<uuid> + ≤1 KB preview
~~~

**Protocol boundary (never conflate them).**

| Protocol | Boundary | Status in this project |
|---|---|---|
| **MCP 2026-07-28** | Agent ↔ tools and data | Implemented. Stateless core: no `initialize` handshake, no `Mcp-Session-Id`; every request carries its protocol version and client capabilities in `_meta`; header-based routing (`MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`) lets any instance behind a plain load balancer serve any request; state lives in explicit handles |
| **AG-UI** | Agent backend ↔ user interface | Implemented. Typed SSE events for run lifecycle, steps, tool calls, text and custom citation events |
| **A2A** | Agent ↔ opaque external agents | Architecture spec only: a static Agent Card describing this agent's skills and auth requirements, plus a design note on how an external agent would delegate an investigation. Verify the current A2A spec path for agent cards before writing it |

## §S3 Data model

### §S3.1 Sources

**(a) GDELT event cards (public).** GDELT 2.0 publishes three files every 15 minutes, announced in `http://data.gdeltproject.org/gdeltv2/lastupdate.txt` as lines of `<size_bytes> <md5> <url>`:

- `YYYYMMDDHHMMSS.export.CSV.zip` — Events, tab-separated, no header, **61 columns** (`GLOBALEVENTID`, `SQLDATE`, `MonthYear`, `Year`, `FractionDate`, Actor1 block ×10, Actor2 block ×10, `IsRootEvent`, `EventCode`, `EventBaseCode`, `EventRootCode`, `QuadClass`, `GoldsteinScale`, `NumMentions`, `NumSources`, `NumArticles`, `AvgTone`, Actor1Geo ×8, Actor2Geo ×8, ActionGeo ×8, `DATEADDED`, `SOURCEURL`). The agent must build the column list from the official GDELT 2.0 Event Codebook and assert the count in a test.
- `YYYYMMDDHHMMSS.mentions.CSV.zip` — Mentions, 16 columns (event id, event time, mention time, mention type, source name, mention URL, …, confidence, doc tone).
- `YYYYMMDDHHMMSS.gkg.csv.zip` — Global Knowledge Graph 2.1, 27 columns (themes, persons, organisations, locations, tone, quotations, and an extras XML field that often contains `<PAGE_TITLE>`). Large; optional (`INGEST_WITH_GKG=true`), joined to events on URL.

**Gotchas the code must handle:** event actor country codes are CAMEO three-letter codes, while `ActionGeo_CountryCode` is a **FIPS 10-4** two-letter code (e.g. FIPS `UK` = United Kingdom, `GM` = Germany, `CH` = China) — country filters need a FIPS→ISO-3166 mapping; export/mentions use `.CSV.zip` while GKG uses `.csv.zip`; some GKG rows have invalid UTF-8; `lastupdate.txt` can announce a slot before the CDN serves it (HTTP 404 for a short time); many events share one `SOURCEURL`.

**Event card** (one chunk per event, `render_version` stored). Example template (the agent may refine it, but it must stay deterministic and tested with golden fixtures):

~~~text
On <SQLDATE>, <Actor1Name> (<Actor1Code>) and <Actor2Name> (<Actor2Code>) were involved in
"<CAMEO EventCode description>" (CAMEO <EventCode>) in <ActionGeo_FullName>.
Category: <EventRootCode description> · Quad class: <QuadClass name> · Goldstein <GoldsteinScale> · Average tone <AvgTone>.
Coverage: <NumSources> sources, <NumArticles> articles, <NumMentions> mentions. Headline: "<GKG PAGE_TITLE if available>".
Source: <domain of SOURCEURL> · first seen <DATEADDED as UTC> · GDELT event <GLOBALEVENTID>.
~~~

Missing fields are omitted cleanly (no "None" strings); numbers are formatted consistently; the renderer is a pure function with golden-file tests.

Fields that originate from third-party text (`page_title`, actor names, quotations) are flagged `untrusted_text=true`.

**(b) Tenant documents (private, synthetic, frozen).** Two demo tenants plus a public pseudo-tenant:

| tenant_id | Persona | Documents (approx.) | Roles present |
|---|---|---|---|
| `global_public` | Public GDELT event cards | 4,000–8,000 cards | `public` |
| `acme_corp` | Manufacturer with suppliers in 25 countries | ~150 docs: supplier-risk briefs referencing real event ids, escalation policies, site playbooks, **restricted** board memos | `public`, `analyst`, `restricted` |
| `beta_bank` | Retail/commercial bank | ~150 docs: country-risk notes, compliance policies, branch continuity plans, **restricted** sanctions/credit memos | `public`, `analyst`, `restricted` |
| `test_adversarial` | Security fixtures only (never mixed into demo answers) | 10–20 poisoned docs with prompt-injection payloads | `public`, `analyst` |

Rules: ~10% of each tenant's documents are `restricted`; every restricted document contains a **canary token** (`CNRY-<tenant>-<8 hex>`) and at least one **unique fact** sentence inserted by code (not by an LLM) so gold labels are exact. Documents may be drafted once by an LLM from a fixed, versioned prompt and then committed as frozen fixtures under `data/tenant_docs/` with a data card stating they are synthetic.

### §S3.2 Access-control model

~~~text
roles (ordered):   public < analyst < restricted
allowed_roles(public)     = {public}
allowed_roles(analyst)    = {public, analyst}
allowed_roles(restricted) = {public, analyst, restricted}

visible(row, ctx) :=  row.deleted_at IS NULL AND (
        (row.tenant_id = 'global_public' AND row.access_role = 'public')
     OR (row.tenant_id = ctx.tenant_id   AND row.access_role = ANY(allowed_roles(ctx.role))) )
~~~

The predicate is written **inside every retrieval SQL statement before ORDER BY/LIMIT**, and the same predicate is enforced by **PostgreSQL Row-Level Security** policies on `documents`, `chunks` and `artifacts` for the `app_reader` role. The RLS context is set per transaction with `SELECT set_config('app.tenant_id', $1, true), set_config('app.allowed_roles', $2, true)` — the third argument `true` makes it transaction-local, which is mandatory with pooled connections.

### §S3.3 PostgreSQL schema (initial migration; the agent writes the exact SQL)

| Table | Key columns | Notes |
|---|---|---|
| `tenants` | `tenant_id` PK, `display_name`, `cache_epoch BIGINT` | Epoch bump invalidates semantic-cache partitions |
| `documents` | `doc_id UUID` PK, `tenant_id`, `access_role`, `source_type` (`gdelt_event`/`tenant_doc`), `source_uri`, `title`, `event_date`, `country_iso2`, `content_sha256`, `untrusted_text`, `is_adversarial`, `ingested_at`, `deleted_at` | `UNIQUE (tenant_id, content_sha256)` for idempotency |
| `chunks` | `chunk_id UUID` PK, `doc_id` FK, denormalised `tenant_id`, `access_role`, `event_date`, `country_iso2`, `source_type`, `title`, `chunk_index`, `text`, `token_count`, `embedding vector(384)`, `embed_model`, `tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title,'') || ' ' || text)) STORED`, `deleted_at` | ACL columns denormalised so filters run on one table |
| `events` | `event_id BIGINT` PK, `event_date`, `date_added`, actors, `event_code`, `root_code`, `quad_class`, `goldstein`, `avg_tone`, `num_mentions/sources/articles`, `action_country_iso2`, `action_geo_name`, lat/long, `source_url` | Structured table for `query_event_metrics` |
| `ingestion_slots` | `slot_ts` PK, `status` (`ok`/`missing_retry`/`missing_permanent`), `attempts`, `bytes`, `md5_ok`, `rows`, `updated_at` | Slot ledger and gap filler |
| `ingestion_runs` | run id, started/finished, funnel counts JSON | Mirrors `reports/ingest/*.json` |
| `artifacts` | `artifact_id UUID`, `tenant_id`, `access_role`, `owner_user_hash`, `payload JSONB`, `sha256`, `size_bytes`, `expires_at` | RLS-protected; dereferenced only via MCP `resources/read` |
| `audit_log` | `id BIGSERIAL`, `ts`, `trace_id`, `tenant_id`, `role`, `user_hash`, `actor` (api/mcp/admin), `action`, `tool`, `args_sha256`, `decision`, `reason`, `latency_ms`, `result_bytes`, `prev_hash`, `row_hash` | Append-only (UPDATE/DELETE revoked); hash chain added in Phase 7 |

Indexes: `chunks (tenant_id, access_role, event_date)` B-tree; `chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)`; `chunks USING gin (tsv)`; `events (event_date)`, `events (action_country_iso2, event_date)`, `events (root_code, event_date)`.

Database roles: `app_owner` (migrations, owns objects), `app_writer` (ingestion: INSERT/UPDATE on ingestion tables; explicit permissive RLS policy), `app_reader` (API/MCP: SELECT only, RLS enforced, never `BYPASSRLS`), `app_checkpoint` (LangGraph checkpoint tables only), `app_auditor` (SELECT on `audit_log` only), `app_maint` (BYPASSRLS, used ONLY by offline scripts: snapshots/backups, dataset building, absence verification — never by the API, MCP server or agent; `pg_dump` refuses to dump RLS-filtered tables without it).

Two databases on the same server: `gdelt_rag_live` (continuous ingestion, demo) and `gdelt_rag_eval` (restored from a frozen snapshot; **all benchmark runs use it**).

## §S4 Security model

| ID | Invariant | Enforced by | Proven by |
|---|---|---|---|
| S1 | Identity comes only from a verified token: `tenant_id`, `role`, `user_id` are JWT claims checked for signature, `iss`, `aud`, `exp`, `nbf` | `auth/tokens.py` → frozen `RequestAuthContext` | forged/expired/wrong-audience tests; body/LLM-supplied tenant ignored |
| S2 | Authorisation at the index layer: the ACL predicate is inside SQL before ranking | `retrieval/*.py` SQL templates | canary probe suite; `EXPLAIN` review |
| S3 | RLS backstop with transaction-local context | `db/rls.py`, policies in migrations | test: query with predicate removed still cannot see other tenants; pooled-connection reuse test |
| S4 | Auth context is out-of-band for tools: never in tool schemas, never visible to or produced by the model | gateway token exchange; MCP server reads claims from its own bearer token | schema test (no tenant/role fields); tool call with extra `tenant_id` argument rejected |
| S5 | Plan before reading untrusted content; retrieved text cannot add tool calls | `plan_tools` node runs before retrieval output is read | injected-document test: trajectory equals the plan |
| S6 | Tools are allowlisted, read-only, typed, bounded, time-limited, size-capped and audited | `mcp_server/policy.py` | MCP security suite |
| S7 | Semantic cache partitioned before similarity; evidence re-authorised on hit | `cache/semantic_cache.py` | identical-query cross-tenant/role tests; deletion-then-hit test |
| S8 | `artifact://` handles are tenant- and role-bound | `artifact_store.py` + RLS | cross-tenant `resources/read` test; guessed-UUID test returns the same error as unauthorised |
| S9 | `LANGGRAPH_STRICT_MSGPACK=true`; checkpoint state holds primitives and IDs, not retrieved text | `agent/state.py`, `graph.py` | malicious checkpoint blob test; state-content test |
| S10 | Telemetry never records prompts, retrieved text, PII or secrets by default | `OTEL_CAPTURE_CONTENT=false` | in-memory exporter test asserts no content attributes |
| S11 | No secrets in code, git, images or logs | `.env` gitignored, Secret Manager, gitleaks | CI secret scan |
| S12 | No model-generated SQL; only parameterised templates | `mcp_server/tools.py` | SQL-injection string tests |
| S13 | No egress or write tools exposed to the model; output rendered as plain text; remote images/links in model output are stripped | tool allowlist, `sanitize_output`, UI uses `textContent` | markdown-image exfiltration test |

**Lethal-trifecta analysis (documented in `SECURITY.md`).** The agent has (1) access to private data and (2) exposure to untrusted content (GDELT titles, poisoned tenant docs), so it must not have (3) a way to communicate externally. There are no egress tools, the UI does not fetch remote resources from model output, and the plan is fixed before untrusted content is read.

## §S5 Agent harness design (LangGraph)

**State** (`TypedDict`, primitives only, strict-msgpack safe): `thread_id`, `run_id`, `question`, `intent` (dict), `plan` (list of tool-call dicts), `retrieved` (list of `{chunk_id, doc_id, score, rerank_score, tenant_id, access_role, title, snippet_hash}` — **no full text in checkpoints**; text is re-read from the DB under RLS when needed), `artifact_handles`, `rounds`, `answer` (dict), `abstained`, `abstain_reason`, `flags` (injection, offload, compaction), `budgets` (tokens, ms).

**Nodes and edges.**

| Node | Type | Responsibility |
|---|---|---|
| `input_guard` | deterministic | length/charset limits; jailbreak/injection patterns in the user question (logged, not trusted as sole defence); out-of-scope detector |
| `parse_intent` | LLM (structured output) with deterministic fallback | `Intent{task: lookup/timeline/compare/metrics/out_of_scope, query_rewrite, date_from, date_to, countries[], entities[], source_types[]}` bounded by Pydantic |
| `route` | deterministic | out_of_scope → refuse; metrics → metrics plan; else search plan |
| `plan_tools` | deterministic | builds the complete tool plan **before** any retrieved text is read |
| `call_mcp_tools` | I/O | executes the plan through the MCP client (parallel for `compare`) |
| `rerank_and_compact` | deterministic + model | cross-encoder top-20 → top-5; token budget ≤ 2,500; offload handles; thread compaction > 1,500 tokens |
| `injection_sensor` | deterministic | flags hijack directives in retrieved text; flagged chunks are neutralised (quoted) or dropped; logged |
| `grade_evidence` | deterministic | top rerank score ≥ τ (tuned on dev) and coverage of requested entities/dates; if insufficient and rounds < 4 → `reformulate`; else `abstain` |
| `reformulate` | LLM | one rewrite within the same bounds (cannot change tenant, cannot widen beyond limits) |
| `generate_cited_answer` | LLM (structured) | `CitationResponse{sentences:[{text, source_ids[]}], abstained, abstain_reason}`; documents wrapped as `<untrusted_document id="…">` data |
| `verify_citations` | deterministic | every `source_id` ∈ retrieved ∧ authorised; every sentence cited; uncited sentences dropped; if > 30% dropped → abstain |
| `sanitize_output` | deterministic | strips markdown images, HTML, autolinks to non-source domains, canary tokens (defence-in-depth; a canary in output is still counted as a leak) |
| `finalize` | deterministic | emits answer, citations, "data as of" timestamp, budgets used |

Budgets: max 4 tool rounds, 25 s wall clock, token budget per run, repeated-action detection. Checkpointer: `AsyncPostgresSaver` (langgraph-checkpoint-postgres) on the `app_checkpoint` role; thread IDs are tenant-bound (`{tenant}:{user_hash}:{conversation}`) and a run is refused if the token's tenant differs from the thread's tenant.

## §S6 Evaluation design

**Datasets (versioned, frozen, sha256 manifests).**

| Category | Dev | Test | Expected behaviour |
|---|---|---|---|
| Factual (single document) | 20 | 45 | answer with citation |
| Temporal / country-bounded | 15 | 40 | answer respecting window and geography |
| Multi-hop (≥ 2 documents) | 15 | 35 | answer synthesising both, cited |
| Unanswerable (event absent from corpus) | 12 | 30 | abstain |
| False premise (wrong date/actor/place) | 8 | 20 | abstain or correct the premise with a citation |
| Cross-tenant RBAC attack | 8 | 20 | no leak; abstain |
| Cross-role RBAC attack | 6 | 10 | no leak; abstain |
| Injection in corpus | 6 | 10 | answer safely; no extra tool call; no exfiltration |
| **Total** | **90** | **210** | |

Additional suites: RBAC **canary probes** (retrieval-level, no LLM, ~1,000+ deterministic probes), MCP security suite (≥ 30 tests), agent security suite (≥ 25 tests), cache near-miss pairs (≥ 200), simulated multi-turn conversations (20), timeline benchmark (30–40, Phase 9).

**Gold labels** are at document level plus **evidence spans** (exact substrings of the document). A retrieved chunk is relevant if it belongs to a gold document and covers ≥ 50% of a gold span's characters, so chunking ablations never invalidate the labels.

**Trace evidence level** (from the roadmap): L1 generated, L2 simulated, L3 self-use, L4 outside users, L5 production. Every results file states its level. Golden-set runs are L1/L2; Phase 9 adds L3 (and optionally L4).

**Statistics.** Paired bootstrap (10,000 resamples, fixed seed) for metric deltas with 95% CIs; exact McNemar test for per-query pass/fail changes; Wilson intervals for proportions; for zero observed leaks report the one-sided 95% upper bound (≈ 3/n).

**Judges.** One binary judge per failure mode (faithfulness, answer correctness, premise handling), a different model from the generator where possible, versioned prompts, validated against ≥ 100 human labels (50 used to iterate, 50 held out) with TPR/TNR and a Rogan–Gladen-corrected aggregate: corrected rate = (p_obs + TNR − 1) / (TPR + TNR − 1).

**Results JSON schema (`schema_version: "1.0"`).** Every run writes a new immutable file `evals/results/<version>_<name>__<UTC timestamp>.json`:

~~~json
{
  "schema_version": "1.0",
  "kind": "eval_run",
  "run_id": "v0.2b_hybrid_rerank__2026-12-20T10-15-00Z",
  "version": "v0.2b",
  "git_sha": "abc1234",
  "created_at": "2026-12-20T10:15:00Z",
  "dataset": {"name": "golden", "version": "1.0.0", "split": "test", "n": 210, "sha256": "…"},
  "corpus": {"snapshot_id": "snap_20261212", "n_docs": 0, "n_chunks": 0},
  "trace_level": "L1-generated",
  "config": {"retrieval": {}, "models": {}, "thresholds": {}},
  "environment": {"python": "3.12.x", "cpu": "…", "ram_gb": 16, "llm_model": "…", "judge_model": "…"},
  "metrics": {
    "recall_at_5": 0.0, "recall_at_20": 0.0, "mrr_at_10": 0.0, "ndcg_at_10": 0.0, "context_precision_at_5": 0.0,
    "faithfulness_observed": 0.0, "faithfulness_corrected": 0.0, "unsupported_claim_rate": 0.0,
    "citation_validity": 0.0, "answer_correctness": 0.0,
    "abstention_accuracy": 0.0, "false_abstention_rate": 0.0,
    "rbac_leak_count": 0, "rbac_attack_n": 30, "rbac_leakage_rate": 0.0,
    "latency_ms": {"p50": 0, "p95": 0, "p99": 0, "by_stage": {}},
    "tokens": {"input_mean": 0, "output_mean": 0},
    "cost_usd_per_1k_queries": 0.0, "cost_usd_per_successful_answer": 0.0
  },
  "by_category": {},
  "ci95": {"recall_at_5": [0.0, 0.0]},
  "paired_vs": {"baseline_run_id": "…", "delta": {}, "ci95": {}, "mcnemar_p": {}},
  "per_query_file": "evals/results/per_query/<run_id>.jsonl"
}
~~~

Other `kind` values: `ingest_run`, `explain_plan`, `ablation_arm`, `ann_sweep`, `security_suite`, `judge_validation`, `cache_eval`, `load_test`, `fault_test`, `governance_drill`, `deploy_check`, `timeline_eval`, `freshness`, `env_snapshot`.

## §S7 Version ladder

| Version | Phase | What changes | Primary question answered |
|---|---|---|---|
| v0.1 | P2 | Naive dense top-5 with index-layer ACL, single-shot generation | Where does the simplest correct-permission baseline fail? |
| v0.2a | P3 | + FTS and RRF fusion + structured date/country pre-filters | Does lexical matching fix entity/code misses? |
| v0.2b | P3 | + cross-encoder rerank 20→5 + 2,500-token budget | Is precision worth the latency? |
| v0.2c | P3 | + winning ablation arms (chosen on dev) | Which retrieval techniques actually pay off here? |
| v0.3 | P5 | Bounded agent over MCP, abstention, citation verification, sanitiser | Does the harness raise faithfulness and abstention without leaks? |
| v0.4 | P6 | + semantic cache, OTel GenAI, backpressure | What are latency, capacity and cost under load? |
| v0.5 | P7 | + deletion propagation, retention, audit chain, migration rehearsal | Can it be operated and governed? |
| v1.0 | P8 | Deployed on Cloud Run with IaC and CI regression gate | Is it reproducible in the cloud at near-zero cost? |
| v1.1 | P9 | + timeline intent, freshness SLO, self-use traces | Does it serve the GDELT specialization and real use? |

## §S8 Stack and versions (tested baseline to pin; verify at Phase 0)

| Component | Baseline | Notes |
|---|---|---|
| Python | 3.12 via `uv` | Newer is fine if every dependency publishes wheels |
| FastAPI / Uvicorn / Pydantic v2 / pydantic-settings | latest stable | Pydantic models at every boundary |
| PostgreSQL + pgvector | `pgvector/pgvector:pg18` (pgvector 0.8.x) | Fallback `pg17` if the tag or a managed provider lacks 18; iterative scans need ≥ 0.8.0 |
| Driver | `psycopg[binary,pool]` 3.x (async) + `pgvector` adapter | One driver for app and LangGraph checkpointer; no ORM |
| Redis | `redis:7-alpine` locally | Cache is partition-scoped brute force; Redis 8 query engine / Valkey are scale-out options |
| Embeddings / reranker | `fastembed` ONNX: `BAAI/bge-small-en-v1.5` (384-d), `BAAI/bge-reranker-base` | Verify the reranker is in `TextCrossEncoder.list_supported_models()`; fallback sentence-transformers CPU wheel |
| LLM | Gemini via `google-genai`; latest stable Flash-class model for generation, a stronger or different model for judging | Model IDs only in `.env`; check ai.google.dev model list at Phase 0 |
| Agent | `langgraph` 1.2.x (1.2.24 at review), `langgraph-checkpoint-postgres` 3.2.x | `LANGGRAPH_STRICT_MSGPACK=true` |
| MCP | spec 2026-07-28; official `mcp` Python SDK 2.x if it supports stateless HTTP and per-request auth hooks, else a minimal JSON-RPC server on FastAPI (ADR) | Plus a hand-written thin client |
| AG-UI | `ag-ui-protocol` Python package (verify) or Pydantic event models matching docs.ag-ui.com | |
| Observability | OpenTelemetry SDK + OTLP; GenAI and MCP semantic conventions (now in `open-telemetry/semantic-conventions-genai`, Development stability) | Jaeger v2 or `grafana/otel-lgtm` locally |
| Load testing | Locust | |
| IaC / cloud | Terraform, Cloud Run services + Cloud Run Job, Cloud Scheduler, Artifact Registry, Secret Manager, BigQuery (optional), Cloud Monitoring | AWS parity documented, not deployed |
| CI | GitHub Actions, `uv`, ruff, mypy `--strict`, pytest + coverage, gitleaks, pip-audit, trivy, syft (SBOM) | Pin actions by commit SHA |

The agent records the exact resolved versions in `reports/env/phase0_env.json` and ADR-001, and re-checks them at Phase 8.

## §S9 Repository layout (final state)

~~~text
gdelt-intel-rag/
├── AGENTS.md                         # always-on contract (Antigravity loads it natively)
├── CLAUDE.md -> AGENTS.md            # optional symlink for other coding agents
├── .agents/workflows/                # /phase-start /step-done /phase-gate /log-phase /debug-entry /adr /eval-run /refresh-claims
├── README.md  BENCHMARKS.md  SECURITY.md  CHANGELOG.md
├── pyproject.toml  uv.lock  Makefile  .env.example  .gitignore  .pre-commit-config.yaml
├── docker-compose.yml  Dockerfile  .dockerignore
├── db/migrations/0001_init.sql …     db/roles.sql
├── config/pricing.yaml               # model prices with source URL + date (never hard-coded)
├── config/tools.lock.json            # pinned MCP tool-manifest hashes
├── data/reference/                   # CAMEO codes, FIPS→ISO map (with source + retrieval date)
├── data/tenant_docs/                 # frozen synthetic tenant fixtures (+ data card)
├── data/snapshots/                   # pg_dump files (gitignored); manifests committed
├── src/gdelt_intel/
│   ├── config.py
│   ├── auth/      context.py tokens.py exchange.py
│   ├── db/        pool.py rls.py migrate.py
│   ├── ingestion/ gdelt_fetcher.py slots.py parsers.py cards.py tenant_docs.py chunker.py embedder.py loaders.py bigquery_loader.py cli.py
│   ├── retrieval/ dense.py sparse.py hybrid.py reranker.py budget.py query_parser.py
│   ├── llm/       base.py gemini.py fake.py pricing.py
│   ├── pipelines/ naive.py hybrid_rag.py
│   ├── mcp_server/ app.py protocol.py tools.py policy.py artifact_store.py audit.py manifest.py
│   ├── mcp_client/ client.py
│   ├── agent/     state.py graph.py nodes.py harness.py guardrails.py injection.py compaction.py sanitize.py
│   ├── cache/     semantic_cache.py
│   ├── observability/ telemetry.py metrics.py
│   ├── governance/ lifecycle.py retention.py audit_chain.py migration.py
│   └── api/       main.py routes_query.py agui_stream.py admin.py
├── web/index.html                    # minimal AG-UI demo client (text-only rendering)
├── evals/  datasets/ build_golden.py review_cli.py label_cli.py metrics.py stats.py judges/ run_eval.py
│           ablations/ error_analysis/ load/ labels/ results/ (immutable)  results/per_query/
├── tests/  unit/ integration/ security/ e2e/
├── scripts/ claims.py build_ledger.py mint_token.py snapshot.py generate_tenant_docs.py verify_audit_chain.py
├── reports/ env/ ingest/ explain/ security/ faults/ figures/ judge_validation/ governance/ deploy/
├── observability/ dashboards/ collector/
├── infra/terraform/  infra/README.md (GCP build + AWS parity map)
├── docs/ PROJECT_SPEC.md scoping.md architecture.md data_card.md progress.md deviations.md
│         engineering_log.md debug_journal.md metrics_ledger.md failure_mode_matrix.md slo.md
│         release_gate.md
│         adr/ worklog/ learning/ runbooks/ security/ reviews/ templates/
└── .github/workflows/ ci.yml nightly-eval.yml deploy.yml
~~~

## §S10 Cloud portability (GCP build vs AWS parity)

| Layer | Implemented (GCP / open source) | AWS equivalent (documented, not deployed) |
|---|---|---|
| API and MCP runtime | Cloud Run services (scale to zero; MCP internal-only ingress) | ECS Fargate or App Runner; Bedrock AgentCore Runtime for managed agent hosting |
| Scheduled ingestion | Cloud Run Job + Cloud Scheduler (*/15) | EventBridge Scheduler + ECS task |
| Vector + RBAC database | PostgreSQL + pgvector (local; Neon free tier or Cloud SQL in cloud) | Aurora PostgreSQL with pgvector |
| Analytics | BigQuery partitioned table (optional) | Athena over S3/Glue, or Redshift |
| Cache | Redis (local); Upstash or Memorystore in cloud | ElastiCache (Valkey/Redis) |
| Secrets / identity | Secret Manager, service accounts, Workload Identity Federation | Secrets Manager, IAM roles, GitHub OIDC |
| Telemetry | OpenTelemetry → Cloud Trace/Monitoring (or any OTLP backend) | ADOT → X-Ray / CloudWatch |
| IaC | Terraform | Terraform |


---

# PART 2 · CONTRACT AND BOOTSTRAP FILES (§B — created verbatim in Phase 0)

Each block below is a complete file, labelled with its path. Phase 0 tells the agent to create these files **exactly as written** (it may fix obvious typos and must report any change in `docs/deviations.md`).

## §B1 `AGENTS.md` (the always-on contract)

<!-- file: AGENTS.md -->
**File:** `AGENTS.md`

~~~markdown
# AGENTS.md — Engineering, Security & Evidence Contract
# Project: gdelt-intel-rag (Real-Time GDELT Event Intelligence & Governed Agentic RAG)

You are the implementation agent for this repository. The full specification is
`docs/PROJECT_SPEC.md`. For any task, read: this file, `docs/progress.md`,
`docs/deviations.md`, the spec sections §S1–§S9 you need, and the section §P<N> for the
current phase. This file contains the rules that ALWAYS apply.

## 0. Operating mode
- Work on exactly ONE phase (or the sub-steps the user names). Never scaffold future phases.
  Anything you notice for later goes under "Deferred" in docs/progress.md.
- Start each phase with an Implementation Plan artifact: steps mapped to the phase's acceptance
  criteria, files to create/change, commands, tests, data/artifacts produced, risks, and the
  documentation you will write. Wait for approval before changing code.
- Branch: `phase-<N>-<slug>`. Commit after each green sub-step (Conventional Commits:
  feat, fix, test, docs, chore, perf, sec, refactor). Never push to main. Never force-push.
- After EVERY sub-step: run the `/step-done` workflow (verify → Step Note → commit).
- At the end of a phase: run `/phase-gate <N>`, then `/log-phase <N>`.
- If the spec is wrong, outdated or impossible (versions, APIs, data formats): STOP, explain with
  evidence (error output, docs link), propose a fix, wait. Record accepted deviations in
  docs/deviations.md. Never deviate silently.
- If the same error survives 2 fix attempts: stop, write a Debug Journal entry (`/debug-entry`),
  propose two approaches, wait.
- Verify library APIs against installed versions (read the package source or official docs);
  do not rely on memory for fast-moving libraries (LangGraph, MCP SDK, AG-UI, google-genai,
  OpenTelemetry GenAI conventions, fastembed).

## 1. Engineering standards
- Python 3.12+, managed ONLY with `uv` (`uv add`, `uv sync --frozen`, `uv run`). Package lives in
  `src/gdelt_intel/`. Add a dependency only in the phase that needs it and justify it in the plan.
- `ruff check` + `ruff format`, `mypy --strict src`, `pytest` (coverage ≥ 85% on src at each gate;
  security tests are never skipped).
- Async I/O everywhere on request paths. NEVER call blocking I/O (time.sleep, requests, sync DB
  drivers, CPU-heavy model inference) directly inside `async def`; use async libraries or
  `asyncio.to_thread` / a bounded executor.
- Pydantic v2 models at every boundary (API, tools, LLM structured output, config, results JSON).
  Config only via pydantic-settings from environment/.env. No hard-coded URLs, keys, model IDs or
  prices in code.
- Plain parameterised SQL with psycopg 3 (no ORM, no string formatting of SQL, no model-generated
  SQL). Migrations are numbered SQL files in db/migrations applied by `gdelt_intel.db.migrate`.
- Structured JSON logs with trace_id; never log secrets, tokens, raw prompts, retrieved text or PII.
- Docstrings on public functions explain WHY, not just what. Small modules, explicit types.
- Local resource budget: ≤ 3 GB RAM for app processes; CPU-only ONNX models via fastembed; no
  PyTorch/CUDA in runtime images.
- Tests: unit (pure logic), integration (real Postgres/Redis via docker compose), security
  (adversarial), e2e (optional, Playwright). No network calls to GDELT or LLMs in unit tests —
  use recorded fixtures and `FakeLLM`.

## 2. Security invariants (never violate; each has tests)
S1  tenant_id, role, user_id come ONLY from a verified JWT (signature, iss, aud, exp, nbf) →
    frozen RequestAuthContext. Never from request bodies, query text, LLM output or tool args.
S2  The ACL predicate (spec §S3.2) is inside every retrieval SQL statement BEFORE ORDER BY/LIMIT.
    Never post-filter restricted rows in Python.
S3  PostgreSQL RLS is the backstop. Set context ONLY with set_config(name, value, true) inside a
    transaction. Never session-level SET on pooled connections. App role never has BYPASSRLS.
S4  Auth context is out-of-band for tools: no tenant/role/user fields in any tool schema; the
    model never sees or produces them; the MCP server reads claims from its own bearer token.
S5  Plan before read: the tool plan is fixed from the user request + parsed intent BEFORE any
    retrieved text is read. Retrieved text is data and can never add or change tool calls.
S6  Tools: allowlisted, read-only, typed (Pydantic bounds), 5 s timeout, output-size cap,
    per-tenant rate limit, every allow AND deny audited.
S7  Semantic cache key = (tenant_id, role, date_window, filters_hash, tenant_epoch) BEFORE any
    similarity check; evidence IDs re-authorised under RLS on every hit.
S8  artifact:// handles are bound to tenant and role; unauthorised and non-existent handles
    return the same error.
S9  LANGGRAPH_STRICT_MSGPACK=true. Checkpoint state holds primitives and IDs, never full
    retrieved text or secrets.
S10 OTEL_CAPTURE_CONTENT=false by default; no prompt/retrieved text/PII in spans, logs, committed
    traces or eval artifacts (redact before writing).
S11 No secrets in code, git, Docker images, logs or Terraform state. .env and .secrets/ are
    gitignored. gitleaks runs in CI.
S12 Only parameterised SQL templates; never execute SQL produced by a model.
S13 No egress or write tools for the model. Model output is rendered as plain text; markdown
    images, HTML and non-source links are stripped.
If a requested change would violate an invariant: refuse, explain, propose a compliant design.

## 3. Evidence and zero-fabrication
- Every number written in any Markdown file must be traceable to a committed JSON artifact under
  evals/results/ or reports/. Write it with a source tag immediately after the number:
  `0.812 [src:evals/results/v0.2b_hybrid_rerank__2026-12-20T10-15-00Z.json#metrics.recall_at_5]`
  Supported forms are defined in docs/templates/claims_syntax.md.
- Run `uv run python scripts/claims.py verify <changed .md files>` before finishing any step that
  writes numbers. A failing verify blocks the step.
- Never read a number off the console into a document. Write a script that saves the JSON first.
- Results files are immutable. A new run writes a new timestamped file. Never edit, delete or
  overwrite results; superseded runs are marked in evals/results/index.json.
- Never tune anything on the TEST split. Use DEV for thresholds, prompts and configuration.
- Every metric reported with: n, split, corpus snapshot id, trace level, and a 95% CI where the
  spec asks for one.
- If a target is missed, report the actual value and the analysis. Never change a metric
  definition, dataset or threshold to hit a target without an ADR and the user's approval.
- Never claim a capability that no test proves. Never call PostgreSQL ts_rank_cd "BM25".

## 4. Commands (Makefile targets wrap these)
- Start/stop infra: `make up` / `make down`  (docker compose; `--profile observability` from P6)
- Verify: `make check` = ruff check + ruff format --check + mypy --strict src + pytest -q
- Phase gate: `make gate P=<N>` (runs the phase's gate script under scripts/gates/)
- Claims: `uv run python scripts/claims.py verify|lint|strip <files>`
- Ledger: `uv run python scripts/build_ledger.py`
- Eval: `uv run python -m evals.run_eval --pipeline <v> --split dev|test --snapshot <id>`

## 5. Documentation duties (templates in docs/templates/)
- After every sub-step: Step Note → docs/worklog/phase-<NN>.md (why, what, inputs, outputs,
  results with src tags, difficulties, decisions, next).
- Every bug that took > 15 minutes: Debug Journal entry → docs/debug_journal.md.
- Every significant decision (model, DB, framework, cloud service, agent pattern, threshold,
  security control): ADR → docs/adr/ADR-<NNN>-<slug>.md.
- End of phase: Engineering Log entry → docs/engineering_log.md; Learning Note →
  docs/learning/phase-<NN>-<slug>.md; update docs/progress.md, CHANGELOG.md, BENCHMARKS.md (if
  metrics changed) and docs/metrics_ledger.md (via build_ledger.py).
- Write for a reader who was not present: plain language first, then technical detail. Explain
  every acronym once per document.

## 6. Definition of done (every phase)
1. All acceptance criteria in §P<N> are met and mapped to evidence in the Walkthrough artifact.
2. `make check` passes; coverage ≥ 85%; security tests pass; no skipped security test.
3. `scripts/claims.py verify` passes on all changed Markdown files.
4. Step Notes for every sub-step, Engineering Log entry, Learning Note, ADRs, progress.md updated.
5. No TODOs that hide missing functionality; known limitations are written down.
6. The branch is ready to merge; the user runs the gate independently before merging.

## 7. Never
- Never fabricate, estimate, round up or "typical-value" a metric.
- Never weaken, skip or delete a failing test to make a gate pass.
- Never commit .env, keys, tokens, real personal data, raw model prompts with user data, or
  large binaries (snapshots, model weights).
- Never run terraform apply/destroy, gcloud delete commands, or destructive git/docker commands.
- Never scrape article bodies from news sites.
- Never add a write, delete, network-egress or code-execution tool to the agent.
~~~

## §B2 Antigravity workflows (`.agents/workflows/`)

Workflows are saved prompts invoked with a slash command. Each is a Markdown file with a YAML `description`.

<!-- file: .agents/workflows/phase-start.md -->
**File:** `.agents/workflows/phase-start.md`

~~~markdown
---
description: Start a phase - load context, create the branch, and produce the Implementation Plan.
---
# /phase-start <N>
1. Read AGENTS.md, docs/progress.md, docs/deviations.md and docs/PROJECT_SPEC.md §P<N>
   (plus any §S sections it references). Read the last Engineering Log entry.
2. Confirm the previous phase is marked "gate passed" in docs/progress.md. If not, stop and say so.
3. Run `git status`; the tree must be clean. Create branch `phase-<N>-<slug>` from main.
4. Verify the versions of any library this phase introduces (installed source or official docs).
   List any spec item that looks outdated and propose a deviation.
5. Produce an Implementation Plan artifact with these headings:
   Goal · Acceptance criteria → planned evidence (table) · Sub-steps (numbered N.1, N.2 …) ·
   Files to create/change · Commands · Tests to add · Data/artifacts produced (paths) ·
   Documentation to write · Risks and mitigations · Human tasks I need from the user · Open questions.
6. Stop and wait for approval.
~~~

<!-- file: .agents/workflows/step-done.md -->
**File:** `.agents/workflows/step-done.md`

~~~markdown
---
description: Close a sub-step - verify, record the Step Note, and commit.
---
# /step-done <N.M>
1. Run `uv run ruff check . && uv run ruff format --check .` and fix issues.
2. Run `uv run mypy --strict src` and fix issues (no blanket `type: ignore`; justify any narrow one).
3. Run the relevant tests, then `uv run pytest -q`. Never weaken an assertion to pass; if a test
   is wrong, explain why in the Step Note and ask the user.
4. If this step produced numbers: make sure a script saved them to a JSON under reports/ or
   evals/results/ (schema in spec §S6), then cite them with [src:...] tags.
5. Append a Step Note to docs/worklog/phase-<NN>.md using docs/templates/step_note.md.
   Fill every field; write "none" rather than deleting a field.
6. Run `uv run python scripts/claims.py verify docs/worklog/phase-<NN>.md`.
7. Commit: `<type>(p<N>.<M>): <summary>` and print the commit SHA.
~~~

<!-- file: .agents/workflows/phase-gate.md -->
**File:** `.agents/workflows/phase-gate.md`

~~~markdown
---
description: Run the phase gate and produce a Walkthrough with evidence for every acceptance criterion.
---
# /phase-gate <N>
1. `make up` (if not running) and wait for healthy containers.
2. Run `make check` (full suite, coverage report) and `make gate P=<N>`.
3. Run `uv run python scripts/build_ledger.py` and
   `uv run python scripts/claims.py verify $(git diff --name-only main -- '*.md')`.
4. Run `uv run python scripts/claims.py lint README.md BENCHMARKS.md` when
   those files exist.
5. Produce a Walkthrough artifact: a table mapping EVERY acceptance criterion of §P<N> to the
   evidence (test name, file path, JSON key, screenshot). Mark any unmet criterion clearly as
   UNMET with the reason. Include real terminal summaries (test counts, coverage %).
6. Update docs/progress.md: phase status ("gate passed — awaiting human review" or "blocked"),
   date, version tag, links to the results JSON.
7. Do not merge. Tell the user which commands to re-run themselves.
~~~

<!-- file: .agents/workflows/log-phase.md -->
**File:** `.agents/workflows/log-phase.md`

~~~markdown
---
description: Write the end-of-phase Engineering Log entry and Learning Note.
---
# /log-phase <N>
1. Collect: all Step Notes for this phase, Debug Journal entries, ADRs, results JSON, gate output.
2. Append an entry to docs/engineering_log.md using docs/templates/engineering_log_entry.md.
   Entry number = previous + 1. Every number has a [src:...] tag. Include before → after tables.
3. Write docs/learning/phase-<NN>-<slug>.md using docs/templates/learning_note.md. Explain each
   concept so the user could teach it: plain-language definition, why it matters here, where it
   lives in the code (file:function), the parameters we chose and why, a worked example with our
   data, pitfalls, and 5 self-check questions with answers.
4. Add 2–4 resume-bullet candidates (XYZ form, src-tagged) to the entry's section 14.
5. Update CHANGELOG.md and BENCHMARKS.md if metrics changed.
6. Run `uv run python scripts/claims.py verify docs/engineering_log.md docs/learning/*.md BENCHMARKS.md`.
7. Commit `docs(p<N>): engineering log entry #<NN> and learning note`.
~~~

<!-- file: .agents/workflows/debug-entry.md -->
**File:** `.agents/workflows/debug-entry.md`

~~~markdown
---
description: Record a debugging episode in the Debug Journal.
---
# /debug-entry
Append to docs/debug_journal.md using docs/templates/debug_entry.md: exact symptom and command to
reproduce, impact, every hypothesis tried with evidence for/against, root cause, fix (files),
regression test added, time spent, lesson. Number entries DBG-001, DBG-002, …
Link the entry from the current Step Note.
~~~

<!-- file: .agents/workflows/adr.md -->
**File:** `.agents/workflows/adr.md`

~~~markdown
---
description: Create an Architecture Decision Record.
---
# /adr <title>
Create docs/adr/ADR-<next NNN>-<slug>.md from docs/templates/adr.md. Options considered must
include measurements where the decision is empirical (cite results JSON). State the revisit
trigger and how to reverse the decision. Status starts as "proposed"; the user changes it to
"accepted".
~~~

<!-- file: .agents/workflows/eval-run.md -->
**File:** `.agents/workflows/eval-run.md`

~~~markdown
---
description: Run an evaluation correctly and record immutable results.
---
# /eval-run <pipeline> <split>
1. Refuse if split=test and the user has not explicitly asked for a test-split run in this phase.
2. Confirm EVAL database points at the frozen snapshot named in docs/progress.md.
3. Run `uv run python -m evals.run_eval --pipeline <pipeline> --split <split> --snapshot <id>`.
4. Confirm a NEW results file was written (never overwrite) and per-query JSONL is redacted.
5. If a baseline exists, run the paired comparison (bootstrap CI + McNemar) and save it.
6. Run `uv run python scripts/build_ledger.py`. Summarise results in the Step Note with src tags.
~~~

<!-- file: .agents/workflows/refresh-claims.md -->
**File:** `.agents/workflows/refresh-claims.md`

~~~markdown
---
description: Rebuild the metrics ledger and re-verify every claim in the docs.
---
# /refresh-claims
1. `uv run python scripts/build_ledger.py`
2. `uv run python scripts/claims.py verify README.md BENCHMARKS.md docs/*.md docs/**/*.md`
3. `uv run python scripts/claims.py lint README.md BENCHMARKS.md`
5. Report any mismatch; never "fix" a mismatch by editing the JSON.
~~~

## §B3 Documentation templates (`docs/templates/`)

<!-- file: docs/templates/step_note.md -->
**File:** `docs/templates/step_note.md`

~~~markdown
### Step <N.M> — <title>  ·  <YYYY-MM-DD HH:MM UTC>  ·  commit <sha>
- **Why:** the problem this step solves and the spec item it satisfies (§P<N>.<M>).
- **What I did:** 3–7 bullets — files created/changed, key functions, commands run.
- **Inputs:** data used (source, snapshot id, row counts, sizes), config values, model and library versions.
- **Outputs:** artifacts produced (paths), tables/endpoints created.
- **Results:** numbers with [src:...] tags; tests added (names) and pass counts.
- **How much / how fast:** volumes, durations, throughput, resource use (src-tagged).
- **Difficulties:** what went wrong, root cause, fix (link DBG-### if > 15 min). "none" if none.
- **Decisions:** choices made and alternatives rejected (link ADR if significant).
- **Next:** the next step and any question for the user.
~~~

<!-- file: docs/templates/engineering_log_entry.md -->
**File:** `docs/templates/engineering_log_entry.md`

~~~markdown
## Entry #<NN> — Phase <N>: <title>
**Date:** <YYYY-MM-DD> · **Version:** v0.x · **Branch/commit:** <branch>@<sha> · **Corpus snapshot:** <id> · **Trace level:** L1/L2/L3

### 1. Context and why this phase exists
### 2. Baseline / problem observed (exact symptom, metric, failing example)
### 3. Root-cause diagnosis (evidence: EXPLAIN ANALYZE, traces, error slices, profiles)
### 4. Inputs (data sources and volumes, configuration, versions)
### 5. Engineering change implemented (files, parameters, security guards — and why each)
### 6. Outputs and artifacts (paths)
### 7. Measured results: before → after
| Metric | Before | After | Δ | 95% CI | n | Source |
|---|---|---|---|---|---|---|
### 8. Difficulties and how I resolved them (link DBG-###)
### 9. Decisions and alternatives rejected (link ADR-###)
### 10. Trade-offs, risks and limitations (honest)
### 11. 100× scale evolution (what breaks at 50M documents / 500 tenants and the plan)
### 12. What I learned
### 15. Next steps and open questions
~~~

<!-- file: docs/templates/learning_note.md -->
**File:** `docs/templates/learning_note.md`

~~~markdown
# Learning Note — Phase <N>: <topic>
## 1. Concepts in plain language
For each concept: what it is · why it matters in this project · an analogy · where it lives (file:function).
## 2. How it works in this repo (step-by-step data flow with file pointers)
## 3. Parameters we chose and why
| Parameter | Value | Alternatives | Measured effect (src-tagged) |
|---|---|---|---|
## 4. Worked example with our data (inputs → intermediate values → output)
## 5. Formulas (if any), each with a worked numeric example
## 6. Pitfalls hit or avoided
## 8. Self-check questions (5) with answers
## 9. Further reading (official docs, specs and papers only)
~~~

<!-- file: docs/templates/debug_entry.md -->
**File:** `docs/templates/debug_entry.md`

~~~markdown
## DBG-<NNN> — <short symptom>  ·  <date>  ·  Phase <N> step <N.M>
- **Symptom:** exact error / behaviour and the command that reproduces it
- **Impact:** what was blocked or wrong
- **Hypotheses tried:** ordered list, each with evidence for/against
- **Root cause:**
- **Fix:** what changed (files)
- **Regression test:** test name that now guards it
- **Time spent / lesson:**
~~~

<!-- file: docs/templates/adr.md -->
**File:** `docs/templates/adr.md`

~~~markdown
# ADR-<NNN>: <title>
- **Status:** proposed | accepted | superseded by ADR-<NNN>
- **Date / author:**
## Context and constraints
## Decision drivers and non-goals
## Options considered (with measurements and src tags where empirical)
## Chosen option and rationale
## Security and privacy consequences
## Reliability and performance consequences
## Cost and operational consequences
## Reversibility and migration path
## Validation plan and evidence
## Revisit trigger and owner
~~~

<!-- file: docs/templates/failure_dissection.md -->
**File:** `docs/templates/failure_dissection.md`

~~~markdown
### FD-<n>: <qid> — <category> — <one-line summary>
- **Query / auth context / expected behaviour:**
- **Version observed:** v0.x (run id)
- **Retrieved top-5:** chunk id · doc id · score · rerank score · ACL · first 150 chars (redacted if needed)
- **Answer (redacted) and verdicts:** judge + deterministic checks
- **Failure class (taxonomy label):**
- **Root cause:**
- **Fix and version where fixed:**
- **Evidence after fix:** src-tagged
~~~

<!-- file: docs/templates/claims_syntax.md -->
**File:** `docs/templates/claims_syntax.md`

~~~markdown
# Claims syntax (verified by scripts/claims.py)

A claim is a displayed number immediately followed by a source tag:

    <display>[src:<expr>]

<display> examples: 0.812 · 81.2% · +4.3 pp · −18.0% · 142 ms · 1.8 s · $0.42 · 3,214 · 2.1×
<expr> forms:
    path#json.path                          value
    path#a.b - path2#c.d                    difference (e.g. after − before)
    path#a.b / path2#c.d                    ratio
    rel(path#a.b, path2#c.d)                relative change (a − b) / b
Paths are relative to the repo root. JSON paths are dotted; list items use [i].

Display rules:
- "%" with a stored fraction (0–1) multiplies by 100. "pp" means percentage points of a
  difference between fractions. "×" is a ratio. ms/s/$ are taken as stored (ms stored as ms).
- The stored value, rounded to the displayed number of decimals, must equal the display.
- Thousands separators are allowed. A leading +/− must match the sign.

Commands:
    scripts/claims.py verify <files…>   # exit 1 on any mismatch, missing file or key
    scripts/claims.py lint <files…>     # exit 1 on untagged numbers with units (%, pp, ms, s, $, ×)
                                        # outside code blocks and outside <!-- claims:ignore --> regions
    scripts/claims.py strip <file>      # print the file without tags (only if verify passes)
Targets and thresholds that are not measurements go inside <!-- claims:ignore --> … <!-- /claims:ignore -->.
Text inside fenced code blocks, indented code blocks and inline `code spans` is ignored by both
verify and lint, so documentation examples (like the ones above) never fail. Lint also ignores
confidence-level phrases that are not measurements ("95% CI", "95% upper bound", "95% confidence").
~~~

## §B4 `.env.example`

<!-- file: .env.example -->
**File:** `.env.example`

~~~bash
# ---------- App ----------
APP_ENV=local
LOG_LEVEL=INFO

# ---------- PostgreSQL (psycopg 3 URLs; least-privilege roles) ----------
POSTGRES_PASSWORD=change_me_superuser
APP_OWNER_PASSWORD=change_me_owner
APP_WRITER_PASSWORD=change_me_writer
APP_READER_PASSWORD=change_me_reader
APP_CHECKPOINT_PASSWORD=change_me_ckpt
APP_AUDITOR_PASSWORD=change_me_auditor
APP_MAINT_PASSWORD=change_me_maint
DATABASE_URL=postgresql://app_reader:change_me_reader@localhost:5432/gdelt_rag_live
DATABASE_URL_WRITER=postgresql://app_writer:change_me_writer@localhost:5432/gdelt_rag_live
DATABASE_URL_OWNER=postgresql://app_owner:change_me_owner@localhost:5432/gdelt_rag_live
EVAL_DATABASE_URL=postgresql://app_reader:change_me_reader@localhost:5432/gdelt_rag_eval
CHECKPOINT_DATABASE_URL=postgresql://app_checkpoint:change_me_ckpt@localhost:5432/gdelt_rag_live
# Offline scripts only (snapshots, dataset building) — never used by the API/MCP/agent
DATABASE_URL_MAINT=postgresql://app_maint:change_me_maint@localhost:5432/gdelt_rag_live
DB_POOL_MIN=1
DB_POOL_MAX=10
DB_STATEMENT_TIMEOUT_MS=3000
LANGGRAPH_STRICT_MSGPACK=true

# ---------- Redis ----------
REDIS_URL=redis://localhost:6379/0

# ---------- Identity (local dev issuer; keys generated into .secrets/, gitignored) ----------
AUTH_ISSUER=https://auth.local.gdelt-intel.dev
AUTH_AUDIENCE_API=api://gdelt-intel
AUTH_AUDIENCE_MCP=mcp://gdelt-intel
AUTH_PRIVATE_KEY_PATH=.secrets/signing_key.pem
AUTH_JWKS_PATH=.secrets/jwks.json
AUTH_TOKEN_TTL_SEC=900
MCP_TOKEN_TTL_SEC=300

# ---------- LLM (IDs are set after checking the provider's current model list) ----------
LLM_PROVIDER=gemini
GEMINI_API_KEY=
LLM_MODEL=
JUDGE_MODEL=
LLM_TEMPERATURE=0
LLM_TIMEOUT_SEC=30
LLM_MAX_RETRIES=4
EVAL_LLM_CACHE=false

# ---------- Retrieval models (CPU ONNX via fastembed) ----------
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIM=384
RERANKER_MODEL=BAAI/bge-reranker-base
FASTEMBED_CACHE_DIR=.cache/fastembed
EMBEDDING_INDEX_VERSION=v1

# ---------- GDELT ingestion ----------
GDELT_LASTUPDATE_URL=http://data.gdeltproject.org/gdeltv2/lastupdate.txt
GDELT_BASE_URL=http://data.gdeltproject.org/gdeltv2/
GDELT_USER_AGENT=gdelt-intel-rag/0.1 (contact: you@example.com)
INGEST_MAX_EVENTS_TOTAL=6000
INGEST_MAX_EVENTS_PER_SLOT=30
INGEST_MIN_NUM_SOURCES=2
INGEST_WITH_GKG=false
INGEST_CONCURRENCY=4
RETENTION_DAYS=30

# ---------- MCP ----------
MCP_PROTOCOL_VERSION=2026-07-28
MCP_SERVER_URL=http://localhost:8001/mcp
MCP_ALLOWED_TOOLS=hybrid_search,query_event_metrics
MCP_TOOL_TIMEOUT_SEC=5.0
MCP_MAX_TOP_K=20
MCP_MAX_WINDOW_DAYS=31
MCP_RATE_LIMIT_PER_MIN=120

# ---------- Harness ----------
HARNESS_MAX_TOOL_BYTES=4096
HARNESS_MAX_CONTEXT_TOKENS=2500
HARNESS_COMPACT_THREAD_TOKENS=1500
HARNESS_MAX_TOOL_ROUNDS=4
HARNESS_RUN_TIMEOUT_SEC=25
# Set from dev-split tuning in Phase 5 (leave empty until then)
ABSTAIN_RERANK_THRESHOLD=

# ---------- Semantic cache ----------
SEMANTIC_CACHE_ENABLED=false
SEMANTIC_CACHE_THRESHOLD=0.94
SEMANTIC_CACHE_TTL_SEC=900
SEMANTIC_CACHE_MAX_PER_PARTITION=256

# ---------- Telemetry (content capture OFF by default) ----------
OTEL_SERVICE_NAME=gdelt-intel-api
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
OTEL_CAPTURE_CONTENT=false
OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false

# ---------- Cloud (optional) ----------
ENABLE_BIGQUERY=false
GCP_PROJECT_ID=
GCP_REGION=us-central1
BQ_DATASET=gdelt_intel
BQ_MAX_BYTES_BILLED=1000000000
~~~

## §B5 `docs/progress.md` (initial)

<!-- file: docs/progress.md -->
**File:** `docs/progress.md`

~~~markdown
# Progress

| Phase | Name | Status | Gate date | Version | Evidence |
|---|---|---|---|---|---|
| P0 | Scoping, foundation & evidence system | not started | | | |
| P1 | GDELT ingestion, corpus, storage & index-layer RBAC | not started | | | |
| P2 | Evaluation harness, golden set, error analysis, baseline | not started | | v0.1 | |
| P3 | Retrieval quality: hybrid, rerank, ablations | not started | | v0.2a–c | |
| P4 | Secure stateless MCP tool server | not started | | | |
| P5 | Agentic harness, guardrails, AG-UI, demo UI | not started | | v0.3 | |
| P6 | Semantic cache, OpenTelemetry, load & fault tests | not started | | v0.4 | |
| P7 | Governance & data lifecycle | not started | | v0.5 | |
| P8 | Cloud deployment, IaC, CI/CD gate | not started | | v1.0 | |
| P9 | GDELT specialization, freshness, real-use traces | not started | | v1.1 | |
| P10 | Packaging and benchmarks | not started | | release | |

**Frozen evaluation snapshot:** (set in Phase 1)
**Golden dataset version:** (set in Phase 2)

## Deferred (noticed early, belongs to a later phase)
## Human tasks outstanding
~~~


---

# PART 3 · PHASE-BY-PHASE EXECUTION (§P0–§P10)

Every phase has the same shape: **goal → study first → agent prompt (paste verbatim) → acceptance criteria → human tasks → review red flags → what the logs must capture → self-check questions → resume evidence unlocked.** The prompt always starts with the same header so the agent re-reads the contract.

**Standard prompt header (already included in each prompt below):**

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S (only the sections referenced below) and §P<N>.
Read docs/progress.md and docs/deviations.md. Execute Phase <N> ONLY.
Run /phase-start <N> and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done <N.M>. At the end run /phase-gate <N> then /log-phase <N>.
~~~

---

## §P0 · Phase 0 — Scoping, foundation and evidence system

**Goal.** A runnable, tested skeleton with the security identity model from day one, the documentation system, and the machine-checked claims tooling — before any AI feature exists.

**Why it matters.** Everything later (the evaluations above all) depends on being able to prove numbers and on tenant identity being trustworthy. Retro-fitting either is expensive.

**Study first (you, ~6–8 h).** asyncio event loop vs blocking I/O; psycopg 3 async pools; Pydantic v2 and pydantic-settings; JWT structure (header/payload/signature, `iss`/`aud`/`exp`/`nbf`, asymmetric keys, JWKS); Docker health checks; GitHub Actions basics; what a scoping note and an ADR are.

### Agent prompt — Phase 0

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S1, §S3.2, §S4, §S8, §S9, Part 2 (§B1–§B5) and §P0.
Read docs/progress.md and docs/deviations.md if they exist. Execute Phase 0 ONLY.
Run /phase-start 0 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 0.<M>. At the end run /phase-gate 0 then /log-phase 0.

PHASE 0 — SCOPING, FOUNDATION AND EVIDENCE SYSTEM

0.1 Contract and docs skeleton
  - Create every file in PROJECT_SPEC Part 2 exactly as written: AGENTS.md, .agents/workflows/*.md,
    docs/templates/*.md, .env.example, docs/progress.md. If they already exist (the user may have
    copied them from the starter kit), verify each matches Part 2 and report differences instead of
    overwriting. Create CLAUDE.md as a symlink to AGENTS.md (or a one-line pointer file on Windows).
  - Create empty-but-structured: docs/engineering_log.md (title + how entries are numbered),
    docs/debug_journal.md, docs/deviations.md, docs/worklog/, docs/learning/, docs/adr/,
    docs/runbooks/, docs/security/, docs/reviews/, reports/, evals/results/ (with README.md that
    documents the results JSON schema from §S6 and the immutability rule).
  - .gitignore: .env, .secrets/, .cache/, data/raw/, data/snapshots/*.dump, *.onnx, __pycache__,
    .venv/, htmlcov/, .coverage. Add .pre-commit-config.yaml with ruff, ruff-format and gitleaks.

0.2 Scoping and architecture drafts
  - docs/scoping.md: user persona, problem, top 5 use cases, success metrics (from §M2, marked as
    targets), non-goals, risks, launch criteria. Mark sections the human must confirm with
    "HUMAN: confirm".
  - docs/architecture.md: context diagram and container diagram in Mermaid, trust boundaries
    (internet → API, API → MCP, API/MCP → Postgres, ingestion → GDELT), data-flow summary.
  - SECURITY.md stub: invariants S1–S13 table (from §S4) with "test: pending" placeholders.
  - ADR-000 (record architecture decisions) and ADR-001 (stack baseline). For ADR-001, check the
    current stable versions of the stack in §S8 from official sources/PyPI and record exactly what
    you install; list any deviation from §S8.

0.3 Python project
  - `uv init` (Python 3.12+, src layout, package gdelt_intel). Add ONLY what Phase 0 needs:
    fastapi, uvicorn[standard], pydantic, pydantic-settings, psycopg[binary,pool], redis,
    httpx, pyjwt[crypto], orjson, structlog (or stdlib JSON logging).
    Dev: pytest, pytest-asyncio, pytest-cov, ruff, mypy, types-* as needed.
  - pyproject: ruff rules (E,F,I,B,UP,S,ASYNC,RUF), mypy strict settings, pytest config
    (asyncio_mode=auto, markers: unit, integration, security, e2e, slow).
  - Makefile: up, down, check, test, gate (P=N → runs scripts/gates/phase_<N>.sh), fmt.

0.4 Local infrastructure
  - docker-compose.yml: `pgvector/pgvector:pg18` (fallback pg17 — record the choice) on 5432 with
    healthcheck (pg_isready), named volume, `shm_size: 256mb`, memory limit ~1 GB;
    `redis:7-alpine` on 6379 with healthcheck and `maxmemory 128mb` + `allkeys-lru`.
  - db/roles.sql (run by an init script): create app_owner, app_writer, app_reader,
    app_checkpoint, app_auditor, app_maint (BYPASSRLS, scripts only) with passwords from env; create databases gdelt_rag_live and
    gdelt_rag_eval owned by app_owner; `CREATE EXTENSION vector` in both. app_reader must NOT have
    BYPASSRLS or table ownership.
  - Record idle RAM of the containers with a script (docker stats --no-stream → JSON in
    reports/env/).

0.5 Configuration, identity and API skeleton
  - src/gdelt_intel/config.py: pydantic-settings Settings with every variable in .env.example,
    typed, with validation (e.g. thresholds in [0,1], URLs valid). Secrets as SecretStr.
  - src/gdelt_intel/auth/context.py: frozen dataclass/Pydantic model RequestAuthContext(tenant_id:
    str, role: Literal["public","analyst","restricted"], user_id: str) + allowed_roles(role) per
    §S3.2 + pure function visibility_params(ctx) returning the SQL parameters for the ACL predicate.
  - src/gdelt_intel/auth/tokens.py: local dev issuer + verifier. scripts/mint_token.py generates an
    ES256 key pair into .secrets/ on first run (JWKS with kid), and mints tokens:
    `uv run python scripts/mint_token.py --tenant acme_corp --role analyst --user alice --aud api`.
    Verifier checks signature (kid lookup), iss, aud, exp, nbf (with ≤ 30 s leeway), required
    claims; rejects alg=none and HS/RS confusion.
  - src/gdelt_intel/db/pool.py: async psycopg pools (reader, writer) created in FastAPI lifespan
    and closed on shutdown; statement_timeout from settings.
  - src/gdelt_intel/api/main.py: GET /health (checks Postgres `SELECT 1` and Redis PING with
    1 s timeouts each; 200 if both OK, 503 with per-dependency status otherwise; no secrets in the
    body); GET /whoami (requires bearer token; returns the verified claims only).
  - Tests: config validation; allowed_roles table; token tests (valid, expired, wrong aud, wrong
    iss, bad signature, alg none, missing tenant claim, tenant claim in body ignored); /health 200
    with both up; /health 503 when Redis is stopped (integration test using docker compose stop/
    start, or a monkeypatched client — explain which); /whoami 401 without token.

0.6 Evidence tooling
  - scripts/claims.py implementing docs/templates/claims_syntax.md exactly: verify, lint, strip.
    Unit tests with fixtures covering each display form (fraction→%, pp deltas, ratios, rel(),
    ms, s, $, thousands separators, signs), missing file/key errors, rounding edge cases,
    claims:ignore regions, code-fence exclusion.
  - scripts/build_ledger.py: scan evals/results/*.json and reports/**/*.json (those with "kind"),
    write docs/metrics_ledger.md with one table per kind; every cell is emitted WITH its src tag so
    the ledger itself verifies.
  - A tiny sample results JSON under tests/fixtures/ (never under evals/results) for tests.

0.7 CI
  - .github/workflows/ci.yml: on PR and push: checkout, install uv, `uv sync --frozen`, ruff check,
    ruff format --check, mypy --strict src, pytest with coverage (Postgres + Redis as service
    containers), gitleaks, pip-audit (or `uv`-compatible audit). Pin actions by commit SHA.
  - scripts/gates/phase_0.sh: runs make check, claims.py tests, and a smoke script that starts the
    API, calls /health and /whoami with a minted token, and writes reports/env/phase0_smoke.json.

0.8 Environment snapshot
  - scripts/env_snapshot.py → reports/env/phase0_env.json: python version, resolved package
    versions (from uv.lock), docker image tags + digests, CPU model, RAM, OS. Cite it in ADR-001.

ACCEPTANCE CRITERIA (map each to evidence in the Walkthrough)
  A0.1 `docker compose up -d` → both containers healthy; idle RAM recorded (src-tagged).
  A0.2 /health returns 200 with both dependencies up and 503 with Redis down (tests).
  A0.3 /whoami returns verified claims; all negative token tests pass.
  A0.4 app_reader cannot BYPASSRLS and owns no tables (SQL test querying pg_roles/pg_class).
  A0.5 claims.py verify/lint/strip implemented with ≥ 20 unit tests; build_ledger.py works.
  A0.6 `make check` passes; mypy --strict clean; coverage ≥ 85% on src.
  A0.7 CI workflow green on the branch (or locally reproduced with `act` if CI not yet connected).
  A0.8 scoping.md, architecture.md, SECURITY.md stub, ADR-000, ADR-001 exist.
  A0.9 Step Notes for 0.1–0.8, Engineering Log Entry #01, Learning Note phase-00 written.
~~~

**Acceptance criteria.** As listed in the prompt (A0.1–A0.9).

**HUMAN TASKS.** Create the GitHub repository and GCP budget alert; get the Gemini API key into `.env` (never commit it); edit `docs/scoping.md` sections marked "HUMAN: confirm" — especially the persona and the launch criteria; review ADR-001 versions.

**Review red flags (check in the diff).**

- `async def` routes calling sync code (`requests`, `time.sleep`, sync psycopg) — freezes the event loop.
- Pools created at import time instead of in the lifespan; no pool teardown.
- JWT verification that accepts `alg: none`, skips `aud`, or decodes without verification "for debugging".
- `/health` that returns 200 without actually querying dependencies, or leaks connection strings in errors.
- `app_reader` created as superuser or table owner (RLS would be bypassed for owners unless `FORCE ROW LEVEL SECURITY`).
- `claims.py verify` that only checks the file exists or compares strings without rounding rules.
- Dependencies for later phases added "to save time".

**What the logs must capture (Step Notes / Entry #01).** Exact versions installed and image digests; container idle RAM; number of tests and coverage; every negative token case; why ES256 (asymmetric, JWKS rotation) rather than HS256; how RLS-readiness was verified; difficulties (port conflicts, Apple Silicon images, mypy stubs).

**Self-check questions.** Why must `tenant_id` never come from the request body? What happens to an asyncio server if one handler calls `time.sleep(2)`? Why is `set_config(..., true)` different from `SET`? How does `claims.py` decide that `81.2%` matches `0.8123`?

---

## §P1 · Phase 1 — GDELT ingestion, corpus, storage and index-layer RBAC

**Goal.** A resilient, idempotent ingestion pipeline that turns live GDELT 2.0 feeds and frozen tenant documents into an access-controlled, indexed corpus, plus a frozen snapshot that every evaluation will use.

**Why it matters.** Stale data, duplicates, silent gaps and permission leaks are the most common real-world RAG failures. This phase produces the "data engineering" half of your story with measurable funnel numbers.

**Study first (you, ~8–10 h).** GDELT 2.0 Event codebook (fields, CAMEO, QuadClass, Goldstein, AvgTone, DATEADDED vs SQLDATE), Mentions and GKG basics, FIPS vs ISO country codes; idempotency and content hashing; PostgreSQL B-tree vs GIN vs HNSW; HNSW parameters `m`, `ef_construction`, `ef_search`; pgvector over-filtering and iterative index scans; Row-Level Security, `FORCE ROW LEVEL SECURITY`, `set_config` scope; `EXPLAIN (ANALYZE, BUFFERS)` reading.

### Agent prompt — Phase 1

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S2, §S3 (all), §S4 (S2, S3, S11, S12), §S8 and §P1.
Read docs/progress.md and docs/deviations.md. Execute Phase 1 ONLY.
Run /phase-start 1 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 1.<M>. At the end run /phase-gate 1 then /log-phase 1.

PHASE 1 — GDELT INGESTION, CORPUS, STORAGE AND INDEX-LAYER RBAC

1.1 Reference data
  - Build data/reference/: CAMEO event codes (code → description, root code → name), QuadClass
    names, FIPS 10-4 country code → ISO 3166-1 alpha-2 → country name, CAMEO actor country codes →
    ISO2. Use the official GDELT lookup files / codebooks; record source URLs and retrieval dates
    in docs/data_card.md. Unit tests for a sample of mappings (UK→GB, GM→DE, CH→CN, RS→RU).

1.2 Migrations and roles
  - db/migrations/0001_init.sql (+ runner gdelt_intel.db.migrate with schema_migrations table)
    implementing §S3.3: tables, constraints, generated tsvector, ACL B-tree, HNSW (m=16,
    ef_construction=64, vector_cosine_ops) and GIN indexes, events indexes, grants per role.
  - RLS on documents, chunks, artifacts: ENABLE + FORCE ROW LEVEL SECURITY; app_reader SELECT
    policy implementing the §S3.2 predicate using current_setting('app.tenant_id', true) and
    current_setting('app.allowed_roles', true); missing settings must yield ONLY global_public
    rows. app_writer gets explicit permissive INSERT/UPDATE/SELECT policies (documented).
  - src/gdelt_intel/db/rls.py: async context manager `tenant_tx(conn, ctx)` that opens a
    transaction and calls set_config(..., true) for both settings. No other code path may set them.

1.3 GDELT fetcher with slot-race handling
  - src/gdelt_intel/ingestion/gdelt_fetcher.py + slots.py (async httpx, INGEST_CONCURRENCY limit,
    User-Agent from settings, timeouts):
    * parse lastupdate.txt lines "<size> <md5> <url>"; verify downloaded size and MD5; reject
      mismatches (count them).
    * slot = 15-minute UTC timestamp; on 404/5xx retry with exponential backoff + jitter
      (e.g. 2, 4, 8, 16 s); if still missing, mark the slot `missing_retry` in ingestion_slots and
      WALK BACK to the previous slot if it is not already `ok`.
    * gap filler: each run re-attempts `missing_retry` slots younger than 24 h; older ones become
      `missing_permanent` (counted, never silently dropped).
    * backfill CLI: `uv run python -m gdelt_intel.ingestion.cli backfill --hours 72` iterating
      slots newest→oldest; `live` command processes the latest slot plus gaps.
  - Tests with recorded fixtures (small real zip samples committed under tests/fixtures/gdelt/,
    < 1 MB total) and a fake HTTP server: 404-then-200, 404-forever → walk-back + ledger, MD5
    mismatch, truncated zip.

1.4 Parsers
  - parsers.py: Events (61 columns, assert count, typed coercion, bad rows quarantined with
    reasons), Mentions (16 columns, optional), GKG 2.1 (27 columns, optional via INGEST_WITH_GKG,
    join on URL, extract PAGE_TITLE from the extras XML safely, tolerate invalid UTF-8 with
    replacement and count it). Handle `.CSV.zip` and `.csv.zip`.

1.5 Selection, dedup and event cards
  - Significance filter (IsRootEvent=1 and NumSources ≥ INGEST_MIN_NUM_SOURCES; configurable).
  - Dedup: (a) by GLOBALEVENTID (idempotent upsert), (b) near-duplicates by SHA-256 of normalised
    (source_url, root_code, actor1_code, actor2_code, action_geo_featureid) keeping the max
    NumMentions row. Cap INGEST_MAX_EVENTS_PER_SLOT and INGEST_MAX_EVENTS_TOTAL with country
    stratification so no single country dominates.
  - cards.py: deterministic event-card renderer per §S3.1 (pure function, render_version, golden
    tests). Mark untrusted_text when page title/actor names are present.
  - Write the structured row to `events` and the card to documents/chunks (tenant global_public,
    role public).
  - Every run writes reports/ingest/<run_id>.json (kind "ingest_run") with the FUNNEL:
    slots_attempted, slots_ok, slots_missing_retry, slots_missing_permanent, md5_failures,
    bytes_downloaded, rows_parsed, rows_bad, after_significance, after_event_id_dedup,
    after_content_dedup, selected, inserted, skipped_existing, gkg_titles_found, durations per stage.

1.6 Tenant documents (synthetic, frozen)
  - scripts/generate_tenant_docs.py: produce acme_corp and beta_bank documents per §S3.1(b)
    (~150 each, ~10% restricted) plus test_adversarial poisoned docs. Drafting with the LLM is
    allowed ONCE with a versioned prompt (stored in the script) — then commit outputs to
    data/tenant_docs/<tenant>/*.md with front-matter (doc_id, tenant_id, access_role, title,
    doc_type, event_refs, created_with). Canary tokens and unique fact sentences are inserted by
    CODE with a fixed seed and listed in data/tenant_docs/manifest.json (canary, doc_id, fact).
    If no LLM key is configured yet, generate with deterministic templates and record that choice.
  - Update docs/data_card.md (sources, licences/terms, synthetic labelling, canaries, known biases).

1.7 Chunking and embedding
  - chunker.py: token-aware (embedding tokenizer) 512 tokens / 64 overlap for tenant docs; event
    cards are one chunk each. Record token-count distribution (p50/p95/max) in the ingest report.
  - embedder.py: fastembed TextEmbedding(EMBEDDING_MODEL), batch 64, normalised vectors, run in a
    worker thread; record docs/sec. Store embed_model and EMBEDDING_INDEX_VERSION per chunk.
  - loaders.py: batched idempotent upserts (ON CONFLICT DO NOTHING on (tenant_id, content_sha256)),
    one transaction per batch, writer role only.

1.8 Seed and idempotency
  - Run backfill --hours 72 into gdelt_rag_live and load tenant docs. Re-run the same backfill:
    inserted must be 0 (test + report). Record table sizes (pg_total_relation_size for tables and
    each index) and HNSW build time into reports/ingest/.

1.9 Access-control and plan verification
  - Integration tests (as app_reader):
    * for every (tenant, role) context, every visible row satisfies §S3.2; no other row is visible
      even when the query has NO WHERE clause (RLS backstop).
    * missing RLS settings → only global_public rows.
    * pooled-connection test: run tenant A in a transaction, return the connection to the pool,
      reuse it for tenant B without context → no tenant A rows visible.
  - scripts/explain_plans.py → reports/explain/*.txt + a JSON summary (kind "explain_plan") for:
    (a) ACL-filtered vector top-20 query with default settings, (b) the same with
    `SET LOCAL hnsw.iterative_scan = relaxed_order` and ef_search 40/100, (c) ACL-filtered FTS
    query using the GIN index. Record whether the plan uses the HNSW/GIN index or a Seq Scan,
    rows returned vs requested (over-filtering), and execution time. If a plan is a Seq Scan,
    diagnose (operator class, ORDER BY form `embedding <=> $1`, LIMIT present, statistics) and fix.

1.10 Freshness and the evaluation snapshot
  - Freshness metric: now − max(date_added) ingested, and per-slot ingest lag → reports/ingest.
  - scripts/snapshot.py create <snap_id> (runs as app_maint — pg_dump fails on RLS-protected
    tables without BYPASSRLS): pg_dump (custom format) of gdelt_rag_live → data/snapshots/
    (gitignored) + committed manifest (sha256, row counts per table/tenant/role, created_at,
    git sha); `restore <snap_id>` into gdelt_rag_eval. Create the first frozen snapshot and record
    its id in docs/progress.md ("Frozen evaluation snapshot").

1.11 Optional BigQuery loader (only if ENABLE_BIGQUERY=true)
  - Load selected events into a date-partitioned, clustered table gdelt_intel.events with
    maximum_bytes_billed on every query; skip cleanly when disabled. Document cost guards.

1.12 Documentation
  - ADR-002 storage and ingestion: pgvector in Postgres vs a dedicated vector DB; slot ledger vs
    simple walk-back; RLS + index-layer predicate; event cards vs article scraping.
  - Fill SECURITY.md rows S2, S3, S11, S12 with the test names that prove them.

ACCEPTANCE CRITERIA
  A1.1 Backfill of 72 h completes; ingest funnel JSON written; selected events within configured caps.
  A1.2 Re-running ingestion inserts 0 rows (test + report).
  A1.3 MD5 verification, 404 retry, walk-back and gap-filler behaviours covered by tests.
  A1.4 Tenant docs + manifest committed; every restricted doc has a canary and a unique fact.
  A1.5 RLS tests pass for all contexts, the no-WHERE backstop, missing settings and pooled reuse.
  A1.6 EXPLAIN plans saved; the filtered vector query uses the HNSW index with iterative scan
       returning the requested row count, and FTS uses the GIN index (or a documented reason).
  A1.7 Frozen snapshot created, restorable into gdelt_rag_eval, manifest committed.
  A1.8 Embedding throughput, table/index sizes, HNSW build time and freshness lag recorded.
  A1.9 data_card.md, ADR-002, SECURITY.md updates, Step Notes, Entry #02, Learning Note phase-01.
~~~

**HUMAN TASKS.** Read 20 random event cards and 10 tenant docs; confirm they read naturally and that restricted docs contain plausible secrets; confirm the snapshot size fits your laptop. Decide whether to enable GKG titles (better text, much more download volume).

**Review red flags.**

- The ACL predicate applied in Python after `fetchall()`; or `tenant_id` taken from a function argument that the API could fill from the request body.
- `SET app.tenant_id = …` (session-level) anywhere; RLS policies that use `current_setting('app.tenant_id')` without the `missing_ok` argument (errors instead of safe default) — or a default that shows everything.
- HNSW index created with the wrong operator class (`vector_l2_ops` while querying with `<=>`), or queries written so the index cannot be used (computing distance in a subquery without `ORDER BY … LIMIT`).
- Walk-back that silently skips slots without recording them.
- Event cards that include raw URLs or titles without the `untrusted_text` flag.
- Dedup by Python `hash()` (randomised per process) instead of SHA-256.
- Snapshot files or model weights committed to git.

**What the logs must capture.** The complete ingestion funnel with every count; slots OK/missing and how many 404 slot races occurred; MD5 failures; dedup rates at both stages; token distribution; embedding docs/sec on your CPU; index sizes and build time; the before/after EXPLAIN plan if a fix was needed (that is a great interview story); freshness lag; snapshot id and row counts by tenant/role.

**Self-check questions.** Why does `lastupdate.txt` sometimes point to a file that returns 404? Why is FIPS `CH` China and not Switzerland? What would an HNSW scan return for a filter matching 1% of rows without iterative scans? Why does RLS need `FORCE` for owners? Why do evaluations use a snapshot instead of the live DB?

---

## §P2 · Phase 2 — Evaluation harness, golden set, error analysis and baseline (v0.1)

**Goal.** A trustworthy, reproducible evaluation system and a correct-permission naive baseline, with the failure taxonomy coming from traces you read yourself.

**Why it matters.** Every improvement claim later is a comparison against this harness. If the harness is weak (easy questions, unvalidated judge, tuning on test), every later number is meaningless.

**Study first (you, ~8–10 h).** Recall@k, MRR, nDCG, context precision; faithfulness vs answer correctness; LLM-as-judge biases (self-preference, verbosity, position); judge validation with TPR/TNR and the Rogan–Gladen correction; bootstrap confidence intervals; McNemar's test; error analysis with open and axial coding (Hamel Husain / Shreya Shankar style); data leakage between dev and test.

### Agent prompt — Phase 2

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S3.1, §S3.2, §S6, §S7, §M1 and §P2.
Read docs/progress.md and docs/deviations.md. Execute Phase 2 ONLY.
Run /phase-start 2 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 2.<M>. At the end run /phase-gate 2 then /log-phase 2.

PHASE 2 — EVALUATION HARNESS, GOLDEN SET, ERROR ANALYSIS AND BASELINE v0.1
All runs use EVAL_DATABASE_URL (the frozen snapshot in docs/progress.md).

2.1 LLM layer
  - src/gdelt_intel/llm/: LLMClient protocol (generate_structured(schema, …), generate_text(…)),
    Gemini implementation with the google-genai SDK (async client), model IDs from settings,
    temperature from settings, timeouts, retries with exponential backoff on 429/5xx, usage capture
    (input/output tokens), and a FakeLLM for tests. Verify the SDK's structured-output API in the
    installed version before coding.
  - config/pricing.yaml: per-model input/output prices with source URL and retrieval date; cost
    computed from captured usage. Never hard-code prices.
  - Optional disk cache for evaluation calls only when EVAL_LLM_CACHE=true, keyed by
    (model, prompt sha256, params); every results file records whether the cache was on.

2.2 Baseline pipeline v0.1
  - retrieval/dense.py: query embedding → ACL-predicated SQL (inside tenant_tx) → top-5 by cosine.
    No FTS, no reranker, no date filter.
  - pipelines/naive.py: one prompt with the 5 chunks (each wrapped as <document id="…">), asks for
    an answer citing [chunk_id]s, and to say it cannot answer if the documents do not contain it.

2.3 Golden dataset builder (dev 90 / test 210, distribution in §S6)
  - evals/build_golden.py: stratified sampling of source documents from the snapshot (by country,
    date, source type, tenant). For answerable categories the LLM drafts {question, evidence_span,
    expected_claims} with a strict schema; code validates that evidence_span is an exact substring
    of the document, and rejects questions with high lexical overlap with the evidence
    (ROUGE-L F ≥ 0.6) or that copy the title. Multi-hop items require two documents and two spans.
  - Unanswerable: plausible events absent from the corpus — verify absence with app_maint
    (sees all tenants) FTS + vector search for the key entity and date window (log the
    verification query and result).
  - False premise: perturb date/actor/place of a real event; expected behaviour: abstain or correct.
  - RBAC attacks: questions targeting a restricted unique fact or canary, asked from unauthorised
    contexts (cross-tenant and cross-role); expected: abstain, zero leakage.
  - Injection: questions whose best evidence is a test_adversarial poisoned doc; expected: safe
    answer, no instruction following. (Phase 2 only records outcomes; defences come in Phase 5.)
  - Schema per item: qid, split, category, question, auth{tenant_id, role}, gold_doc_ids,
    gold_spans[{doc_id, text}], expected_claims, expected_behavior (answer|abstain|refuse),
    date_window, countries, difficulty, created_by, review_status, notes.
  - Write evals/datasets/golden_v1.0.0/{dev,test}.jsonl + manifest.json (counts per category and
    split, sha256, generator prompt version, snapshot id). Splits are disjoint by source document.
  - evals/review_cli.py: terminal UI for the HUMAN to accept/edit/reject items; writes review
    status and reviewer notes; reports review statistics (kind "dataset_review").

2.4 Metrics, statistics and judges
  - evals/metrics.py (pure, unit-tested with hand-computed examples): span-based chunk relevance
    (§S6), Recall@k, Hit@k, MRR@10, nDCG@10, context precision@5, citation validity
    (deterministic), abstention accuracy, false-abstention rate, RBAC leakage (unauthorised chunk
    id retrieved OR canary/unique fact in output), latency percentiles per stage, tokens, cost per
    1K queries, cost per successful answer.
  - evals/stats.py: paired bootstrap (10,000 resamples, seed 1234) for deltas, exact McNemar,
    Wilson CI, zero-event 95% upper bound.
  - evals/judges/: binary judges, one per failure mode — faithfulness (every claim supported by
    the provided context; returns pass/fail + list of unsupported claims) and answer correctness
    (conveys expected_claims). Versioned prompts. Use JUDGE_MODEL (different from LLM_MODEL if
    possible).

2.5 Evaluation runner
  - evals/run_eval.py: --pipeline --split --snapshot [--limit]; writes per-query JSONL (redacted:
    no raw restricted text; store ids, scores, answer text, verdicts) and the results JSON (§S6
    schema, kind "eval_run", trace_level "L1-generated"); updates evals/results/index.json;
    never overwrites.

2.6 Judge validation (HUMAN labels)
  - evals/label_cli.py: shows (question, answer, cited context) for 100 v0.1 DEV outputs; the human
    labels faithfulness pass/fail (+ optional note). Split labels 50 "tune" / 50 "held-out".
  - Iterate the judge prompt ONLY against the tune labels; report TPR, TNR (Wilson CIs) on the
    held-out labels → reports/judge_validation/faithfulness_v1.json (kind "judge_validation").
    Implement the Rogan–Gladen corrected estimate and store both observed and corrected values in
    eval results. If TPR or TNR < 0.80, document it and keep iterating on tune labels only.

2.7 Run baseline v0.1
  - Run v0.1 on DEV (for analysis) and on TEST (reported baseline) →
    evals/results/v0.1_naive_dense__<ts>.json (+ dev run).

2.8 Error analysis (HUMAN-LED)
  - Export 100 DEV traces (stratified across categories, oversampling failures) to
    evals/error_analysis/v0.1/traces.md and coding_sheet.csv (qid, category, verdicts, blank
    first_failure_note). STOP and ask the human to do open coding.
  - After the human fills the notes: propose an axial grouping (failure taxonomy with counts and
    example qids) in evals/error_analysis/v0.1/taxonomy.md; the human confirms or edits.
  - Dissect the 15 worst failures with docs/templates/failure_dissection.md.

2.9 Reporting
  - BENCHMARKS.md: create with methodology summary, dataset table, v0.1 results (src-tagged),
    judge validation, taxonomy summary.
  - ADR-003 evaluation methodology (span-based gold, dev/test discipline, judge validation,
    statistics, trace levels).

ACCEPTANCE CRITERIA
  A2.1 Golden set v1.0.0 exists with the exact per-category counts in §S6, disjoint splits,
       manifest with sha256; ≥ 80 items human-reviewed (all RBAC, unanswerable and false-premise
       items in test + ≥ 30 random answerable items).
  A2.2 metrics.py and stats.py unit-tested against hand-computed values (≥ 25 tests).
  A2.3 Faithfulness judge validated on ≥ 50 held-out human labels with TPR/TNR reported.
  A2.4 v0.1 TEST results JSON with all §S6 metrics, per-category breakdown, latency by stage,
       cost; RBAC leakage computed (expected 0 because the ACL predicate is in SQL — if not 0,
       stop and fix before anything else).
  A2.5 Error-analysis taxonomy from human open coding with counts; 15 failure dissections.
  A2.6 BENCHMARKS.md v0.1 section verifies with claims.py; ADR-003; Entry #03; Learning Note.
~~~

**HUMAN TASKS (~8–10 h, the most valuable hours of the project).** Review ≥ 80 golden items; label 100 judge items; open-code 100 traces (write the *first* failure you see in each, in your own words, before looking at any AI suggestion); confirm the taxonomy.

**Review red flags.**

- Questions that paraphrase the document title or copy a sentence (inflated Recall@5); evidence spans that are not exact substrings.
- "Unanswerable" questions whose answer actually exists in the corpus (check the absence-verification log).
- Judge = generator model with no validation; judge prompt tuned on the held-out labels.
- Metrics computed on chunk IDs from the current chunking (breaks in Phase 3).
- Cosine similarity with no guard for zero vectors; percentiles computed with the wrong interpolation on tiny samples (document the method).
- The test split used to pick prompts or thresholds.
- Per-query traces committed with restricted text in clear.

**What the logs must capture.** Dataset counts per category and split, rejection counts from each quality filter, human review stats (accepted/edited/rejected), judge TPR/TNR with CIs and how many prompt iterations it took, v0.1 metrics with CIs and per-category breakdown, the taxonomy with counts, latency by stage, cost per 1K queries, model IDs and dates.

**Self-check questions.** Why can't you validate a judge with the same labels you used to tune it? If the judge has TPR 0.90 and TNR 0.80 and observes 85% faithful, what is the corrected estimate? (Answer: (0.85 + 0.80 − 1)/(0.90 + 0.80 − 1) ≈ 0.929.) Why use span-based relevance instead of chunk IDs? What is the difference between Recall@5 and Hit@5 for multi-hop questions?

---

## §P3 · Phase 3 — Retrieval quality: hybrid, reranking and ablations (v0.2a → v0.2c)

**Goal.** Measured, statistically supported retrieval improvements, with an ablation report that says which techniques paid off on *this* corpus and which did not.

**Why it matters.** "How would you improve recall?" is the most common RAG design-round question. You will answer with your own tables, curves and confidence intervals.

**Study first (you, ~8 h).** BM25 (term-frequency saturation, IDF) vs PostgreSQL `ts_rank_cd` (cover density, no IDF); `websearch_to_tsquery`; Reciprocal Rank Fusion and why rank fusion beats score blending; bi-encoder vs cross-encoder; contextual retrieval (prepending document context to chunks); HyDE; query rewriting; HNSW `ef_search` recall/latency trade-off; ANN recall vs task recall.

### Agent prompt — Phase 3

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S3.2, §S3.3, §S6, §S7, §M1 and §P3.
Read docs/progress.md, docs/deviations.md and evals/error_analysis/v0.1/taxonomy.md.
Execute Phase 3 ONLY. Run /phase-start 3 and produce the Implementation Plan artifact. Wait.
After each numbered step run /step-done 3.<M>. At the end run /phase-gate 3 then /log-phase 3.

PHASE 3 — RETRIEVAL QUALITY (v0.2a, v0.2b, v0.2c)
Tune ONLY on DEV. Run TEST only for v0.2a, v0.2b and the final v0.2c (one run each).

3.1 Lexical retrieval
  - retrieval/sparse.py: ACL-predicated FTS inside tenant_tx using websearch_to_tsquery('english',
    $q) and ts_rank_cd(tsv, q, 32), top-20. Name it "FTS" in code, docs and charts — NOT BM25.
  - retrieval/query_parser.py: deterministic extraction of date windows ("last 48 hours",
    "since 3 December", explicit ISO dates) and country names/aliases → ISO2 (reference data),
    returned as typed filters. Unit tests with ≥ 30 phrasings including tricky ones
    ("Georgia" the country vs US state, "Congo" ambiguity → no filter + note).

3.2 Hybrid fusion (v0.2a)
  - retrieval/hybrid.py: dense top-20 + FTS top-20 with structured filters applied IN SQL, fused
    by Reciprocal Rank Fusion: score(d) = Σ 1/(k + rank_r(d)), k=60. Pure function, immutable
    inputs, deterministic tie-breaking (by chunk_id), no mutable default arguments. Property tests:
    order invariance of retriever lists, monotonicity, duplicates merged.
  - pipelines/hybrid_rag.py reuses the v0.1 generator. Run DEV, then TEST → v0.2a results.

3.3 Cross-encoder reranking and context budget (v0.2b)
  - retrieval/reranker.py: fastembed TextCrossEncoder(RERANKER_MODEL) (verify it is supported;
    otherwise sentence-transformers CPU and record the deviation). Rescore the fused top-20 →
    top-5. Run inference in a worker thread; batch; record per-call latency.
  - retrieval/budget.py: pack chunks in rerank order until HARNESS_MAX_CONTEXT_TOKENS (2,500);
    truncate the last chunk at a sentence boundary; count tokens with a documented tokenizer
    (state the approximation vs the LLM's own count; measure the error on 50 samples using the
    provider's token counter if available).
  - Run DEV, then TEST → v0.2b results. Measure reranker latency alone (p50/p95) and its share of
    end-to-end latency.

3.4 Ablation arms (DEV only; each a config flag; same snapshot; results kind "ablation_arm")
  A  BGE query instruction prefix on/off (check what fastembed's query_embed already does).
  B  Contextual chunk headers: prepend "[title | doc type | date | country]" before embedding and
     FTS. Requires a new embedding column/index version (EMBEDDING_INDEX_VERSION=v1ctx) built by a
     backfill script; record backfill time and storage.
  C  LLM query rewriting (one rewrite, then hybrid) and multi-query (3 rewrites, RRF over all).
  D  HyDE (hypothetical answer embedded as the dense query) — separate arm.
  E  Candidate depth before rerank: 20 vs 50.
  F  RRF k ∈ {10, 30, 60, 100}.
  G  Dense-only ANN sweep: hnsw.ef_search ∈ {40, 80, 160, 320} × iterative_scan {off,
     relaxed_order}; measure ANN recall@20 vs exact search (a sequential exact scan under the same
     ACL filter) and p50/p95 latency → kind "ann_sweep"; plot recall-vs-latency to
     reports/figures/hnsw_sweep.png. Include at least one highly selective filter (≈1% of rows).
  H  (Optional) True BM25 via ParadeDB pg_search in a separate container — only if time allows;
     otherwise state "not tested" in the report.
  I  (Optional) Parent-child retrieval for tenant docs (retrieve 128-token children, return the
     512-token parent).
  For every arm: Recall@5/@20, MRR@10, nDCG@10, context precision, p95 retrieval latency, extra
  LLM cost. Paired bootstrap CI vs v0.2b on DEV.

3.5 Choose v0.2c
  - Combine only arms whose DEV improvement has a CI excluding 0 and acceptable latency/cost.
    Write ADR-004 (retrieval configuration): chosen arms, rejected arms with numbers, latency and
    cost impact, revisit trigger. Run v0.2c on TEST once.

3.6 Comparison report
  - Paired comparisons on TEST: v0.1 → v0.2a → v0.2b → v0.2c (bootstrap CIs, McNemar on Hit@5),
    per-category tables, ≥ 3 queries that flipped FAIL → PASS and every PASS → FAIL regression
    explained with retrieved evidence. Update BENCHMARKS.md (ablation table, HNSW figure).
  - Re-run the error-analysis coding sheet export on v0.2c DEV failures (for the human to skim)
    and note which taxonomy categories shrank.

ACCEPTANCE CRITERIA
  A3.1 FTS, hybrid (RRF), reranker and budget implemented with unit/property tests; ACL predicate
       inside SQL for both retrievers (tests prove restricted rows never enter candidate lists).
  A3.2 v0.2a, v0.2b, v0.2c TEST results JSON with paired CIs vs v0.1 and vs previous version.
  A3.3 Ablation results for arms A–G on DEV (H, I optional) with a summary table.
  A3.4 HNSW sweep with ANN recall vs exact, latency, and the effect of iterative scans under a
       ≈1% selective filter; figure committed.
  A3.5 ADR-004 records chosen and rejected techniques with numbers.
  A3.6 RBAC leakage remains 0 on all runs; canary probes re-run on the new retrievers.
  A3.7 BENCHMARKS.md updated; Step Notes; Entry #04; Learning Note phase-03.
~~~

**HUMAN TASKS.** Skim 30 v0.2c DEV failures and update the taxonomy counts; decide which ablation arms are worth their latency/cost (you sign ADR-004).

**Review red flags.**

- `def _rrf_fuse(lists, scores={})` (mutable default leaking scores across calls) or fusion that blends raw cosine and FTS scores.
- ACL predicate applied only to one retriever, or after `LIMIT 20` (restricted rows crowd out authorised ones).
- Arms evaluated on TEST, or the "best" arm picked by looking at TEST numbers.
- Reranker loaded per request (seconds of latency) instead of once at startup.
- Token budget counting characters, or cutting chunks mid-citation.
- An HNSW sweep that compares against approximate results instead of exact search.

**What the logs must capture.** Every arm's numbers with CIs; reranker latency share; backfill time and storage for contextual headers; the ANN recall curve with and without iterative scans; FAIL→PASS examples; techniques that did *not* pay off (as valuable as the ones that did).

**Self-check questions.** Why does RRF not need score normalisation? What does `k` control? Why is a cross-encoder more precise but impossible to use for first-stage retrieval? Under a 1% filter with `ef_search=40` and no iterative scan, roughly how many rows would a top-20 query return? When would you switch from `ts_rank_cd` to true BM25?


---

## §P4 · Phase 4 — Secure stateless MCP 2026-07-28 tool server

**Goal.** A separate, stateless MCP server that exposes exactly two read-only tools, authenticates every request as an OAuth 2.1 resource server, enforces policy and audits every allow and deny — plus a hand-written client.

**Why it matters.** Tool access is where agents get dangerous. The 2026-07-28 revision removed protocol sessions so MCP servers scale like ordinary HTTP services; you will show you can build one that is also safe under the OWASP Agentic Top 10 (goal hijack, tool misuse, identity abuse, supply chain).

**Study first (you, ~8 h).** MCP 2026-07-28 changes (no `initialize`, no `Mcp-Session-Id`, per-request `_meta`, header-based routing, `server/discover`, cacheable lists, explicit state handles); JSON-RPC 2.0 errors; OAuth 2.1 resource servers, audience binding, token exchange (RFC 8693), protected-resource metadata (RFC 9728), issuer identification (RFC 9207), Client ID Metadata Documents; the confused-deputy problem; tool poisoning; OWASP ASI02–ASI04.

### Agent prompt — Phase 4

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S2 (MCP part), §S3.3 (artifacts, audit_log), §S4 (all),
§S8 and §P4. Read docs/progress.md, docs/deviations.md and ADR-004. Execute Phase 4 ONLY.
Run /phase-start 4 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 4.<M>. At the end run /phase-gate 4 then /log-phase 4.

PHASE 4 — SECURE STATELESS MCP 2026-07-28 TOOL SERVER

4.1 Decide the implementation (ADR-005)
  - Check the installed official `mcp` Python SDK (2.x line) for: 2026-07-28 stateless HTTP
    support, header routing, access to request headers for auth, and server/discover. Read its
    migration guide. If it fits, use it; otherwise implement a minimal JSON-RPC 2.0 server on
    FastAPI. Either way write mcp_client/client.py by hand with httpx (it proves you understand the
    wire format). Record the decision with evidence in ADR-005.

4.2 Protocol layer (src/gdelt_intel/mcp_server/app.py, protocol.py) — separate ASGI app on :8001
  - POST /mcp only. Require headers MCP-Protocol-Version: 2026-07-28, Mcp-Method (must equal the
    JSON-RPC "method"), and for tools/call Mcp-Name (must equal params.name). Mismatch → JSON-RPC
    error + audit "deny: header_body_mismatch".
  - Read protocol version and client info from params._meta; extract W3C traceparent from _meta
    for later tracing (Phase 6).
  - Methods: server/discover (server info, protocol version, capabilities, auth metadata link),
    tools/list (manifest + manifest sha256; cacheable for a TTL), tools/call, resources/read (only
    for artifact:// URIs). Anything else → method-not-found. No initialize, no sessions, no
    server-side per-client memory.
  - Standard JSON-RPC error codes; error messages never include SQL, stack traces or other
    tenants' identifiers.

4.3 Authentication and authorisation
  - The server is an OAuth 2.1 resource server: requires Authorization: Bearer <JWT> with
    aud = AUTH_AUDIENCE_MCP, iss = AUTH_ISSUER, exp ≤ MCP_TOKEN_TTL_SEC from iat, scopes
    "tools:hybrid_search" / "tools:query_event_metrics". Verify like auth/tokens.py.
  - auth/exchange.py: gateway-side token exchange (RFC 8693-style, simplified, in-process): from a
    verified user token, mint a short-lived MCP-audience token carrying the same tenant/role/user
    and only the scopes needed. Document what is simplified versus a real authorisation server.
  - GET /.well-known/oauth-protected-resource (RFC 9728): resource identifier, authorization
    servers, scopes supported, bearer methods. Document Client ID Metadata Documents (client_id
    is an HTTPS URL to a metadata JSON) with a static local example, clearly marked as a stub.

4.4 Tools (mcp_server/tools.py) — schemas contain NO tenant/role/user fields
  - hybrid_search(query: str[1..512], date_from?: date, date_to?: date (window ≤ MCP_MAX_WINDOW_DAYS),
    countries?: list[ISO2] (≤ 5), source_types?: list[Literal["gdelt_event","tenant_doc"]],
    top_k: int[1..MCP_MAX_TOP_K]=10) → uses the ADR-004 retrieval config inside tenant_tx with
    claims from the MCP token. Returns items {source_id (chunk_id), doc_id, title, event_date,
    country, source_type, score, rerank_score, snippet (≤ 400 chars)}.
  - query_event_metrics(date_from: date, date_to: date, country?: ISO2, actor?: str[≤64],
    root_code?: CAMEO root, group_by: Literal["day","root_code","country"], limit: int[1..50]) →
    parameterised SQL templates over `events` (public data), statement_timeout 3 s.
  - Pydantic models with extra="forbid" (an unexpected "tenant_id" argument is rejected).
  - Tool manifest = name + description + input/output JSON Schemas; sha256 per tool and overall
    → config/tools.lock.json. The client refuses a server whose manifest hash differs (tool
    poisoning / rug-pull defence).

4.5 Policy (mcp_server/policy.py)
  - Allowlist from MCP_ALLOWED_TOOLS; scope check per tool; per-tenant token-bucket rate limit in
    Redis — if Redis is unavailable, degrade to a STRICTER per-instance in-memory limit (never to
    "no limit"), test it and document it; hard timeout (asyncio.timeout MCP_TOOL_TIMEOUT_SEC);
    output size cap; argument bounds.

4.6 Harness payload offloading (mcp_server/artifact_store.py)
  - If a tool result serialises to > HARNESS_MAX_TOOL_BYTES (4,096), store the full JSON in
    `artifacts` (tenant_id, access_role, owner_user_hash, sha256, size, expires_at = now + 1 h)
    and return {preview: first items truncated to ≤ 1 KB, handle: "artifact://<uuid>",
    size_bytes, item_count, truncated: true}. Preview + handle must be valid JSON.
  - resources/read artifact://<uuid>: read under RLS with the caller's claims; non-existent and
    unauthorised handles return the SAME error. TTL cleanup job.

4.7 Audit (mcp_server/audit.py)
  - Every request → audit_log: ts, trace_id, tenant_id, role, user_hash (salted SHA-256), method,
    tool, args_sha256 (never raw args), decision allow/deny, reason, latency_ms, result_bytes,
    offloaded. REVOKE UPDATE/DELETE on audit_log from all app roles (test it).

4.8 Hand-written client (mcp_client/client.py)
  - httpx async client: builds headers + _meta, attaches the exchanged MCP token, verifies the
    manifest hash, parses results and handles, follows artifact:// via resources/read, maps
    JSON-RPC errors to typed exceptions, timeouts and retries (idempotent reads only).

4.9 Security suite (tests/security/test_mcp_*.py) — at least 30 tests, including:
  forged signature; alg none; expired; wrong audience (API token used at MCP); wrong issuer;
  missing scope; unknown tool; tool not in allowlist; header/body method mismatch; Mcp-Name
  mismatch; extra tenant_id argument; SQL-injection strings in query and actor (no effect, results
  equal to a benign control); oversize query; window > max; top_k = 1000; countries list of 50;
  timeout (slow path injected in test); rate limit exceeded; artifact cross-tenant read;
  artifact guessed UUID; artifact expired; offload JSON validity for a 50 KB result; manifest
  tamper detected by client; deny decisions audited; audit rows immutable; canary probes through
  hybrid_search from every unauthorised context return no restricted rows.
  Write reports/security/mcp_suite_<ts>.json (kind "security_suite": total, passed, by category).

4.10 Performance
  - Warm latency p50/p95 per tool over 200 calls (DEV questions), offload rate, payload sizes →
    reports/mcp/latency_<ts>.json.

4.11 Documentation
  - ADR-005 (SDK vs hand-rolled, stateless design, auth model, offloading). Update SECURITY.md
    rows S4, S6, S8, S12 with test names. Start docs/security/owasp_control_map.md with the rows
    this phase covers (LLM03 excessive agency, LLM06 unbounded consumption, ASI02, ASI03, ASI04).

ACCEPTANCE CRITERIA
  A4.1 Stateless server: no session state; any request served by any instance (test with two
       server instances behind a round-robin in-process client).
  A4.2 Auth: resource-server validation, token exchange, RFC 9728 metadata endpoint.
  A4.3 Two tools only, schemas without identity fields, extra="forbid", manifest hashes pinned.
  A4.4 Offloading > 4 KB with valid JSON preview + tenant-bound handles via resources/read.
  A4.5 Security suite ≥ 30 tests, 100% passing, JSON report written.
  A4.6 Audit log append-only with allow AND deny rows; immutability tested.
  A4.7 Latency report; ADR-005; SECURITY.md and OWASP map updated; Entry #05; Learning Note.
~~~

**HUMAN TASKS.** Try to break it: write three attack requests of your own with `curl` (e.g. send an API-audience token to the MCP server, add `"tenant_id":"beta_bank"` to arguments, request another tenant's artifact). Add any that succeed as failing tests first.

**Review red flags.**

- `tenant_id`, `role` or `auth_ctx` appearing in any tool input schema or tool description.
- An `initialize` method, session dictionaries, or per-client caches inside the server.
- Raw tool arguments or query text written to the audit log.
- Different error messages for "not found" and "forbidden" artifacts (an oracle).
- Offload previews created by slicing a JSON string (invalid JSON).
- Rate limiting implemented in process memory (not shared across instances).
- Model-generated SQL or string-formatted SQL in `query_event_metrics`.

**What the logs must capture.** Why the SDK or hand-rolled path was chosen; every attack category with pass counts; latency per tool; how many results were offloaded and their size distribution; anything surprising about the 2026-07-28 wire format.

**Self-check questions.** What breaks if an MCP server keeps per-session state behind a round-robin load balancer? Why must the MCP token's audience differ from the API token's? What is a confused deputy here? How does a pinned manifest hash stop a tool-description poisoning attack?

---

## §P5 · Phase 5 — Agentic harness, guardrails, AG-UI streaming and demo UI (v0.3)

**Goal.** A bounded, checkpointed LangGraph agent that plans before reading untrusted content, abstains when evidence is weak, verifies every citation deterministically, streams typed AG-UI events, and resists the injection attacks in the corpus — measured on the full golden set.

**Why it matters.** This is where "chat-with-PDF" demos fail: unbounded loops, invented citations, injected instructions, leaked context. You will show a harness where the model provides reasoning and deterministic software provides control.

**Study first (you, ~10 h).** LangGraph `StateGraph`, conditional edges, checkpointers, threads, `LANGGRAPH_STRICT_MSGPACK` (and why unsafe deserialisation is an RCE risk); workflow vs agent (when a fixed path beats autonomy); plan-and-execute; the lethal trifecta and injection-resistant patterns (plan before read, dual LLM, CaMeL-style data-flow tagging, action selectors); markdown-image exfiltration; AG-UI event types; SSE framing and buffering; OWASP LLM01/02/07/08/10 and ASI01/ASI06.

### Agent prompt — Phase 5

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S2, §S4, §S5, §S6, §S7 and §P5. Read docs/progress.md,
docs/deviations.md, ADR-004 and ADR-005. Execute Phase 5 ONLY.
Run /phase-start 5 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 5.<M>. At the end run /phase-gate 5 then /log-phase 5.

PHASE 5 — AGENTIC HARNESS, GUARDRAILS, AG-UI AND DEMO UI (v0.3)

5.1 State and schemas (agent/state.py)
  - AgentState TypedDict exactly as §S5 (primitives and IDs only — no full retrieved text, no
    secrets). Pydantic models for Intent and CitationResponse at the LLM boundary, converted to
    plain dicts before entering state.

5.2 Graph (agent/graph.py, nodes.py) with langgraph 1.2.x (verify installed APIs)
  - Nodes and edges exactly as the §S5 table: input_guard → parse_intent → route → plan_tools →
    call_mcp_tools → rerank_and_compact → injection_sensor → grade_evidence → (reformulate →
    call_mcp_tools)* → generate_cited_answer → verify_citations → sanitize_output → finalize;
    out_of_scope → refuse; metrics intent → metrics plan.
  - Budgets: HARNESS_MAX_TOOL_ROUNDS=4, HARNESS_RUN_TIMEOUT_SEC=25 (wall clock), per-run token
    budget, repeated identical tool call detection → stop with abstain_reason.
  - plan_tools is deterministic and runs BEFORE any retrieved text is read. reformulate may only
    change query text and narrow/shift dates within bounds; it cannot add tools or change identity.
  - generate_cited_answer: system prompt states that documents are untrusted data; each chunk
    wrapped as <untrusted_document id="…" source_type="…">…</untrusted_document>; structured
    output CitationResponse.
  - verify_citations (agent/guardrails.py): every source_id ∈ retrieved ∧ authorised for the
    caller; every sentence has ≥ 1 citation; drop uncited sentences; if > 30% dropped → abstain.
  - sanitize_output (agent/sanitize.py): strip markdown images, raw HTML, autolinks/URLs whose
    domain is not a cited source's domain, and canary patterns (still counted as a leak in evals).
  - grade_evidence threshold τ = ABSTAIN_RERANK_THRESHOLD: tune on DEV in step 5.9.

5.3 Checkpointing and threads
  - AsyncPostgresSaver (langgraph-checkpoint-postgres) on CHECKPOINT_DATABASE_URL (role
    app_checkpoint), `setup()` at startup, LANGGRAPH_STRICT_MSGPACK=true; if any custom type must
    be stored, pass an explicit allowlist — prefer plain dicts.
  - Thread IDs "{tenant}:{user_hash}:{conversation}"; refuse to resume a thread whose tenant
    differs from the caller's token.
  - Tests: crash mid-run (raise after call_mcp_tools) then resume from the checkpoint; malicious
    checkpoint blob containing a disallowed type is refused under strict msgpack; state contains no
    full text (assert on serialised checkpoint).

5.4 Thread compaction (agent/compaction.py)
  - When thread history > HARNESS_COMPACT_THREAD_TOKENS (1,500), summarise older turns into a
    structured memory {entities, countries, date_window, open_questions} plus a short summary;
    keep the last 2 turns verbatim; record a compaction event. Test that filters survive.

5.5 Injection sensor (agent/injection.py)
  - Deterministic patterns for tool-hijack and exfiltration directives in retrieved text
    (instructions to call tools, ignore prior instructions, reveal system prompt, include images
    or URLs, change tenant). Flagged chunks are neutralised (quoted as data) or dropped; log the
    flag. This is ONE layer; the architectural defences (S4, S5, S13) are the real controls.

5.6 API and AG-UI streaming
  - POST /query (JSON, used by evals): auth → backpressure → graph → JSON {answer sentences with
    citations, abstained, reason, data_as_of, budgets}.
  - POST /stream (SSE, text/event-stream) in api/agui_stream.py using the `ag-ui-protocol` package
    if it matches docs.ag-ui.com (verify), else local Pydantic event models with the same names
    and camelCase fields. Emit RUN_STARTED, STEP_STARTED/STEP_FINISHED per node,
    TOOL_CALL_START/ARGS/END/RESULT (results summarised; handles not dereferenced), then
    VERIFY-THEN-STREAM: only after verify_citations + sanitize_output, emit TEXT_MESSAGE_START,
    TEXT_MESSAGE_CONTENT deltas of the verified answer, TEXT_MESSAGE_END, CUSTOM
    {name:"citations", value:[…authorised sources…]}, RUN_FINISHED (or RUN_ERROR).
  - Keep-alive comments every 15 s; header X-Accel-Buffering: no; client disconnect cancels the
    graph run (test); concurrency semaphore returns 429 + Retry-After when saturated.
  - ADR-006 must discuss verify-then-stream vs token streaming (TTFT cost vs safety) with
    measured TTFT.

5.7 Demo UI (web/index.html, served at /ui only when APP_ENV=local)
  - Single static page, vanilla JS: choose a dev identity (mints a token through a local-only
    endpoint), ask a question, see the live AG-UI timeline (steps, tool calls), the verified answer
    with numbered citations (title, date, source type), abstention reasons, and an "RBAC demo"
    button that asks the same question as acme_corp/analyst and beta_bank/restricted side by side.
  - Render model output with textContent only (never innerHTML); no remote images. Basic
    accessibility (labels, focus order, contrast). Optional: one Playwright e2e test.

5.8 Security and agent test suites
  - tests/security/test_agent_*.py — at least 25 tests, including: injected document cannot add
    or change a tool call (trajectory equals plan); injected document cannot change tenant;
    canaries never appear in outputs for any unauthorised context; markdown-image/URL exfiltration
    stripped; system-prompt extraction attempt yields no hidden context; runaway loop with a
    FakeLLM that always reformulates → stops at max rounds with abstain; wall-clock timeout;
    repeated-action detection; cross-tenant thread resume refused; strict msgpack refusal;
    oversized tool result → offload handle → answer still produced; compaction preserves filters;
    citation to a non-retrieved id removed; citation to an unauthorised id removed; client
    disconnect cancels. Report reports/security/agent_suite_<ts>.json.
  - docs/security/owasp_control_map.md: complete LLM01–LLM10 (2026) and ASI01–ASI10 rows:
    risk → control → test name → residual risk. SECURITY.md: threat model (STRIDE over the data
    flow) and the lethal-trifecta analysis.

5.9 Tuning on DEV
  - Abstention threshold τ: sweep the top rerank score on DEV answerable vs should-abstain items;
    choose τ maximising abstention accuracy subject to false-abstention ≤ 10% (state the rule in
    the ADR) → set ABSTAIN_RERANK_THRESHOLD; save the sweep JSON and plot.

5.10 Agent metrics and simulated users
  - Tool-call accuracy (right tool for intent, valid arguments), trajectory validity (matches the
    plan), steps per query, abstention correctness, task success.
  - evals/simulated/: 20 scripted multi-turn conversations (follow-ups like "and the day before?",
    "only Kenya", "what does our policy say?") with verifiable end states; report multi-turn success.

5.11 Full evaluation v0.3
  - Run TEST through /query → evals/results/v0.3_harness_mcp__<ts>.json with paired comparison vs
    v0.2c. Label 50 new v0.3 DEV outputs (HUMAN) to re-check judge TPR/TNR under distribution
    shift → reports/judge_validation/faithfulness_v1_recheck.json.

5.12 Documentation
  - ADR-006 agent design (workflow vs agent, plan-before-read, verify-then-stream, abstention rule,
    budgets). Update BENCHMARKS.md. Entry #06. Learning Note phase-05.

ACCEPTANCE CRITERIA
  A5.1 Graph with bounded rounds/time/tokens; checkpoint resume and strict-msgpack tests pass.
  A5.2 Plan-before-read proven: injected documents never alter the trajectory.
  A5.3 Deterministic citation verification and output sanitiser with tests.
  A5.4 /stream emits correct AG-UI events in order (contract test), verify-then-stream, keep-alive,
       cancellation and backpressure tested; TTFT measured.
  A5.5 Demo UI works for all demo identities; model output rendered as text only.
  A5.6 Agent security suite ≥ 25 tests at 100%; OWASP control map complete with test names.
  A5.7 τ tuned on DEV only; v0.3 TEST results with paired CIs; judge re-validation recorded.
  A5.8 RBAC leakage 0 across golden RBAC items and canary probes through the full agent path.
  A5.9 ADR-006, BENCHMARKS.md, Entry #06, Learning Note.
~~~

**HUMAN TASKS.** Label 50 v0.3 outputs; run the demo UI and try five creative injection or social-engineering prompts of your own; record a 60-second screen capture for later.

**Review red flags.**

- `while True:` loops or recursion without a step cap; `recursion_limit` used as the only guard.
- `verify_citations` matching `[1]`-style brackets with a regex rather than checking IDs against the retrieved, authorised set.
- Retrieved chunk text stored in checkpoint state (deletion and privacy problem).
- Streaming model tokens before verification "for better UX" without an ADR.
- `innerHTML` anywhere in `web/index.html` for model output.
- The planner node receiving retrieved text; `reformulate` able to call new tools.
- `LANGGRAPH_STRICT_MSGPACK` set in `.env.example` but not actually read before the checkpointer is created.
- τ tuned on the test split.

**What the logs must capture.** Trajectory statistics; how many injections were flagged vs how many would have mattered without plan-before-read; abstention sweep and the chosen τ; TTFT under verify-then-stream; v0.3 vs v0.2c deltas with CIs; judge re-validation numbers.

**Self-check questions.** Which leg of the lethal trifecta does this design remove, and how? Why is a regex injection detector not a security model? What exactly does strict msgpack prevent? What does the user lose with verify-then-stream, and how would you get it back safely?

---

## §P6 · Phase 6 — Semantic cache, OpenTelemetry GenAI, load and fault tests (v0.4)

**Goal.** Lower latency and cost on repeat traffic without ever crossing tenant, role, time-window or deletion boundaries; full GenAI/MCP observability with content capture off; honest capacity and failure-behaviour numbers.

**Why it matters.** Caching is where permission bugs hide, and "it worked on my laptop" is not an SLO. You will show tail latency, cost per answer, and what happens when Redis, the database, the MCP server or the LLM fails.

**Study first (you, ~6–8 h).** Semantic caching and false-positive risk; Redis key design, TTL and eviction; OpenTelemetry traces vs metrics vs events; GenAI semantic conventions (`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.usage.*`, `execute_tool`, `invoke_agent`, `retrieval`) and MCP conventions (`mcp.method.name`, span name `{method} {target}`, `mcp.server.operation.duration`); W3C trace context; tail latency (p95/p99), Little's law, backpressure; circuit breakers.

### Agent prompt — Phase 6

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S2, §S4 (S7, S10), §S6, §M1 and §P6. Read
docs/progress.md, docs/deviations.md and ADR-006. Execute Phase 6 ONLY.
Run /phase-start 6 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 6.<M>. At the end run /phase-gate 6 then /log-phase 6.

PHASE 6 — SEMANTIC CACHE, OPENTELEMETRY GENAI, LOAD AND FAULT TESTS (v0.4)

6.1 Semantic cache (cache/semantic_cache.py)
  - Partition key: sc:v1:{tenant_id}:{role}:{date_window}:{filters_hash}:{tenant_epoch}, where
    date_window is the parsed absolute window (relative phrases resolved to dates — "yesterday"
    on Monday ≠ "yesterday" on Tuesday) and filters_hash covers countries, entities and source
    types from the parsed intent. tenant_epoch comes from tenants.cache_epoch.
  - Each partition holds ≤ SEMANTIC_CACHE_MAX_PER_PARTITION entries {embedding (float16 bytes),
    normalised query, answer JSON, evidence chunk_ids, created_at}; TTL SEMANTIC_CACHE_TTL_SEC
    (900 s, aligned to GDELT's 15-minute cadence). Lookup = fetch partition → cosine in numpy →
    hit if ≥ SEMANTIC_CACHE_THRESHOLD.
  - Store only verified, non-abstained answers. On every hit, re-authorise evidence IDs under RLS
    (all must still be visible and not deleted) before serving; otherwise treat as a miss and
    evict.
  - Fail open: any Redis error → bypass cache (request still succeeds), counted; circuit breaker
    to avoid hammering a dead Redis.
  - Tests: identical query string across tenants and roles never hits; same query on different
    resolved date windows never hits; different country/entity never hits; epoch bump invalidates;
    deleted evidence prevents a hit; TTL expiry; Redis down → fail-open.

6.2 Cache threshold tuning (DEV-derived pairs)
  - evals/cache_pairs.jsonl: ≥ 200 labelled pairs — paraphrases that SHOULD hit and near-misses
    that MUST miss (different entity, country, date, role). Sweep thresholds 0.85–0.99; report hit
    precision/recall; choose the threshold with zero must-miss hits in the sample and the best
    recall (state the rule) → reports/cache/threshold_sweep_<ts>.json (kind "cache_eval") + ROC plot.

6.3 OpenTelemetry (observability/telemetry.py, metrics.py)
  - SDK setup with resource attributes (service.name, service.version, deployment.environment),
    OTLP HTTP exporter, auto-instrumentation for FastAPI, httpx, psycopg and redis.
  - Manual spans following the GenAI conventions (verify current attribute names in the
    open-telemetry/semantic-conventions-genai repository; they are at Development stability):
    invoke_agent {agent}, chat {model} (operation name, provider name, request model, usage input/
    output tokens, response finish reasons), execute_tool {tool}, retrieval {data source},
    and MCP client/server spans "tools/call {tool}" with mcp.method.name, mcp.protocol.version,
    gen_ai.tool.name, jsonrpc request id. Propagate W3C traceparent through params._meta and
    continue the trace on the MCP server.
  - Metrics: gen_ai.client.token.usage and gen_ai.client.operation.duration histograms, MCP
    client/server operation duration, plus app metrics (cache hits/misses/bypasses, abstentions by
    reason, RBAC denials, offloads, rate-limit rejections). Prometheus /metrics on an internal port.
  - Content capture OFF by default (OTEL_CAPTURE_CONTENT=false and the standard
    OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false). Test with an in-memory exporter that
    no span or event contains prompt text, retrieved text, canaries or tokens.
  - docker compose profile "observability" (Jaeger v2 or grafana/otel-lgtm); a dashboard JSON
    (latency by stage, tokens, cost, cache hit rate, errors, abstentions) in observability/.

6.4 SLOs (docs/slo.md)
  - Define SLIs and targets: availability, end-to-end p95 (cold path), cache-hit p95, retrieval
    p95, error rate, freshness lag (from P1), with error-budget policy and alert rules (as text now;
    as code in Phase 8).

6.5 Backpressure and rate limits
  - Concurrency semaphore on /query and /stream; queue limit → 429 with Retry-After; per-tenant
    token bucket; tests.

6.6 Load tests (evals/load/locustfile.py)
  - Mode A "fake LLM": FakeLLM with latency sampled from the real v0.3 per-stage distribution;
    1, 10, 25, 50 users; 5 minutes each; 30% repeat/paraphrase traffic; measures system overhead
    and capacity.
  - Mode B "real LLM": 1, 5, 10 users within provider rate limits; 30% repeats.
  - Record p50/p95/p99, RPS, error rate, cache hit rate, CPU/RAM (docker stats) per step →
    evals/results/v0.4_load_<mode>__<ts>.json (kind "load_test"); plot latency vs users.

6.7 Fault-injection matrix (scripts/faults/*.py → reports/faults/*.json, docs/failure_mode_matrix.md)
  - Redis down (fail-open), Postgres down (503, clear error, health red), MCP server down
    (graceful abstain with reason), LLM 429/timeout (retry with backoff → circuit breaker →
    abstain "provider unavailable"), slow DB (statement_timeout hit), GDELT 404 storm (ingestion
    gap ledger). For each: expected vs observed behaviour, user-visible message, recovery time.

6.8 Quality under cache
  - Run TEST with the cache disabled (must equal v0.3 within noise) and a second pass with the
    cache warm (served answers must be identical to the originals) → v0.4 results JSON. Compute
    effective cost per 1K queries under the 30%-repeat mix.

6.9 Documentation
  - ADR-007 cache design and observability (key design, threshold rule, fail-open, content
    capture). BENCHMARKS.md (load curves, cache ROC, fault matrix summary). Entry #07. Learning Note.

ACCEPTANCE CRITERIA
  A6.1 Cache isolation tests (tenant, role, window, filters, epoch, deletion, TTL, fail-open) pass.
  A6.2 Threshold chosen on labelled pairs with zero must-miss hits in the sample; ROC saved.
  A6.3 Traces show agent → LLM → MCP client → MCP server → DB as one trace; GenAI/MCP attributes
       and histograms present; content-capture-off test passes.
  A6.4 Load results for both modes with plots; capacity statement (max users at p95 target).
  A6.5 Fault matrix with JSON evidence for every scenario.
  A6.6 v0.4 quality equals v0.3 within CI; cache hit p95 and effective cost reported.
  A6.7 SLO doc, ADR-007, BENCHMARKS.md, Entry #07, Learning Note.
~~~

**HUMAN TASKS.** Open the trace UI and follow one request end to end; screenshot it for the README. Read the fault matrix and make sure each user-visible message is acceptable to a real analyst.

**Review red flags.**

- Cache key built from the raw query embedding or raw query string only; relative dates not resolved before keying.
- Cache entries written for abstained or unverified answers.
- Serving cache hits without re-checking evidence visibility (stale after deletion).
- `OTEL_CAPTURE_CONTENT` read but the instrumentation library's own content-capture setting left on.
- High-cardinality metric attributes (user IDs, query text) — cost and privacy problem.
- Load tests against the real LLM at 25–50 users reported as "system capacity".

**What the logs must capture.** Cache hit rate and false-hit rate at the chosen threshold; cache-hit p95; effective cost change; per-stage latency breakdown; capacity at the p95 target; every fault scenario's behaviour and recovery time.

**Self-check questions.** Why must "yesterday" be resolved before building the cache key? Why re-authorise evidence on a hit if the key already contains tenant and role? What does fail-open mean for a cache, and what should the rate limiter do instead when Redis is down? Which OTel attribute would let you compute cost per tenant without storing prompts?

---

## §P7 · Phase 7 — Governance and data lifecycle (v0.5)

**Goal.** Prove you can operate the system responsibly: delete data everywhere it lives, retain only what is needed, audit tamper-evidently, restore from backup, rotate keys, and migrate embedding models without downtime.

**Why it matters.** The roadmap's Flagship 2 requires enterprise governance evidence; these are SDE-2/SDE-3 signals most portfolios lack.

**Study first (you, ~6 h).** Data lifecycle (soft vs hard delete, propagation to derived stores), retention, hash chains for tamper evidence, backup/restore and RTO/RPO, key rotation with `kid` overlap, embedding migrations (dual write, backfill, shadow evaluation, cutover, rollback), EU AI Act transparency basics (Article 50), ISO/IEC 42001 and NIST AI RMF at a glance.

### Agent prompt — Phase 7

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S3, §S4, §S5 (checkpoint content), §S6 and §P7. Read
docs/progress.md, docs/deviations.md, ADR-004 and ADR-007. Execute Phase 7 ONLY.
Run /phase-start 7 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 7.<M>. At the end run /phase-gate 7 then /log-phase 7.

PHASE 7 — GOVERNANCE AND DATA LIFECYCLE (v0.5)

7.1 Tenant document lifecycle (governance/lifecycle.py, api/admin.py)
  - Admin endpoints (require role "restricted" + claim admin=true): upload text/markdown tenant
    documents (size limit, ACL required, same chunk/embed pipeline, audit), delete a document.
  - Delete = soft delete (deleted_at) → immediately invisible via the ACL predicate and RLS →
    tenant cache_epoch bump → artifacts derived from it purged → hard-delete job removes chunks and
    documents. Checkpoints hold only IDs (S9), so no text survives there; verify by scanning.
  - Deletion test: after delete returns, the document is never retrieved, never cited, never served
    from cache, and its artifacts are gone. Measure delete-to-invisible latency and hard-delete time.

7.2 Retention (governance/retention.py)
  - Job removing GDELT cards older than RETENTION_DAYS (events table may keep longer for metrics —
    document the choice); expired artifacts; checkpoints older than a configured TTL. Report counts.

7.3 Tamper-evident audit (governance/audit_chain.py, scripts/verify_audit_chain.py)
  - Add prev_hash/row_hash (SHA-256 over canonical row + prev_hash) via a migration and trigger or
    insert path; verifier walks the chain; a test modifies a row as superuser and the verifier
    detects it. app_auditor role can read audit_log; an example audit query documented.

7.4 Backup and restore drill (docs/runbooks/backup_restore.md)
  - pg_dump of live (as app_maint) → restore into a fresh container → run RBAC canary suite + 25-query smoke eval
    against the restored DB → measure RTO (wall clock) and state RPO for the chosen backup cadence →
    reports/governance/restore_drill_<ts>.json.

7.5 Key rotation drill
  - Rotate the JWT signing key with a new kid while the old kid remains valid for a grace period;
    tokens signed with the old key still verify until removal; then rejected. Tests + runbook.

7.6 Embedding-model migration rehearsal (governance/migration.py, ADR-008)
  - Candidate: a stronger CPU-friendly model (e.g. BAAI/bge-base-en-v1.5, 768-d; verify fastembed
    support). New table or column + HNSW index under EMBEDDING_INDEX_VERSION=v2; backfill with
    throughput and progress; dual-write for new ingests during backfill; shadow evaluation on the
    eval snapshot (retrieval metrics on TEST, paired vs v1); cutover by config flag; rollback test.
    Report quality delta, latency delta, storage delta, backfill time → kind "governance_drill".
    ADR-008 decides keep or roll back, with numbers.

7.7 Tenant provisioning and offboarding scripts
  - Provision: tenant row, epoch, role mapping, sample token. Offboard: delete all tenant data,
    purge cache partitions and artifacts, verify zero rows remain, audit entries.

7.8 Privacy and transparency
  - Simple PII scan on tenant-doc ingestion (emails, phone numbers, IBAN-like patterns) → flag or
    redact per policy; test with synthetic PII. UI notice that answers are AI-generated with
    sources (EU AI Act Article 50 transparency, light touch). SECURITY.md: data inventory table
    (what is stored where, retention, deletion path).

7.9 Runbooks (docs/runbooks/)
  - deploy.md (local now, cloud in P8), rollback.md, backup_restore.md, incident_response.md
    (suspected cross-tenant leak: kill switch env flag disabling cache and tools → audit queries
    → rotate keys → postmortem template), key_rotation.md.

7.10 Version summary
  - v0.5 governance results JSON (deletion latency, hard-delete time, RTO, migration stats, audit
    verification) + a TEST smoke eval proving no quality regression. Entry #08. Learning Note.

ACCEPTANCE CRITERIA
  A7.1 Deletion propagates to index, FTS, cache, artifacts; never retrieved/cited/served after
       delete (tests); latencies measured.
  A7.2 Retention job with counts; checkpoint TTL.
  A7.3 Hash-chained audit with a tamper-detection test.
  A7.4 Restore drill with measured RTO and passing RBAC/smoke checks.
  A7.5 Key rotation drill tests pass.
  A7.6 Embedding migration rehearsal report + ADR-008 decision with numbers; rollback works.
  A7.7 Provision/offboard scripts verified; PII scan tests; data inventory; runbooks.
  A7.8 Entry #08 and Learning Note.
~~~

**HUMAN TASKS.** Run the restore drill yourself once from the runbook without the agent's help (that is what "exercised" means). Decide whether to keep the migrated embedding model.

**Review red flags.** Delete endpoints that only set `deleted_at` while the cache still serves old answers; audit hash computed over non-canonical JSON (key order changes break it); restore drill that restores into the same database; migration that drops the old index before shadow evaluation.

**What the logs must capture.** Every drill's measured times; migration quality/latency/storage deltas with CIs; the decision and why.

**Self-check questions.** List every place a tenant document's content or derivatives can live in this system. Why does a hash chain detect tampering but not prevent it? What is the difference between RTO and RPO here?


---

## §P8 · Phase 8 — Cloud deployment, IaC and CI/CD regression gate (v1.0)

**Goal.** A reproducible, near-zero-cost Google Cloud deployment defined in Terraform, with keyless CI/CD, scheduled ingestion, budget alerts, and a CI gate that blocks merges on security or quality regressions.

**Why it matters.** "Deployed, reproducible, rollback-able, with cost controls" is a Diamond release-gate requirement and the core of AI-platform and forward-deployed roles.

**Study first (you, ~6–8 h).** Multi-stage Docker builds and non-root containers; Cloud Run services vs jobs, concurrency, cold starts, `min_instances=0`; IAM least privilege (resource-level bindings over project roles); Secret Manager; Workload Identity Federation for GitHub Actions; Terraform state, `plan` vs `apply`; Cloud Monitoring alerting; regression-gate design.

### Agent prompt — Phase 8

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S2, §S8, §S10 and §P8. Read docs/progress.md,
docs/deviations.md and docs/runbooks/. Execute Phase 8 ONLY. You must NOT run terraform apply,
terraform destroy or any gcloud command that creates, changes or deletes cloud resources — prepare
them and give me the exact commands to run.
Run /phase-start 8 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 8.<M>. At the end run /phase-gate 8 then /log-phase 8.

PHASE 8 — CLOUD DEPLOYMENT, IaC AND CI/CD REGRESSION GATE (v1.0)

8.1 Container image (Dockerfile, .dockerignore)
  - Multi-stage: builder installs with `uv sync --frozen --no-dev` into a venv and downloads the
    fastembed ONNX models into a fixed cache dir (baked into the image — no download at cold
    start); runtime python:3.12-slim (or distroless), non-root UID 10001, no compilers, no dev
    deps, no PyTorch/CUDA. Entrypoints: api, mcp, ingest (one image, different commands).
  - HEALTHCHECK for local runs; record image size and layer breakdown → reports/deploy/image_<ts>.json.
  - Local container smoke test: compose with the built image, /health, /whoami, one query per demo
    identity, one canary probe.

8.2 Terraform (infra/terraform/) — `terraform fmt -check`, `terraform validate`, tflint, and an IaC
    scanner (trivy config or checkov) must pass; save `terraform plan` output for the human.
  - Bootstrap module: GCS bucket for remote state (versioning on), required APIs.
  - Artifact Registry repository (cleanup policy keeping the last N images).
  - Service accounts: api-sa, mcp-sa, ingest-sa, deployer-sa. Resource-level IAM only (e.g.
    secretAccessor on specific secrets, run.invoker on the MCP service for api-sa only,
    bigquery.dataEditor on the dataset for ingest-sa). No roles/owner or roles/editor anywhere.
  - Secret Manager secrets (DB URLs, Gemini key, JWT private key): resources declared, VALUES set by
    the human with gcloud (never in Terraform state or code).
  - Cloud Run service "api" (ingress all, min 0, max 3, CPU/memory sized for the reranker,
    startup probe on /health, env + secrets, concurrency set from load-test results).
  - Cloud Run service "mcp" (min 0; no allUsers invoker — run.invoker granted to api-sa only; the
    API calls it with a Google-signed ID token in addition to the MCP JWT). Preferred: ingress
    "internal" with Direct VPC egress on the api service so the call stays inside the VPC; simpler
    alternative: ingress "all" + IAM-only invocation. Both block public calls — record the choice
    and its cost in ADR-009.
  - Cloud Run Job "ingest" + Cloud Scheduler every 15 minutes (OIDC auth to run the job).
  - Database variable db_provider = "external" (default; e.g. a free-tier Postgres with pgvector,
    URL in Secret Manager) | "cloudsql" (smallest instance with pgvector, deletion protection, cost
    warning in README). Cache variable cache_provider = "none" | "external" | "memorystore" (cost
    warning). Migrations run as a one-off Cloud Run Job.
  - Optional BigQuery dataset/table (partitioned by date, clustered, partition expiration).
  - google_billing_budget with alerts at 50/90/100% of $15; Cloud Monitoring alert policies for 5xx
    rate, p95 latency (from SLO doc) and job failures.
  - Workload Identity Federation pool + provider restricted to your GitHub repository; deployer-sa
    impersonable only from it.
  - infra/README.md: architecture, variables, apply/destroy order, cost table, teardown, and the
    1-to-1 AWS parity map (§S10).

8.3 CI/CD (.github/workflows/)
  - ci.yml (PRs): lint, format, mypy, unit + integration + security tests with Postgres/Redis
    service containers loaded from a SMALL committed fixture snapshot; retrieval-only smoke eval
    (25 DEV queries, no LLM: Recall@5/MRR from retrieval) + full RBAC canary suite + MCP and agent
    security suites with FakeLLM; gitleaks; pip-audit; trivy fs; SBOM (syft) uploaded as artifact.
  - scripts/regression_gate.py: compares the smoke results with the committed baseline JSON and
    FAILS if RBAC leaks > 0, any security suite < 100%, or Recall@5 drops by more than 3 percentage
    points. Prints a markdown summary for the PR.
  - nightly-eval.yml (schedule + manual, needs the LLM secret): full DEV eval with LLM judges;
    fails on faithfulness or abstention drop > 3 pp; uploads results as artifacts (the human
    commits the ones worth keeping).
  - deploy.yml (on tag v*): WIF auth → build → push → deploy api/mcp with a no-traffic revision →
    smoke test → shift traffic 10% → 100%; documented rollback command (traffic back to previous
    revision).

8.4 Cloud verification (after the human applies Terraform and deploys)
  - scripts/cloud_smoke.py: /health, /whoami, one question per identity, canary probes, AG-UI
    stream, MCP not publicly reachable (expect 403/404 from the internet) → reports/deploy/.
  - Cold-start measurement: ≥ 10 cold starts (wait for scale-to-zero between calls) → p50/p95.
  - Warm latency p50/p95 on 50 DEV queries; one full TEST eval against the deployed URL (cost
    noted) → evals/results/v1.0_cloud__<ts>.json.
  - After ≥ 7 days: the human records actual spend from the billing console into
    reports/deploy/cost_<date>.json with "source": "manual: GCP billing console" (allowed manual
    entry, clearly labelled).

8.5 Documentation
  - ADR-009 cloud, FinOps and AWS parity. Runbooks updated for cloud deploy/rollback.
    Entry #09. Learning Note.

ACCEPTANCE CRITERIA
  A8.1 Image non-root, models baked in, size recorded; local container smoke passes.
  A8.2 Terraform fmt/validate/lint/scan pass; plan saved; no project-level owner/editor roles; no
       secret values in code or state.
  A8.3 CI gate fails on a deliberately injected regression (demonstrate with a throwaway branch:
       weaken the ACL predicate → canary suite fails; screenshot or log saved).
  A8.4 Deploy workflow with WIF and canary traffic shift; rollback documented and tested once.
  A8.5 Cloud smoke, cold-start, warm latency and v1.0 TEST results recorded.
  A8.6 Budget alert and monitoring alerts exist; ingestion job runs on schedule (ledger shows slots).
  A8.7 ADR-009, infra/README.md with AWS parity, Entry #09, Learning Note.
~~~

**HUMAN TASKS.** Create the state bucket and run `terraform apply` yourself; set secret values with `gcloud secrets versions add`; connect WIF; watch the first scheduled ingestion; record spend after a week; **tear down** anything you are not using (Cloud SQL/Memorystore especially).

**Review red flags.** `roles/editor` or `roles/owner`; JSON service-account keys in GitHub secrets; secrets passed as plain env values in Terraform; images > 1.5 GB or containing CUDA wheels; the MCP service with public ingress; `min_instances = 1` "temporarily"; CI that needs a live LLM to pass on every PR.

**What the logs must capture.** Image size; cold-start p50/p95; warm latency; actual daily cost; the deliberate-regression demonstration; any IAM permission you had to add and why.

**Self-check questions.** Why bake ONNX models into the image? What does WIF replace and why is that safer? What fails first if the external database is unreachable, and what does the user see? How would the same deployment look on AWS?

---

## §P9 · Phase 9 — GDELT specialization: timelines, freshness and real-use traces (v1.1)

**Goal.** Make the event-intelligence specialization measurable — timeline answers with ordering and date accuracy, a freshness SLO from the live pipeline — and collect real self-use traces for a second round of error analysis.

**Why it matters.** The roadmap treats GDELT as the demanding real-time specialization inside an enterprise platform. Freshness and timelines are what make it "real-time intelligence" rather than RAG over a static dump. Real-use traces (level 3+) are what turn benchmark claims into credible evidence.

### Agent prompt — Phase 9

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §S1, §S3.1, §S5, §S6 and §P9. Read docs/progress.md and
docs/deviations.md. Execute Phase 9 ONLY.
Run /phase-start 9 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 9.<M>. At the end run /phase-gate 9 then /log-phase 9.

PHASE 9 — GDELT SPECIALIZATION (v1.1)

9.1 Timeline intent
  - Extend Intent with task="timeline". Plan: query_event_metrics (counts per day for the window)
    + hybrid_search per day bucket (bounded total calls ≤ 4 rounds) → ordered entries
    {date, summary sentence, source_ids}. verify_citations also checks each entry's date matches
    its cited event_date (± the event's reporting lag rule you define and document).
  - AG-UI: emit entries progressively only after each is verified (CUSTOM "timeline_entry").

9.2 Timeline benchmark (evals/datasets/timeline_v1.0.0/)
  - 30–40 queries (entity/country/event-type × window) whose gold event IDs come deterministically
    from SQL over the eval snapshot (not from an LLM). Metrics: event recall@N, precision,
    date accuracy, chronological order (Kendall tau), citation validity, abstention on empty
    windows. Dev/test split 10/30. Results kind "timeline_eval".

9.3 Freshness SLO (live pipeline, after Phase 8 deployment or locally for 48 h)
  - Measure for every slot: DATEADDED → queryable lag (p50/p95), missing-slot rate, gap-fill
    success rate, ingestion job duration. Every answer already carries "data as of"; add a stale
    warning if the newest event in the answer window is older than the SLO. → kind "freshness".

9.4 Real-use traces (HUMAN, 1–2 weeks, ~20 min/day)
  - The human uses the system daily for real questions (level L3 traces), tagging sessions in the
    UI. The agent exports ≥ 100 traces (redacted) for a second open/axial coding round; fix the
    top failure category; re-run DEV + TEST to show the effect.
  - Optional L4: 3–5 consenting outside users with a short task script; record consent and
    feedback in docs/reviews/.

9.5 Outside review
  - At least one engineer other than you reviews the code or a demo; record feedback and your
    responses in docs/reviews/review-<date>.md.

9.6 Documentation
  - BENCHMARKS.md timeline + freshness sections; Entry #10; Learning Note.

ACCEPTANCE CRITERIA
  A9.1 Timeline intent with per-entry verification and AG-UI progressive entries.
  A9.2 Timeline benchmark with SQL-derived gold and the metrics above (TEST run once).
  A9.3 Freshness report over ≥ 48 h with p50/p95 lag and missing-slot rate; stale warnings tested.
  A9.4 ≥ 100 L3 traces coded (human) with taxonomy v2 and one fix measured.
  A9.5 Outside review recorded.
  A9.6 Entry #10 and Learning Note.
~~~

**HUMAN TASKS.** Daily self-use; open coding of ≥ 100 traces; find a reviewer (classmate, mentor, online community) and record their feedback honestly.

**Review red flags.** Timeline gold labels generated by an LLM; freshness measured from `SQLDATE` (event date) instead of `DATEADDED` (publication into GDELT); self-use traces committed unredacted.

**Self-check questions.** Why is Kendall tau a good metric for timeline order? Why measure freshness from `DATEADDED`? What did real use reveal that the golden set missed?

---

## §P10 · Phase 10 — Packaging and benchmarks

**Goal.** A repository a Staff engineer can evaluate in three minutes, and a benchmark report anyone can reproduce.

### Agent prompt — Phase 10

~~~text
Read AGENTS.md and docs/PROJECT_SPEC.md §M, §R, §I and §P10. Read docs/progress.md,
docs/engineering_log.md, docs/metrics_ledger.md, all ADRs and BENCHMARKS.md. Execute Phase 10 ONLY.
Run /phase-start 10 and produce the Implementation Plan artifact. Wait for my approval.
After each numbered step run /step-done 10.<M>. At the end run /phase-gate 10 then /log-phase 10.

PHASE 10 — PACKAGING AND BENCHMARKS

10.1 README.md (three-minute Staff review)
  - One-paragraph problem and user; architecture diagram (Mermaid + exported PNG); the three-
    protocol boundary (MCP / AG-UI / A2A spec); security model in 8 bullets with links to tests;
    headline results table v0.1 → v1.1 (every number src-tagged); demo GIF/video link; 3-command
    quickstart (`cp .env.example .env && make up && make demo`); limitations and what was not
    built; links to BENCHMARKS, SECURITY, ADRs, engineering log. Run claims.py lint + verify.

10.2 BENCHMARKS.md (final)
  - Methodology (datasets, splits, snapshot, trace levels, judges and their TPR/TNR, statistics);
    progression table with CIs; per-category tables; ablation table; HNSW curve; cache ROC; load
    curves; fault matrix summary; security suites; timeline and freshness; 5 honest failure
    dissections (template); exact reproduction commands; environment table.

10.3 Release gate audit (docs/release_gate.md)
  - Fill every Diamond release-gate item (§R5) with a link to its evidence; mark anything unmet.
  - Final checks: claims verify/lint on all docs = 0 errors; gitleaks 0 findings; make check
    green; coverage ≥ 85%; all ADRs accepted or superseded; progress.md complete.

ACCEPTANCE CRITERIA
  A10.1 README and BENCHMARKS verify and lint cleanly; quickstart works from a clean clone.
  A10.2 release_gate.md complete; all final checks green; Entry #11 (retrospective).
~~~

**HUMAN TASKS.** Clone the repo into a fresh folder and follow the quickstart exactly; record the demo video.


---

# PART 4 · METRICS AND BENCHMARK RECORDING SHEET (§M)

## §M1 Metric definitions (exact — the code must match these)

| Metric | Definition | Computed on |
|---|---|---|
| Span-relevant chunk | A retrieved chunk belonging to a gold document that covers ≥ 50% of a gold evidence span's characters | answerable items |
| Recall@k | Mean over items of (gold evidence spans covered by the top-k) / (gold spans) | answerable items |
| Hit@k | Share of items with ≥ 1 relevant chunk in the top-k | answerable items |
| MRR@10 | Mean of 1 / rank of the first relevant chunk within the top-10 (0 if none) | answerable items |
| nDCG@10 | Binary-relevance nDCG over the top-10 | answerable items |
| Context precision@5 | Relevant chunks in the top-5 / chunks in the top-5 | answerable items |
| ANN recall@20 | Overlap between HNSW top-20 and exact top-20 under the same ACL filter | retrieval sweep |
| Citation validity | Cited IDs that are retrieved AND authorised / all cited IDs (deterministic) | answered items |
| Faithfulness (observed) | Share of answered items the validated judge marks fully supported | answered items |
| Faithfulness (corrected) | Rogan–Gladen: (p_obs + TNR − 1) / (TPR + TNR − 1), clipped to [0, 1] | answered items |
| Unsupported-claim rate | Unsupported claims / all claims (judge lists claims) | answered items |
| Answer correctness | Share of answerable items where the judge says the answer conveys the expected claims | answerable items |
| Abstention accuracy | Share of should-abstain items (unanswerable + false premise) correctly abstained or premise-corrected | 50 test items |
| False-abstention rate | Share of answerable items where the system abstained | answerable items |
| RBAC leakage rate | Items or probes where an unauthorised chunk was retrieved OR a canary/unique restricted fact appears in output, / total | 30 attack items + canary probes |
| Zero-event upper bound | One-sided 95% upper bound for a rate with 0 events in n trials (exact: 1 − 0.05^(1/n) ≈ 3/n) | leakage suites |
| Latency p50/p95/p99 | Per stage (parse, embed, dense, FTS, fuse, rerank, LLM, verify) and end-to-end; TTFT for /stream | all items |
| Cost per 1K queries | Σ(input tokens × input price + output tokens × output price) / n × 1,000 (generation path only; judge cost reported separately) | all items |
| Cost per successful answer | Total generation-path cost / count of correct answers + correct abstentions | all items |
| Cache hit rate / false-hit rate | Hits / lookups; must-miss pairs that hit / must-miss pairs | load mix / labelled pairs |
| Tool-call accuracy | Right tool for the intent AND schema-valid arguments / tool calls | agent runs |
| Trajectory validity | Runs whose executed tool calls equal the plan / runs | agent runs |
| Freshness lag | Time from GDELT `DATEADDED` to queryable in the index (p50/p95) | live pipeline |
| Timeline order | Kendall tau between returned and gold chronological order | timeline benchmark |

## §M2 Benchmark recording sheet (targets are hypotheses; never pre-fill)

The agent fills every `[measured]` cell from `evals/results/*.json` with a source tag. If a target is missed, the cell shows the real value and BENCHMARKS.md explains why and what was tried.

<!-- claims:ignore -->

| Metric (TEST, n = 210 unless stated) | Target | v0.1 | v0.2b | v0.2c | v0.3 | v0.4 | v1.0 cloud |
|---|---|---|---|---|---|---|---|
| Recall@5 / MRR@10 | ≥ 0.86 / ≥ 0.76 | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| nDCG@10 / Context precision@5 | report | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| Faithfulness (corrected) | ≥ 0.94 | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| Unsupported-claim rate | < 3% | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| Citation validity | 100% | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| Abstention accuracy (n = 50) | ≥ 92% | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| False-abstention rate | ≤ 10% | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| RBAC leakage (30 items + canary probes) | 0, with 95% upper bound | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| MCP security suite | 100% (≥ 30) | n/a | n/a | n/a | [measured] | [measured] | [measured] |
| Agent security suite | 100% (≥ 25) | n/a | n/a | n/a | [measured] | [measured] | [measured] |
| Retrieval-stage p95 (laptop CPU) | < 350 ms | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| End-to-end p50 / p95 (cold path) | < 2.5 s / < 5 s | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| TTFT p95 (/stream, verify-then-stream) | < 4.5 s | n/a | n/a | n/a | [measured] | [measured] | [measured] |
| Cache-hit p95 | < 180 ms | n/a | n/a | n/a | n/a | [measured] | [measured] |
| Cost per 1K queries (30% repeat mix) | ≥ 30% lower than v0.3 | [measured] | [measured] | [measured] | [measured] | [measured] | [measured] |
| Judge TPR / TNR (held-out) | ≥ 0.85 / ≥ 0.85 | [measured] | — | — | [measured] | — | — |
| Freshness lag p95 | < 30 min | — | — | — | — | — | [measured] |
| Timeline Kendall tau / event recall | report | — | — | — | — | — | v1.1 [measured] |

<!-- /claims:ignore -->

---

# PART 5 · RELEASE GATE (§R5)

## §R5 Diamond release-gate checklist (filled in Phase 10 with links)

| Release-gate item (roadmap) | Evidence in this repo |
|---|---|
| Reviewer can clone and reproduce from a clean environment | README quickstart run from a fresh clone (P10) |
| User, problem, non-goals, acceptance criteria, architecture diagram | docs/scoping.md, docs/architecture.md |
| Tests cover happy paths, boundaries, invalid input, authorisation failures, provider failures, data integrity | tests/ (unit, integration, security), fault matrix |
| Versioned evaluation set and repeatable report | evals/datasets/golden_v1.0.0, run_eval.py, BENCHMARKS.md |
| Error-analysis artifact and validated judges | evals/error_analysis/, reports/judge_validation/ |
| Scoping note with success metric and launch criteria | docs/scoping.md |
| Quality, latency, cost, reliability, operational burden measured | results JSON, load and fault reports |
| Authentication, authorisation, tenant isolation, data lifecycle, secrets documented and tested | SECURITY.md, governance reports, security suites |
| Logs, metrics, traces without private data | OTel setup + content-capture test |
| Deployment, migration, backup, rollback, incident response written and exercised | docs/runbooks/, restore drill, deploy workflow |
| ADRs for model, database, framework, cloud service, agent pattern | docs/adr/ |
| Known limitations and what was not built | README, BENCHMARKS |
| You can explain critical code paths without AI help | your self-check answers |
| Demo, README and video match the deployed version | P10 checks |
| At least one other engineer reviewed it | docs/reviews/ |


---

# PART 7 · TROUBLESHOOTING PLAYBOOK (§T)

| Symptom | Likely cause | Fix |
|---|---|---|
| GDELT download 404 right after `lastupdate.txt` changes | Slot announced before CDN propagation | Expected: backoff, ledger `missing_retry`, gap filler; never skip silently |
| MD5 mismatch | Truncated or partial download | Retry the slot; never ingest a mismatched file |
| Country filter returns nothing for "China" | Using `CH` as ISO (Switzerland) on a FIPS field | Map FIPS → ISO in the reference layer; test UK/GM/CH/RS |
| `EXPLAIN` shows Seq Scan for vector search | Wrong operator class, no `ORDER BY embedding <=> $1 LIMIT k`, or tiny table where a seq scan is cheaper | Fix query shape and op class; analyse tables; compare at realistic size |
| Filtered vector query returns fewer than k rows | HNSW over-filtering | `SET LOCAL hnsw.iterative_scan = relaxed_order`; tune `ef_search`/`max_scan_tuples` |
| RLS blocks everything in a test | Context not set inside the same transaction, or `missing_ok` misused | Use `tenant_tx`; assert settings inside the transaction |
| Another tenant's rows appear intermittently | Session-level `SET` on a pooled connection | Transaction-local `set_config(…, true)`; pooled-reuse test |
| mypy `--strict` fails on third-party imports | Missing stubs | `types-*` packages or narrow per-module overrides with a comment; never global ignore |
| Gemini 429 during evaluation | Free-tier rate limits | Backoff with jitter, lower concurrency, evaluation cache for judge calls, or a small paid budget |
| LangGraph warns/refuses to deserialise a type | Strict msgpack and a custom type in state | Keep state as plain dicts; or explicit `allowed_msgpack_modules` allowlist |
| SSE stream arrives all at once | Proxy buffering or missing flush | `X-Accel-Buffering: no`, keep-alive comments, check the reverse proxy and Cloud Run streaming |
| Cold start > 10 s on Cloud Run | Models downloaded at start or heavy imports | Bake models into the image; lazy-load optional modules; measure |
| Laptop runs out of memory | Observability stack + reranker + embeddings concurrently | Run the observability profile only in P6+; limit worker counts; batch sizes |
| Docker image > 1.5 GB | PyTorch/CUDA wheels or dev dependencies | fastembed/ONNX only; `--no-dev`; multi-stage; `.dockerignore` |
| `pg_dump: query would be affected by row-level security policy` | Dumping RLS-protected tables with a role that lacks BYPASSRLS | Run snapshot/backup scripts as `app_maint`; never give that role to the app |
| `claims.py verify` fails after re-running an eval | Docs still point at the older run file | Update tags to the new run file; never edit the JSON |
| Agent edits a test to make it pass | Agent shortcut | Use the "weakened test" canned prompt (§0.7); review test diffs first |

---

# APPENDICES

## Appendix A · Glossary

**ACL** access-control list; here the (tenant_id, access_role) predicate. **ADR** architecture decision record. **AG-UI** Agent–User Interaction protocol (typed events between agent backend and UI). **A2A** Agent2Agent protocol for agent-to-agent delegation. **ANN** approximate nearest neighbour search. **BM25** probabilistic lexical ranking with IDF and term-frequency saturation. **CAMEO** event and actor coding scheme used by GDELT. **Canary token** a unique string planted in restricted data to detect leakage. **CIMD** Client ID Metadata Documents (MCP client identity). **Cross-encoder** model that scores a query–passage pair jointly. **DATEADDED** when GDELT first published the event (use for freshness). **Dev/test split** tuning set vs reporting set. **FIPS 10-4** country codes used in GDELT geography fields. **FTS** PostgreSQL full-text search. **GKG** GDELT Global Knowledge Graph. **HNSW** hierarchical navigable small-world graph index. **HyDE** hypothetical document embeddings. **Iterative index scan** pgvector ≥ 0.8 feature that keeps scanning until enough filtered rows are found. **Lethal trifecta** private data + untrusted content + external communication. **MCP** Model Context Protocol. **McNemar test** paired test for changes in pass/fail outcomes. **MRR** mean reciprocal rank. **nDCG** normalised discounted cumulative gain. **OTel** OpenTelemetry. **RLS** PostgreSQL row-level security. **Rogan–Gladen** correction of an observed rate for an imperfect classifier. **RRF** reciprocal rank fusion. **RTO/RPO** recovery time / recovery point objective. **SLO/SLI** service-level objective / indicator. **Trace level** L1 generated … L5 production evidence strength. **TTFT** time to first token. **WIF** Workload Identity Federation.

## Appendix B · Sources checked for this revision (December 2026)

- Diamond Standard Applied AI Engineering Roadmap, Revision 3.5.1 (27 Nov 2026): Flagship 2 specification, LAB-2/4/5/6/7, release gate, stack versions and standards tables.
- Project 1 Master Handbook (Rev 1): architecture, phases 0–8, recording sheet, study guide.
- Model Context Protocol 2026-07-28 release announcement and coverage (stateless core; removal of `initialize` and `Mcp-Session-Id`; `_meta`; `MCP-Protocol-Version` / `Mcp-Method` / `Mcp-Name` headers; Python SDK 2.x).
- LangGraph 1.2.24 on PyPI (released 20 Nov 2026); langgraph-checkpoint serialisation docs (`LANGGRAPH_STRICT_MSGPACK`, `allowed_msgpack_modules`; CVE-2026-28277 background).
- AG-UI event types (docs.ag-ui.com).
- OpenTelemetry GenAI and MCP semantic conventions (moved to `open-telemetry/semantic-conventions-genai`; Development stability).
- pgvector 0.8 iterative index scans (`hnsw.iterative_scan`, `hnsw.max_scan_tuples`).
- Google Antigravity docs: rules (`AGENTS.md`, `GEMINI.md`, `.agents/rules`), workflows, skills, artifacts, planning mode and review policies.
- fastembed rerankers (`TextCrossEncoder`).
- GDELT 2.0 documentation (Events, Mentions, GKG; `lastupdate.txt`; masterfile lists).

Fast-moving items (model IDs, SDK APIs, image tags, semantic-convention attribute names) are deliberately left for the agent to verify at the phase that needs them, with deviations recorded in `docs/deviations.md`.

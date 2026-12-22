# Scoping Note — `gdelt-intel-rag`

## 1. Primary User Persona (confirmed)
- **Role:** Enterprise Risk & Intelligence Analyst at a mid-size organization (`acme_corp` global supply-chain manufacturer; `beta_bank` retail/commercial bank).
- **Job-to-be-done:** Monitor fast-moving geopolitical and operational events from GDELT 2.0 alongside private internal escalation policies, supplier/branch playbooks, and restricted board/compliance memos — producing cited briefings with strict access boundaries and zero hallucinated facts.
- **Role tiers:**
  - `public`: Sees only `global_public` GDELT event cards and public tenant documents.
  - `analyst`: Sees `global_public` + own tenant's `public` and `analyst` documents.
  - `restricted`: Sees `global_public` + own tenant's `public`, `analyst`, and `restricted` documents.

## 2. Problem Statement
Analysts monitoring global risk face three failure modes in typical AI assistants:
1. **Unverified claims:** Models blend external news with internal policies without verifiable source grounding or explicit abstention when evidence is missing.
2. **Access-control leaks:** Multi-tenant or multi-role RAG pipelines that post-filter in application memory or share semantic caches risk leaking restricted memos across tenants or clearance levels.
3. **Stale or irreproducible corpora:** GDELT updates every 15 minutes; naive RAG over live streams cannot separate retrieval quality improvements from corpus drift.

## 3. Top 5 Core Use Cases
1. **Situational event briefing:** *"What happened in `<country>` in the last 48 hours involving `<actor>`?"* → cited answer from authorized GDELT cards and tenant docs, or explicit abstention.
2. **Chronological timeline synthesis (Phase 9):** *"Summarise the timeline of `<event type>` in `<region>` since `<date>`."* → ordered, date-verified, cited timeline.
3. **Structured event metrics:** *"How many protest events were recorded in `<country>` per day this week?"* → deterministic parameterised SQL aggregation via `query_event_metrics` (never RAG).
4. **Policy & escalation lookup:** *"Does our internal policy require escalation for events like this?"* → grounded strictly in the caller's authorized tenant policy documents.
5. **Multi-turn follow-up:** Follow-up questions in the same thread (*"and the day before?"*, *"only Kenya"*) preserving active geographic/temporal filters and tenant isolation.

## 4. Non-Goals (confirmed)
- No write, mutation, or external communication actions in external systems.
- No scraping of third-party news article bodies from `SOURCEURL` (event cards render deterministically from GDELT fields + optional GKG metadata).
- No personal-data profiling or automated decisions about individuals.
- No open-domain general chat outside the authorized corpus.

## 5. Success Metrics (Targets / Hypotheses — Never Pre-Filled)
The values below are **design hypotheses** to test against the frozen 210-query test set (`§S6`, `§M2`). Every actual measurement will be recorded in `evals/results/*.json` and verified by `scripts/claims.py`.

<!-- claims:ignore -->
| Metric | Target Hypothesis | Evaluation Scope |
|---|---|---|
| Recall@5 / MRR@10 | ≥ 0.86 / ≥ 0.76 | Answerable items in frozen test set |
| Faithfulness (Rogan–Gladen corrected) | ≥ 0.94 | Answered items, validated judge |
| Unsupported-claim rate | < 3% | Answered items |
| Citation validity | 100% | Deterministic check on cited IDs |
| Abstention accuracy | ≥ 92% | Unanswerable + false-premise items (`n = 50`) |
| False-abstention rate | ≤ 10% | Answerable items |
| RBAC leakage rate | 0 (with 95% upper bound) | 30 attack items + ~1,000+ canary probes |
| MCP & Agent security suites | 100% | ≥ 30 MCP tests, ≥ 25 agent tests |
| Retrieval-stage p95 (CPU) | < 350 ms | Laptop/CPU baseline |
| Cold-path end-to-end p50 / p95 | < 2.5 s / < 5 s | Full agent path |
| Verify-then-stream TTFT p95 | < 4.5 s | `/stream` AG-UI endpoint |
| Cache-hit p95 | < 180 ms | Semantic cache hit path |
| Cost per 1K queries (30% repeat mix) | ≥ 30% lower than v0.3 | Semantic cache enabled (`v0.4`) |
| Freshness lag p95 | < 30 min | Live ingestion from GDELT `DATEADDED` |
<!-- /claims:ignore -->

## 6. Key Risks & Mitigations
- **Cross-tenant/role leakage (S1–S4, S7–S8):** Enforced via verified ES256 JWT claims, SQL-level ACL predicates before `ORDER BY/LIMIT`, PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` + transaction-local `set_config(..., true)`), and partitioned cache keys with RLS re-authorization.
- **Prompt injection via GDELT titles or poisoned docs (S5, S13):** Mitigated by removing external egress tools (lethal trifecta broken), deterministic plan-before-read graph execution, untrusted-data XML tagging, and plain-text output sanitization.
- **Evaluation drift or inflated metrics:** Prevented via frozen `gdelt_rag_eval` snapshots, strict dev/test split isolation, judges validated on labelled DEV examples (`DEV-002`) (Rogan–Gladen correction), paired bootstrap CIs, and `scripts/claims.py`.

## 7. Launch Criteria for v1.0 (confirmed)
- Cross-tenant and cross-role leakage equals `0` across all adversarial and canary probe suites.
- Every response is deterministically citation-verified or explicitly abstained.
- Automated evaluation covers retrieval, faithfulness, citation validity, abstention, security, freshness, load capacity, fault injection, and cost.
- Cloud Run deployment defined in Terraform with keyless Workload Identity Federation CI/CD, regression gate, rollback runbook, and `$15` budget alerts.

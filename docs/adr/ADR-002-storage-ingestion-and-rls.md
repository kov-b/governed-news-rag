# ADR-002: Storage, GDELT Ingestion, Event Cards, and Index-Layer RLS (Phase 1)

- **Status:** accepted
- **Date / author:** 2026-12-09 · repository maintainer

## Context and constraints
Phase 1 ingests live 15-minute GDELT 2.0 feeds alongside frozen synthetic tenant documents (`acme_corp`, `beta_bank`, `test_adversarial`) while guaranteeing zero cross-tenant or cross-role leakage (`S2`, `S3`, `S12`) and keeping local container memory under `3 GB`.

## Decision drivers and non-goals
- Eliminate post-filtering restricted rows in Python (recall collapse and security exposure).
- Keep vector embeddings, full-text `tsvector`, relational ACL metadata, and `FORCE ROW LEVEL SECURITY` in a single ACID transaction boundary.
- Non-goal: scraping third-party news article HTML from `SOURCEURL`.

## Options considered (with measurements and src tags where empirical)
1. **Single PostgreSQL 18 + pgvector 0.8 store (`HNSW` + `GIN` + `ACL B-tree` + `FORCE RLS`) vs separate vector DB (Qdrant/Pinecone):**
   - Keeping 3,273 <!--[src:reports/ingest/phase1_storage_stats.json#row_counts.documents]--> documents/chunks (`chunks` total size 21.086 <!--[src:reports/ingest/phase1_storage_stats.json#relations.chunks.total_mb]--> MB, HNSW index 6.717 <!--[src:reports/ingest/phase1_storage_stats.json#relations.idx_chunks_embedding_hnsw.total_mb]--> MB, GIN index 3.547 <!--[src:reports/ingest/phase1_storage_stats.json#relations.idx_chunks_tsv_gin.total_mb]--> MB, HNSW reindex 606.02 ms <!--[src:reports/ingest/phase1_storage_stats.json#hnsw_reindex_ms]-->) in one ACID database guarantees transactional consistency and lets PostgreSQL Row-Level Security enforce non-bypassable ACL isolation at the index layer (0.528 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.execution_time_ms]--> filtered HNSW scan returning all 20 <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.rows_returned]--> requested rows).
2. **Deterministic Event Cards (`render_version: card_v1`) vs scraping `SOURCEURL`:**
   - GDELT 2.0 export rows carry zero article prose. Rendering structured Event Cards from CAMEO event codes, QuadClass, Goldstein/AvgTone, counts, and FIPS→ISO2 geography avoids copyright/robots/latency failures and produces deterministic text.
3. **Persistent `ingestion_slots` ledger + 24 h gap filler vs stateless walk-back:**
   - Recording `ok` / `missing_retry` / `missing_permanent` in PostgreSQL tracks CDN propagation races (`lastupdate.txt` announcing a slot before files serve HTTP 200) and automatically recovers transient gaps without silent data loss.
4. **Transaction-local `set_config('app.tenant_id', ..., true)` vs session-level `SET`:**
   - Session-level GUCs leak across pooled connections (`max_size=1` reuse test). Transaction-local `set_config(..., true)` automatically resets when each transaction ends.

## Chosen option and rationale
Adopt PostgreSQL 18 + pgvector (`HNSW m=16, ef_construction=64, vector_cosine_ops`) + generated `tsvector` GIN index + `ENABLE/FORCE ROW LEVEL SECURITY` on `documents`, `chunks`, and `artifacts`, paired with a `PostgresSlotLedger` and deterministic Event Cards. Live 72 h ingestion fetched 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_ok]--> / 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_attempted]--> slots, embedded Event Cards at 46.75 <!--[src:reports/ingest/phase1_backfill_72h.json#embed_throughput_docs_per_sec]--> docs/s on CPU ONNX, and froze `snap_20261209` (7.361 <!--[src:data/snapshots/snap_20261209.manifest.json#dump_size_mb]--> MB dump) cleanly into `gdelt_rag_eval`. *(Full measurements in `docs/engineering_log.md` Entry #02 and `docs/metrics_ledger.md`.)*

## Security and privacy consequences
- `app_reader` has `NOBYPASSRLS` and owns zero tables; missing or stale pool settings fail safe to `global_public` (`public`) rows only (`S3`).
- External text fields (`actor1_name`, `actor2_name`, `page_title`, `test_adversarial` docs) carry `untrusted_text=true`.
- Snapshots/backups run offline strictly as `app_maint` (`BYPASSRLS`) via `scripts/snapshot.py` because `pg_dump` refuses to export RLS-filtered tables under non-`BYPASSRLS` roles.

## Reliability and performance consequences
- pgvector `0.8.x` `hnsw.iterative_scan = relaxed_order` prevents HNSW over-filtering when selective tenant/role predicates match `< 1%` of rows.
- Two-stage deduplication (`GLOBALEVENTID` + content SHA-256) and `filter_new_documents` skip redundant ONNX embeddings on re-runs.

## Cost and operational consequences
- `fastembed` (`BAAI/bge-small-en-v1.5` CPU ONNX) avoids GPU/CUDA dependencies and runs locally at `$0` API cost.

## Reversibility and migration path
- Revisit dedicated vector indexing if corpus size exceeds ~10M chunks or p95 filtered vector latency breaches the `< 350 ms` retrieval SLO. Dual-write and config-flag cutover are rehearsed in Phase 7 (`ADR-008`).

## Validation plan and evidence
- `tests/integration/test_rls_isolation.py`, `reports/ingest/*.json`, `reports/explain/phase1_explain_summary.json`, `data/snapshots/*.manifest.json`, and `make gate P=1`.

## Revisit trigger and owner
- **Trigger:** Corpus > 10M chunks, p95 filtered vector query > 150 ms, or Phase 3 HNSW sweep findings.
- **Owner:** Project maintainer.

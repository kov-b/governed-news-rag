# Phase 1 Worklog — GDELT Ingestion, Corpus, Storage & Index-Layer RBAC

### Step 1.1 — Reference data · 2026-12-09 03:31 UTC · commit pending
- **Why:** Provide authoritative CAMEO event code, QuadClass, FIPS 10-4 → ISO-3166-1 alpha-2, and CAMEO 3-letter country code lookups for event card rendering and normalized geographic filters (§P1.1).
- **What I did:**
  - Retrieved official GDELT lookup tables (`CAMEO.eventcodes.txt`, `CAMEO.country.txt`, `FIPS.country.txt`) from `https://www.gdeltproject.org/data/lookups/`.
  - Implemented `scripts/build_reference_data.py` to compile `data/reference/cameo_events.json` and `data/reference/countries.json`.
  - Implemented cached lookups in `src/gdelt_intel/ingestion/reference.py` (`load_reference_tables`, `ReferenceTables`), created `docs/data_card.md`, and added `tests/unit/test_reference.py`.
- **Inputs:** Official `CAMEO.eventcodes.txt` (`311` lines), `CAMEO.country.txt` (`262` lines), `FIPS.country.txt` (`274` lines), retrieved `2026-12-09`.
- **Outputs:** `scripts/build_reference_data.py`, `data/reference/cameo_events.json`, `data/reference/countries.json`, `src/gdelt_intel/ingestion/{__init__,reference}.py`, `docs/data_card.md`, `tests/unit/test_reference.py`.
- **Results:** `310` CAMEO event codes, `20` root codes (`01`–`20`), `4` QuadClass names, and `246` FIPS→ISO2 mappings built; `2` unit tests (`test_fips_to_iso2_critical_mappings`, `test_cameo_event_and_country_lookups`), `ruff`, and `mypy --strict src` passed.
- **How much / how fast:** Reference loading cached via `lru_cache(maxsize=4)`; tests completed in `0.01` s.
- **Difficulties:** `http://data.gdeltproject.org/documentation/CAMEO.eventcodes.txt` redirected to `https://` and returned 404; located the live official lookup files at `https://www.gdeltproject.org/data/lookups/`.
- **Decisions:** Committed compiled JSON lookups in `data/reference/` so runtime code and tests require zero network calls or external `pycountry` dependency.
- **Next:** Add `fastembed` and `pgvector`, create `db/migrations/0001_init.sql`, `db/migrate.py`, and transaction-local `db/rls.py` in Step 1.2.

### Step 1.2 — Migrations, roles and transaction-local RLS · 2026-12-09 03:36 UTC · commit pending
- **Why:** Materialize the Phase 1 relational, vector (384-d HNSW), FTS (`tsv` GIN), events, slot ledger, artifacts, and append-only audit schema with `FORCE ROW LEVEL SECURITY` and transaction-local RLS context (§P1.2, §S3.2, §S3.3).
- **What I did:**
  - Added `fastembed` (`0.9.1` CPU ONNX via `onnxruntime 1.32.0`) and `pgvector` (`0.5.1`) via `uv add` (verified zero `torch`/`nvidia`/`triton` packages in `uv.lock`).
  - Authored `db/migrations/0001_init.sql` creating `tenants`, `documents`, `chunks`, `events`, `ingestion_slots`, `ingestion_runs`, `artifacts`, `audit_log`, ACL/HNSW/GIN/events indexes, least-privilege grants, `REVOKE UPDATE/DELETE/TRUNCATE` on `audit_log`, and `ENABLE + FORCE ROW LEVEL SECURITY` with `app_reader` SELECT and explicit `app_writer` policies.
  - Implemented `src/gdelt_intel/db/migrate.py` (`schema_migrations` checksum tracking) and `src/gdelt_intel/db/rls.py` (`tenant_tx` calling `set_config(..., true)`).
  - Applied `0001_init.sql` to both `gdelt_rag_live` and `gdelt_rag_eval` and verified idempotent re-runs.
- **Inputs:** `pyproject.toml`, `uv.lock`, `.env` (`DATABASE_URL_OWNER`, `EVAL_DATABASE_URL`).
- **Outputs:** `pyproject.toml`, `uv.lock`, `db/migrations/0001_init.sql`, `src/gdelt_intel/db/{__init__,migrate,rls}.py`.
- **Results:** `0001_init.sql` applied cleanly to `gdelt_rag_live` and `gdelt_rag_eval`; second run applied `none (up to date)`; `ruff` and `mypy --strict src` (`14` files) clean.
- **How much / how fast:** `71` total locked packages; zero PyTorch/CUDA wheels.
- **Difficulties:** Importing `apply_migrations` inside `db/__init__.py` triggered a `runpy` `RuntimeWarning` when running `python -m gdelt_intel.db.migrate`; removed the eager re-export from `db/__init__.py`.
- **Decisions:** Used `NULLIF(current_setting('app.tenant_id', true), '')` inside RLS policies so both unset (`NULL`) and empty (`''`) GUCs fail safe to `global_public` (`public`) rows only.
- **Next:** Implement the async GDELT fetcher with slot-race walk-back/gap-filler (`slots.py`, `gdelt_fetcher.py`) and 61/16/27-column parsers (`parsers.py`) in Steps 1.3–1.4.

### Step 1.3 — GDELT fetcher with slot-race handling · 2026-12-09 03:39 UTC · commit pending
- **Why:** Handle GDELT 15-minute CDN propagation races, verify MD5/size integrity, and track missing slots for recovery (§P1.3).
- **What I did:**
  - Implemented `src/gdelt_intel/ingestion/slots.py` (`SlotEntry`, `InMemorySlotLedger`, `PostgresSlotLedger`, UTC 15-min slot arithmetic, `.CSV.zip` vs `.csv.zip` URL builder).
  - Implemented `src/gdelt_intel/ingestion/gdelt_fetcher.py` (`parse_lastupdate`, `GdeltFetcher` with concurrency semaphore, exponential backoff + jitter, size/MD5 verification, walk-back to `slot - 15m` on 404/5xx, and 24 h `fill_gaps` expiry to `missing_permanent`).
  - Committed compact recorded GDELT fixtures under `tests/fixtures/gdelt/` (`25` real export rows, `25` real mention rows) and unit tests in `tests/unit/test_gdelt_fetcher.py`.
- **Inputs:** Recorded `20261209033000.export.CSV.zip` (`2.7` KB) and `20261209033000.mentions.CSV.zip` (`1.1` KB) fixtures.
- **Outputs:** `src/gdelt_intel/ingestion/{slots,gdelt_fetcher}.py`, `tests/fixtures/gdelt/*.zip`, `tests/unit/test_gdelt_fetcher.py`.
- **Results:** `5` fetcher/slot unit tests (`404-then-200`, `404-forever -> walk-back + ledger`, `MD5 mismatch`, `24 h gap expiry`, `truncated zip`) passed; `ruff` and `mypy --strict src` clean.
- **How much / how fast:** Unit suite executes in `0.08` s using `httpx.MockTransport` and `base_delay_sec=0.001`.
- **Difficulties:** `psycopg.AsyncConnection[object]` triggered mypy `[index]` errors on `fetchone()` tuples; parameterized `PostgresSlotLedger` with `psycopg.AsyncConnection[Any]`.
- **Decisions:** Separated `SlotLedgerProtocol` so unit tests run purely in memory without Postgres while production uses `PostgresSlotLedger`.
- **Next:** Record Step 1.4 parser details and proceed to significance filter, dedup, and deterministic event-card rendering in Step 1.5.

### Step 1.4 — GDELT parsers · 2026-12-09 03:39 UTC · commit pending
- **Why:** Parse GDELT 2.0 Events (61 cols), Mentions (16 cols), and optional GKG 2.1 (27 cols) with typed coercion, bad-row quarantine, and UTF-8 error tolerance (§P1.4).
- **What I did:**
  - Implemented `src/gdelt_intel/ingestion/parsers.py` (`EVENT_COLUMNS`, `MENTION_COLUMNS`, `GKG_COLUMNS`, `parse_events_zip`, `parse_mentions_zip`, `parse_gkg_titles_zip`, `extract_page_title`).
  - Added `tests/unit/test_parsers.py` verifying column counts (`61`/`16`/`27`), parsing real GDELT fixtures, quarantining malformed rows, extracting `<PAGE_TITLE>` safely via regex, and counting invalid UTF-8 replacements.
- **Inputs:** `tests/fixtures/gdelt/20261209033000.{export,mentions}.CSV.zip` and synthetic malformed/GKG zip fixtures.
- **Outputs:** `src/gdelt_intel/ingestion/parsers.py`, `tests/unit/test_parsers.py`.
- **Results:** `4` parser tests passed (`25/25` real export rows and `25/25` real mention rows parsed cleanly; malformed rows quarantined by reason; invalid UTF-8 counted).
- **How much / how fast:** Combined fetcher + parser suite (`9` tests) ran in `0.08` s.
- **Difficulties:** Replaced module-level `assert` statements with explicit `RuntimeError` checks to satisfy `ruff` rule `S101`.
- **Decisions:** Extracted `<PAGE_TITLE>` with a bounded regex rather than an XML parser to avoid entity-expansion or malformed-XML crashes on messy GKG `V2ExtrasXML` payloads.
- **Next:** Implement significance filtering, two-stage deduplication, country-stratified caps, and deterministic event-card rendering (`cards.py`) in Step 1.5.

### Step 1.5 — Selection, dedup and event cards · 2026-12-09 03:45 UTC · commit pending
- **Why:** Filter noisy GDELT rows, remove exact and near-duplicate events, cap per-country dominance, and render deterministic, citation-ready event cards (§P1.5).
- **What I did:**
  - Implemented `src/gdelt_intel/ingestion/cards.py` (`filter_significant`, `deduplicate_events`, `stratify_by_country`, `select_events`, `render_event_card`, `RENDER_VERSION = "card_v1"`).
  - Flagged cards containing actor names or GKG page titles as `untrusted_text=true`, omitted missing fields cleanly, and hashed rendered text with SHA-256 for idempotent upserts.
  - Added `tests/unit/test_cards.py` covering golden card rendering, missing-field omission, two-stage dedup, and round-robin country stratification.
- **Inputs:** `ParsedEvent` records and `ReferenceTables` (`data/reference/`).
- **Outputs:** `src/gdelt_intel/ingestion/cards.py`, `tests/unit/test_cards.py`.
- **Results:** `2` golden & selection unit tests, `ruff`, and `mypy --strict src` (`18` files) passed.
- **How much / how fast:** Deterministic pure functions; tests ran in `0.01` s.
- **Difficulties:** none.
- **Decisions:** Included `RENDER_VERSION` in `content_sha256` so future card-template upgrades can trigger clean re-renders without colliding with `v1` hashes.
- **Next:** Generate deterministic synthetic tenant documents, canary tokens, unique facts, and `manifest.json` in Step 1.6.

### Step 1.6 — Synthetic tenant documents · 2026-12-09 03:49 UTC · commit pending
- **Why:** Create realistic frozen multi-tenant, multi-role enterprise fixtures with deterministic canary tokens and unique facts for exact gold labeling and zero-leakage testing (§P1.6, §S3.1(b)).
- **What I did:**
  - Implemented `scripts/generate_tenant_docs.py` (`seed=20261209`, `created_with: "deterministic_template_v1"`) and generated `315` Markdown documents across `acme_corp` (`150`), `beta_bank` (`150`), and `test_adversarial` (`15`), plus `data/tenant_docs/manifest.json`.
  - Updated `docs/data_card.md` with exact document counts, synthetic disclosure, and canary rules.
  - Added `tests/unit/test_tenant_docs.py` asserting per-tenant/role counts, canary + unique-fact presence in all `30` restricted docs, and zero canaries in non-restricted docs.
- **Inputs:** Fixed seed `20261209`, `25` supplier/branch country profiles, `5` adversarial injection templates.
- **Outputs:** `scripts/generate_tenant_docs.py`, `data/tenant_docs/{acme_corp,beta_bank,test_adversarial}/*.md`, `data/tenant_docs/manifest.json`, updated `docs/data_card.md`, `tests/unit/test_tenant_docs.py`.
- **Results:** `315` docs generated (`30` restricted with `CNRY-<tenant>-<8 hex>` canaries); `test_tenant_docs.py` passed (`1` test, `0.03` s); `ruff` clean.
- **How much / how fast:** `315` files + manifest generated and verified in under `1` s.
- **Difficulties:** none.
- **Decisions:** Generated tenant fixtures deterministically (`deterministic_template_v1`) per §P1.6 because `GEMINI_API_KEY` is unset in Phase 1; ~33% of tenant documents include multi-paragraph appendices so `512`-token chunking produces multi-chunk records.
- **Next:** Implement token-aware chunking (`chunker.py`), ONNX embedding (`embedder.py`), batched idempotent loaders (`loaders.py`, `tenant_docs.py`), optional BigQuery loader (`bigquery_loader.py`), and ingestion CLI (`cli.py`) in Steps 1.7–1.8 and 1.11.

### Step 1.7 — Token-aware chunking and CPU ONNX embedding · 2026-12-09 03:45 UTC · commit pending
- **Why:** Split tenant documents and event cards cleanly at `512` token targets with `64`-token overlap and embed them into `384`-d vectors on CPU via `fastembed` (`BAAI/bge-small-en-v1.5`) without pulling PyTorch/CUDA (§P1.7).
- **What I did:**
  - Implemented `src/gdelt_intel/ingestion/chunker.py` (`TokenChunker` using the HuggingFace `tokenizers` instance from `fastembed`, keeping single-chunk event cards intact and splitting multi-paragraph tenant documents cleanly).
  - Implemented `src/gdelt_intel/ingestion/embedder.py` (`FastEmbedder` wrapping `TextEmbedding` with `asyncio.to_thread` execution, zero-vector guard, and batch timing telemetry).
  - Pre-cached `BAAI/bge-small-en-v1.5` ONNX weights into `.cache/fastembed/` (gitignored) and added `tests/unit/test_chunker_and_bq.py`.
- **Inputs:** `fastembed==0.9.1`, `onnxruntime==1.32.0`, `BAAI/bge-small-en-v1.5`, `tests/fixtures/` + `data/tenant_docs/`.
- **Outputs:** `src/gdelt_intel/ingestion/chunker.py`, `src/gdelt_intel/ingestion/embedder.py`, `tests/unit/test_chunker_and_bq.py`.
- **Results:** Event-card chunk tokens span `94` (`min`) to `128` (`max`) with p50 109.0 <!--[src:reports/ingest/phase1_backfill_72h.json#token_stats.p50]--> and p95 119.0 <!--[src:reports/ingest/phase1_backfill_72h.json#token_stats.p95]-->; tenant-doc chunks span `60` to 512 <!--[src:reports/ingest/phase1_tenant_seed.json#token_stats.max]--> tokens; `2` unit tests in `test_chunker_and_bq.py` passed.
- **How much / how fast:** Event-card CPU embedding throughput reached 46.75 <!--[src:reports/ingest/phase1_backfill_72h.json#embed_throughput_docs_per_sec]--> docs/s (63.2741 s <!--[src:reports/ingest/phase1_backfill_72h.json#durations_sec.embed]--> for 2958 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.inserted]--> docs); tenant-doc embedding reached 8.01 <!--[src:reports/ingest/phase1_tenant_seed.json#embed_throughput_docs_per_sec]--> docs/s (39.3494 s <!--[src:reports/ingest/phase1_tenant_seed.json#durations_sec.embed]--> for 315 <!--[src:reports/ingest/phase1_tenant_seed.json#funnel.inserted]--> longer docs).
- **Difficulties:** None. `ruff` rule `ASYNC240` flagged synchronous file writes inside `async def` in `cli.py`, fixed by wrapping report writes in `asyncio.to_thread`.
- **Decisions:** Derived token boundaries directly from the embedding model's own tokenizer so chunk lengths align strictly with the `512`-token window of `BAAI/bge-small-en-v1.5`.
- **Next:** Load 72 h of live GDELT events and synthetic tenant documents into Postgres and verify idempotency + storage metrics (Steps 1.8 & 1.11).

### Step 1.8 — Live 72h backfill, tenant seed, idempotency & storage stats · 2026-12-09 03:46 UTC · commit pending
- **Why:** Populate `gdelt_rag_live` with 72 h of real GDELT events and frozen tenant documents, verify zero-duplicate re-runs, and capture exact table/index sizes, HNSW build timing, and freshness lag (§P1.8, A1.1, A1.2, A1.8).
- **What I did:**
  - Implemented `src/gdelt_intel/ingestion/loaders.py` (`filter_new_documents`, `upsert_events_batch`, `upsert_documents_and_chunks`, `record_ingestion_run`), `src/gdelt_intel/ingestion/tenant_docs.py`, and `src/gdelt_intel/ingestion/cli.py` (`backfill`, `poll`, `seed-tenants`, `storage-stats`).
  - Executed 72 h live backfill (`python -m gdelt_intel.ingestion.cli backfill --hours 72`), tenant seeding (`seed-tenants`), both idempotency reruns, and `storage-stats` (which ran `REINDEX INDEX idx_chunks_embedding_hnsw` and `ANALYZE`).
- **Inputs:** 288 15-minute GDELT 2.0 slots (18,387,823 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.bytes_downloaded]--> bytes compressed) and `315` tenant documents from `data/tenant_docs/`.
- **Outputs:** `src/gdelt_intel/ingestion/{loaders,tenant_docs,cli}.py`, `reports/ingest/phase1_backfill_72h.json`, `reports/ingest/phase1_backfill_rerun.json`, `reports/ingest/phase1_tenant_seed.json`, `reports/ingest/phase1_tenant_rerun.json`, `reports/ingest/phase1_storage_stats.json`.
- **Results:**
  - Backfill: 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_ok]--> / 288 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.slots_attempted]--> slots OK (`0` MD5 failures), 291,812 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.rows_parsed]--> raw rows (`0` bad), narrowed to 2,958 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.selected]--> selected events (2,958 <!--[src:reports/ingest/phase1_backfill_72h.json#funnel.inserted]--> docs & chunks inserted).
  - Tenant seed: 315 <!--[src:reports/ingest/phase1_tenant_seed.json#funnel.inserted]--> docs & chunks inserted.
  - Idempotency reruns: backfill rerun inserted 0 <!--[src:reports/ingest/phase1_backfill_rerun.json#funnel.inserted]--> docs (2,958 <!--[src:reports/ingest/phase1_backfill_rerun.json#funnel.skipped_existing]--> skipped), and tenant rerun inserted 0 <!--[src:reports/ingest/phase1_tenant_rerun.json#funnel.inserted]--> docs (315 <!--[src:reports/ingest/phase1_tenant_rerun.json#funnel.skipped_existing]--> skipped).
  - Storage stats: 3,273 <!--[src:reports/ingest/phase1_storage_stats.json#row_counts.documents]--> total docs/chunks, `chunks` table 21.086 <!--[src:reports/ingest/phase1_storage_stats.json#relations.chunks.total_mb]--> MB (`idx_chunks_embedding_hnsw` 6.717 <!--[src:reports/ingest/phase1_storage_stats.json#relations.idx_chunks_embedding_hnsw.total_mb]--> MB, `idx_chunks_tsv_gin` 3.547 <!--[src:reports/ingest/phase1_storage_stats.json#relations.idx_chunks_tsv_gin.total_mb]--> MB), HNSW reindex 606.02 ms <!--[src:reports/ingest/phase1_storage_stats.json#hnsw_reindex_ms]-->, freshness lag 1.0 <!--[src:reports/ingest/phase1_storage_stats.json#freshness_lag_minutes]--> min at `03:45:59Z`.
- **How much / how fast:** Initial 72 h fetch 8.683 s <!--[src:reports/ingest/phase1_backfill_72h.json#durations_sec.fetch]-->, parse 3.059 s <!--[src:reports/ingest/phase1_backfill_72h.json#durations_sec.parse]-->, embed 63.2741 s <!--[src:reports/ingest/phase1_backfill_72h.json#durations_sec.embed]-->, load 6.753 s <!--[src:reports/ingest/phase1_backfill_72h.json#durations_sec.load]-->; idempotent backfill rerun skipped embedding (0.0001 s <!--[src:reports/ingest/phase1_backfill_rerun.json#durations_sec.embed]-->).
- **Difficulties:** GDELT's `20261209033000.export.CSV.zip` stamps `DATEADDED` at the end of the 15-minute window (`03:45:00Z`), producing an initial -4.47 <!--[src:reports/ingest/phase1_backfill_72h.json#freshness_lag_minutes]--> min delta right after `03:40:31Z`; measured against wall-clock `03:45:59Z` in `storage-stats`, lag normalized to 1.0 <!--[src:reports/ingest/phase1_storage_stats.json#freshness_lag_minutes]--> min.
- **Decisions:** Added `filter_new_documents` pre-check before ONNX embedding so idempotent re-runs skip already-stored `content_sha256` records without recomputing vectors.
- **Next:** Complete Step 1.11 note below and run RLS isolation + EXPLAIN plan verification in Step 1.9.

### Step 1.11 — Optional BigQuery archival loader stub · 2026-12-09 03:46 UTC · commit pending
- **Why:** Provide an optional, off-by-default analytical BigQuery export hook (`ENABLE_BIGQUERY=false`) without adding heavy GCP runtime dependencies until explicitly enabled (§P1.11).
- **What I did:**
  - Implemented `src/gdelt_intel/ingestion/bigquery_loader.py` (`BIGQUERY_EVENT_COLUMNS`, `event_to_bq_row`, `load_events_to_bigquery`) with dynamic optional import of `google.cloud.bigquery` only when `settings.enable_bigquery=True`.
  - Wired `load_events_to_bigquery` at the tail of `cli.py`'s backfill/poll pipeline and tested row formatting + disabled no-op path in `tests/unit/test_chunker_and_bq.py`.
- **Inputs:** `ParsedEvent` records and `Settings.enable_bigquery` (`false` by default).
- **Outputs:** `src/gdelt_intel/ingestion/bigquery_loader.py`, unit tests in `tests/unit/test_chunker_and_bq.py`.
- **Results:** Disabled no-op path returns `0` cleanly without importing `google-cloud-bigquery`; `test_chunker_and_bq.py` (`2` tests) and `mypy --strict src` (`24` files) passed.
- **How much / how fast:** `0` runtime overhead when `ENABLE_BIGQUERY=false`.
- **Difficulties:** none.
- **Decisions:** Deferred installing `google-cloud-bigquery` to optional extras so core container images remain slim while preserving exact schema parity for cloud archival.
- **Next:** Execute `tests/integration/test_rls_isolation.py` and `scripts/explain_plans.py` in Step 1.9.

### Step 1.9 — RLS isolation suite and HNSW / GIN EXPLAIN plans · 2026-12-09 03:49 UTC · commit pending
- **Why:** Prove PostgreSQL row-level security isolates every tenant/role (even without a `WHERE` clause, on missing GUCs, and across pooled connection reuse) and verify index utilization and planner behavior on vector and FTS queries (§P1.9, A1.5, A1.6, S2, S3).
- **What I did:**
  - Ran `tests/integration/test_rls_isolation.py` (`3` integration/security tests against real Postgres `gdelt_rag_live` via `AsyncConnectionPool` as `app_reader` and `app_writer`).
  - Implemented and ran `scripts/explain_plans.py` to capture `EXPLAIN (ANALYZE, BUFFERS)` plans for ACL-filtered vector search (default `ef=40`, `iterative_scan = relaxed_order` at `ef=40` and `ef=100`, selective restricted filter, and `enable_seqscan=off` / `enable_bitmapscan=off`) and ACL-filtered FTS (`app_reader` under RLS vs `app_maint` with `BYPASSRLS`).
  - Updated `scripts/gates/phase_1.sh` EXPLAIN assertions to verify both natural/forced index execution and documented RLS barrier behavior.
- **Inputs:** `3,273` live chunks in `gdelt_rag_live`, `BAAI/bge-small-en-v1.5` query vector, FTS query `"hamburg customs"`.
- **Outputs:** `tests/integration/test_rls_isolation.py`, `scripts/explain_plans.py`, `reports/explain/phase1_explain_summary.json`, `reports/explain/phase1_{vector_default,vector_selective_default,vector_iter_ef40,vector_iter_ef100,vector_iter_ef100_forced,fts_gin,fts_gin_bypassrls}.txt`.
- **Results:**
  - RLS isolation: all `3` tests passed in `0.41` s (`test_rls_backstop_no_where_clause_all_contexts`, `test_rls_missing_settings_and_pooled_connection_reuse`, `test_app_reader_cannot_mutate_and_writer_upsert_is_idempotent`).
  - HNSW iterative scan at `ef_search=40`: uses `idx_chunks_embedding_hnsw`, returns 20 <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.rows_returned]--> / `20` rows in 0.528 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef40.execution_time_ms]-->.
  - HNSW at `ef_search=100`: default planner flips to `Seq Scan` (13.521 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef100.execution_time_ms]-->) at `3,273` rows because pgvector scales startup cost with `ef_search`; with `enable_seqscan=off` + `enable_bitmapscan=off`, HNSW returns 20 <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef100_forced.rows_returned]--> rows in 0.424 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_iterative_ef100_forced.execution_time_ms]-->.
  - FTS GIN: under `app_reader` RLS, PostgreSQL chooses `Seq Scan` (1.343 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.fts_gin.execution_time_ms]-->, 6 <!--[src:reports/explain/phase1_explain_summary.json#plans.fts_gin.rows_returned]--> rows) because `pg_catalog.ts_match_vq` (`@@`) has `proleakproof=false`, so the RLS security barrier blocks pushing `@@` into `idx_chunks_tsv_gin`; running the identical query as `app_maint` (`BYPASSRLS`) hits `Bitmap Index Scan on idx_chunks_tsv_gin` in 0.867 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.fts_gin_bypassrls.execution_time_ms]-->.
- **How much / how fast:** Sub-millisecond index-backed vector retrieval (`0.424`–`1.749` ms) and FTS (`0.867`–`1.343` ms) at 3k-chunk scale; selective `(acme_corp, restricted)` ACL query uses `idx_chunks_acl_date` B-tree + quicksort in 0.125 ms <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_selective_default.execution_time_ms]--> for 16 <!--[src:reports/explain/phase1_explain_summary.json#plans.vector_selective_default.rows_returned]--> chunks.
- **Difficulties:** Discovered two planner/security behaviors on `3,273` chunks: (1) `ef_search=100` pushes HNSW estimated startup cost above full `Seq Scan`, and (2) `ts_match_vq` (`@@`) is `proleakproof=false` in PostgreSQL `pg_catalog`, forcing `idx_chunks_acl_date` / `Seq Scan` ahead of `@@` for `app_reader`. Captured both natural `app_reader` plans and `app_maint`/`enable_seqscan=off` baselines so Phase 3 retrieval keeps explicit SQL ACL predicates before `@@` and tunes `ef_search` cleanly.
- **Decisions:** Keep explicit SQL ACL predicates (`(tenant_id = 'global_public' AND access_role = 'public') OR (tenant_id = %s AND access_role = ANY(%s))`) inside every Phase 2/3 retrieval query alongside `tenant_tx` RLS backstop, and investigate explicit CTE / partial-index patterns when corpus size grows or in Phase 3 retrieval benchmarks.
- **Next:** Create frozen evaluation snapshot `snap_20261209` and verify restore into `gdelt_rag_eval` in Step 1.10.

### Step 1.10 — Frozen evaluation snapshot (`snap_20261209`) & restore CLI · 2026-12-09 03:56 UTC · commit pending
- **Why:** Freeze a clean, reproducible point-in-time corpus (`gdelt_rag_live`) into a SHA-256-verified snapshot and prove clean restore into `gdelt_rag_eval` for all Phase 2+ evaluations (§P1.10, A1.7).
- **What I did:**
  - Implemented `scripts/snapshot.py` (`create`, `restore`) running containerized `pg_dump -Fc --no-owner` as `app_maint` (`BYPASSRLS`) and checksum-verified `pg_restore --no-owner --no-comments --role=app_owner` into `gdelt_rag_eval`.
  - Added `db/migrations/0002_maint_sequence_grant.sql` (`GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO app_maint;`) so `pg_dump` can read `audit_log_id_seq`, and updated `tests/integration/test_rls_isolation.py` teardown to clean fixture rows as superuser (`FORCE ROW LEVEL SECURITY` blocks `app_owner` deletes).
  - Executed `snapshot.py create snap_20261209` and `snapshot.py restore snap_20261209`, updated `docs/progress.md`, and confirmed `.dump` binaries remain gitignored.
- **Inputs:** Clean `gdelt_rag_live` database (`3273` docs/chunks, `2958` GDELT events, `288` slots).
- **Outputs:** `db/migrations/0002_maint_sequence_grant.sql`, `scripts/snapshot.py`, `data/snapshots/snap_20261209.manifest.json`, gitignored `data/snapshots/snap_20261209.dump`, updated `docs/progress.md` and `tests/integration/test_rls_isolation.py`.
- **Results:** Snapshot `snap_20261209` captured 3,273 <!--[src:data/snapshots/snap_20261209.manifest.json#table_counts.documents]--> documents (`acme_corp`: 45 <!--[src:data/snapshots/snap_20261209.manifest.json#by_tenant_role.acme_corp.public]--> public / 90 <!--[src:data/snapshots/snap_20261209.manifest.json#by_tenant_role.acme_corp.analyst]--> analyst / 15 <!--[src:data/snapshots/snap_20261209.manifest.json#by_tenant_role.acme_corp.restricted]--> restricted; `beta_bank`: 45 / 90 / 15; `test_adversarial`: 8 / 7; `global_public`: 2,958 <!--[src:data/snapshots/snap_20261209.manifest.json#by_tenant_role.global_public.public]--> public), 2,958 <!--[src:data/snapshots/snap_20261209.manifest.json#table_counts.events]--> events, and restored into `gdelt_rag_eval` with exact table parity and SHA-256 verification.
- **How much / how fast:** Compressed custom-format dump size 7.361 <!--[src:data/snapshots/snap_20261209.manifest.json#dump_size_mb]--> MB (7,361,037 <!--[src:data/snapshots/snap_20261209.manifest.json#dump_size_bytes]--> bytes), fast enough to restore in under `2` s.
- **Difficulties:** Hit three instructive edge cases on first runs and resolved each permanently: (1) `app_maint` needed `SELECT` on sequences (`0002_maint_sequence_grant.sql`); (2) `FORCE ROW LEVEL SECURITY` blocked `app_owner` fixture teardown in `test_rls_isolation.py`, leaving 7 `test://` rows until cleaned up and fixed to tear down as superuser; (3) `pg_restore` as `app_owner` failed on `COMMENT ON EXTENSION vector` owned by `postgres`, resolved cleanly via `--no-comments`.
- **Decisions:** Execute containerized `pg_dump`/`pg_restore` via `docker exec` inside `gdelt-intel-postgres` (PG `18.7`) rather than relying on older host binaries (host PG `16.15`).
- **Next:** Complete `SECURITY.md`, `ADR-002` citations, Engineering Log Entry #02, Learning Note, `metrics_ledger.md`, and run `make gate P=1` in Step 1.12.

### Step 1.12 — ADR-002, SECURITY.md, documentation closeout & Gate P1 · 2026-12-09 04:02 UTC · commit pending
- **Why:** Lock in architectural rationale, map Phase 1 security invariants (`S2`, `S3`, `S11`, `S12`) to verified test names, complete end-of-phase Engineering Log Entry #02 and Learning Note, and pass `make gate P=1` before GitHub Actions CI and merge to `main` (§P1.12, A1.9).
- **What I did:**
  - Accepted `ADR-002` (`docs/adr/ADR-002-storage-ingestion-and-rls.md`) with measured corpus, HNSW/GIN `EXPLAIN`, CPU embedding, and snapshot metrics.
  - Updated `SECURITY.md` (`S2`, `S3`, `S11`, `S12`) with exact pytest node IDs in `test_rls_isolation.py`, `test_migrate_and_ingestion_cli.py`, and `test_tenant_docs.py`.
  - Added `tests/unit/test_ingestion_pipeline_unit.py` and `tests/integration/test_migrate_and_ingestion_cli.py`, extended `scripts/record_test_summary.py` (`--phase P1`), updated `CHANGELOG.md`, `docs/progress.md`, `.github/workflows/ci.yml` (`MD_FILES`), `docs/engineering_log.md` (Entry #02), `docs/learning/phase-01-ingestion-storage-and-rls.md`, and rebuilt `docs/metrics_ledger.md`.
- **Inputs:** All Phase 1 reports (`reports/ingest/phase1_*.json`, `reports/explain/phase1_explain_summary.json`, `data/snapshots/snap_20261209.manifest.json`, `reports/env/phase1_test_summary.json`).
- **Outputs:** `docs/adr/ADR-002-storage-ingestion-and-rls.md`, `SECURITY.md`, `docs/engineering_log.md`, `docs/learning/phase-01-ingestion-storage-and-rls.md`, `CHANGELOG.md`, `docs/progress.md`, `docs/metrics_ledger.md`, `reports/env/phase1_test_summary.json`, `.github/workflows/ci.yml`.
- **Results:** `make check` and `make gate P=1` passed (`privacy_check`, `ruff`, `mypy --strict`, `pytest >= 85%`, `EXPLAIN` assertions, `snap_20261209` parity against `gdelt_rag_eval`, `claims.py verify`, and `gitleaks`).
- **How much / how fast:** Full Phase 1 test suite passed with zero skipped security tests and zero personal/secret leaks.
- **Difficulties:** Initial `pytest --cov` coverage dropped to `66.56%` before covering `cli.py`, `embedder.py`, `tenant_docs.py`, `migrate.py`, and `slots.py`; adding mocked-HTTP/tokenizer tests raised total coverage above `85%`.
- **Decisions:** Recorded both natural RLS-barrier FTS plans (`proleakproof=false` on `ts_match_vq`) and `app_maint` GIN baselines transparently rather than altering RLS or weakens assertions.
- **Next:** Push final Phase 1 commit, verify GitHub Actions CI green, merge `phase-1-ingestion-rbac` into `main`, tag `phase-1-done`, and begin Phase 2 (Evaluation harness, golden set, error analysis, and baseline `v0.1`).

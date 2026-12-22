# Rollback Runbook — `gdelt-intel-rag`

## 1. Zero-Downtime Embedding Model Rollback (`v2` -> `v1`)

1. Set `EMBEDDING_INDEX_VERSION=v1` in runtime configuration (`.env` or Cloud Run env vars; `src/gdelt_intel/mcp_server/app.py` switches immediately from `embedding_v2` / `BAAI/bge-base-en-v1.5` back to `embedding` / `BAAI/bge-small-en-v1.5`).
2. Bump Redis cache epochs across active tenants (or flush `sc:v1:*`) if prompt/model behavior affects cached payloads.
3. Restart API & MCP services and verify `POST /query` retrieves cleanly against `idx_chunks_embedding_hnsw`.

> **Rule (`ADR-008`):** Never drop `chunks.embedding` or `idx_chunks_embedding_hnsw` until after shadow verification AND soak period complete; retaining `v1` columns guarantees instantaneous flag rollback.

## 2. Application Code / Container Release Rollback

1. **Instant Cloud Run Traffic Rollback (Zero-Downtime Revision Shift):**
   ```bash
   gcloud run revisions list --service=gdelt-intel-api --region=us-central1
   gcloud run services update-traffic gdelt-intel-api \
     --region=us-central1 \
     --to-revisions=<PREVIOUS_HEALTHY_REVISION>=100
   ```
   (Repeat for `gdelt-intel-mcp` if the MCP server tool contract changed.)
2. **Git Release Tag Reference:** Identify last healthy release tag (`git tag --list 'phase-*'` — e.g., `phase-7-done` / `phase-8-done`).
3. Flush semantic cache partitions in Redis (`sc:v1:*`) if schema or `Answer` format changed between versions.
4. Run smoke checks (`scripts/cloud_smoke.py --api-url <API_URL>`, `/health`, `/whoami`, one `/query`, `scripts/verify_audit_chain.py`).

## 3. Schema Migration Rollback Caution

- All Phase 1–7 SQL migrations (`0001`–`0008`) are **additive and forward-compatible** (`ADD COLUMN IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`). Prefer rolling application code backward first rather than destructive `DROP COLUMN` operations while old containers are still serving.

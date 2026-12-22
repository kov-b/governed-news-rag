-- Phase 3 Arm B contextual chunk headers, contextual embeddings, and contextual FTS (§P3.4).
-- Executed by gdelt_intel.db.migrate as app_owner.

ALTER TABLE chunks
    ADD COLUMN IF NOT EXISTS ctx_header TEXT NOT NULL DEFAULT '';

ALTER TABLE chunks
    ADD COLUMN IF NOT EXISTS embedding_ctx vector(384);

ALTER TABLE chunks
    ADD COLUMN IF NOT EXISTS tsv_ctx tsvector GENERATED ALWAYS AS (
        to_tsvector(
            'english',
            coalesce(ctx_header, '') || ' ' || coalesce(title, '') || ' ' || text
        )
    ) STORED;

CREATE INDEX IF NOT EXISTS idx_chunks_tsv_ctx_gin
    ON chunks USING gin (tsv_ctx);

CREATE INDEX IF NOT EXISTS idx_chunks_embedding_ctx_hnsw
    ON chunks USING hnsw (embedding_ctx vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

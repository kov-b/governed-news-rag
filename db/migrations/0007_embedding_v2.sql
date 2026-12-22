-- Phase 7 embedding-model migration v2 schema & partial HNSW index (§P7.6).
-- Executed by gdelt_intel.db.migrate as app_owner.

ALTER TABLE chunks
    ADD COLUMN IF NOT EXISTS embedding_v2 vector(768);

ALTER TABLE chunks
    ADD COLUMN IF NOT EXISTS embed_model_v2 TEXT;

CREATE INDEX IF NOT EXISTS idx_chunks_embedding_v2_hnsw
    ON chunks USING hnsw (embedding_v2 vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE embedding_v2 IS NOT NULL;

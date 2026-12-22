-- Phase Z5.4: Event clusters, provenance/L1 training eligibility metadata, and halfvec(384) index.

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS cluster_id TEXT,
    ADD COLUMN IF NOT EXISTS source_licence TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS writer_model TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS training_eligible BOOLEAN NOT NULL DEFAULT true;

ALTER TABLE events
    ADD COLUMN IF NOT EXISTS cluster_id TEXT;

ALTER TABLE chunks
    ADD COLUMN IF NOT EXISTS embedding_half halfvec(384);

UPDATE chunks
SET embedding_half = embedding::halfvec(384)
WHERE embedding_half IS NULL AND embedding IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_documents_cluster_id
    ON documents (cluster_id)
    WHERE cluster_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_events_cluster_id
    ON events (cluster_id)
    WHERE cluster_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_chunks_embedding_half_hnsw
    ON chunks USING hnsw (embedding_half halfvec_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE deleted_at IS NULL AND embedding_half IS NOT NULL;

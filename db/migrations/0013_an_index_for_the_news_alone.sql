-- One vector index over everybody's passages lost some of them (docs/SCALING.md): it looks at the nearest
-- neighbours first and only then at whose they are. A search now asks for one's own files and for the news
-- one after the other (retrieval/dense.py). Own files are compared one by one, so only the news needs this.

CREATE INDEX IF NOT EXISTS idx_chunks_news_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64)
    WHERE tenant_id = 'global_public' AND access_role = 'public' AND deleted_at IS NULL;

DROP INDEX IF EXISTS idx_chunks_embedding_hnsw;

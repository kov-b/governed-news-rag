-- The words of the news in an index of their own, as with their vectors (0013): a search by words then needs
-- only this one, and reads nothing of 500 other companies. The index over everything stays for record numbers.

CREATE INDEX IF NOT EXISTS idx_chunks_news_words
    ON chunks USING gin (tsv)
    WHERE tenant_id = 'global_public' AND access_role = 'public' AND deleted_at IS NULL;

-- Phase 1 initial schema, indexes, least-privilege grants, and RLS backstop (§S3.3, §P1.2).
-- Executed by gdelt_intel.db.migrate as app_owner.

CREATE TABLE IF NOT EXISTS tenants (
    tenant_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    cache_epoch BIGINT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO tenants (tenant_id, display_name, cache_epoch)
VALUES
    ('global_public', 'Global Public GDELT Feed', 1),
    ('acme_corp', 'Acme Corp Manufacturing', 1),
    ('beta_bank', 'Beta Bank Financial', 1),
    ('test_adversarial', 'Adversarial Security Fixtures', 1)
ON CONFLICT (tenant_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS documents (
    doc_id UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    access_role TEXT NOT NULL CHECK (access_role IN ('public', 'analyst', 'restricted')),
    source_type TEXT NOT NULL CHECK (source_type IN ('gdelt_event', 'tenant_doc')),
    source_uri TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    event_date DATE,
    country_iso2 CHAR(2),
    content_sha256 CHAR(64) NOT NULL,
    untrusted_text BOOLEAN NOT NULL DEFAULT false,
    is_adversarial BOOLEAN NOT NULL DEFAULT false,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    UNIQUE (tenant_id, content_sha256)
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id UUID PRIMARY KEY,
    doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    access_role TEXT NOT NULL CHECK (access_role IN ('public', 'analyst', 'restricted')),
    event_date DATE,
    country_iso2 CHAR(2),
    source_type TEXT NOT NULL CHECK (source_type IN ('gdelt_event', 'tenant_doc')),
    title TEXT NOT NULL DEFAULT '',
    chunk_index INT NOT NULL CHECK (chunk_index >= 0),
    text TEXT NOT NULL,
    token_count INT NOT NULL CHECK (token_count >= 0),
    embedding vector(384) NOT NULL,
    embed_model TEXT NOT NULL,
    embed_version TEXT NOT NULL DEFAULT 'v1',
    tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(title, '') || ' ' || text)
    ) STORED,
    deleted_at TIMESTAMPTZ,
    UNIQUE (doc_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS events (
    event_id BIGINT PRIMARY KEY,
    event_date DATE NOT NULL,
    date_added TIMESTAMPTZ NOT NULL,
    actor1_code TEXT,
    actor1_name TEXT,
    actor1_country_iso2 CHAR(2),
    actor2_code TEXT,
    actor2_name TEXT,
    actor2_country_iso2 CHAR(2),
    is_root_event BOOLEAN NOT NULL DEFAULT false,
    event_code TEXT NOT NULL,
    base_code TEXT NOT NULL,
    root_code TEXT NOT NULL,
    quad_class SMALLINT NOT NULL CHECK (quad_class BETWEEN 1 AND 4),
    goldstein DOUBLE PRECISION,
    avg_tone DOUBLE PRECISION,
    num_mentions INT NOT NULL DEFAULT 0,
    num_sources INT NOT NULL DEFAULT 0,
    num_articles INT NOT NULL DEFAULT 0,
    action_country_iso2 CHAR(2),
    action_geo_name TEXT,
    action_lat DOUBLE PRECISION,
    action_lon DOUBLE PRECISION,
    source_url TEXT NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ingestion_slots (
    slot_ts TIMESTAMPTZ PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('ok', 'missing_retry', 'missing_permanent')),
    attempts INT NOT NULL DEFAULT 1,
    bytes BIGINT NOT NULL DEFAULT 0,
    md5_ok BOOLEAN NOT NULL DEFAULT false,
    rows INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL,
    funnel_json JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    access_role TEXT NOT NULL CHECK (access_role IN ('public', 'analyst', 'restricted')),
    owner_user_hash TEXT NOT NULL,
    payload JSONB NOT NULL,
    sha256 CHAR(64) NOT NULL,
    size_bytes INT NOT NULL CHECK (size_bytes >= 0),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL DEFAULT now(),
    trace_id TEXT NOT NULL DEFAULT '-',
    tenant_id TEXT NOT NULL,
    role TEXT NOT NULL,
    user_hash TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    tool TEXT,
    args_sha256 CHAR(64),
    decision TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0,
    result_bytes INT NOT NULL DEFAULT 0,
    prev_hash CHAR(64),
    row_hash CHAR(64)
);

-- Indexes (§S3.3)
CREATE INDEX IF NOT EXISTS idx_documents_acl_date
    ON documents (tenant_id, access_role, event_date)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_chunks_acl_date
    ON chunks (tenant_id, access_role, event_date);

CREATE INDEX IF NOT EXISTS idx_chunks_doc_id
    ON chunks (doc_id);

CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_chunks_tsv_gin
    ON chunks USING gin (tsv);

CREATE INDEX IF NOT EXISTS idx_events_date
    ON events (event_date);

CREATE INDEX IF NOT EXISTS idx_events_country_date
    ON events (action_country_iso2, event_date);

CREATE INDEX IF NOT EXISTS idx_events_root_date
    ON events (root_code, event_date);

CREATE INDEX IF NOT EXISTS idx_artifacts_expires
    ON artifacts (expires_at);

-- Least-privilege grants
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;

GRANT SELECT ON tenants, documents, chunks, events, artifacts TO app_reader;
GRANT SELECT ON ingestion_slots, ingestion_runs TO app_reader;

GRANT SELECT, INSERT, UPDATE ON tenants, documents, chunks, events, ingestion_slots, ingestion_runs, artifacts TO app_writer;
GRANT DELETE ON artifacts TO app_writer;
GRANT INSERT ON audit_log TO app_writer;
GRANT USAGE, SELECT ON SEQUENCE audit_log_id_seq TO app_writer;

GRANT SELECT ON audit_log TO app_auditor;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO app_maint;

-- Append-only enforcement on audit_log
REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM app_owner, app_writer, app_reader, app_checkpoint, app_auditor, app_maint;

-- Row-Level Security backstop (§S3.2, S3)
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;

ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks FORCE ROW LEVEL SECURITY;

ALTER TABLE artifacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE artifacts FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS documents_reader_select ON documents;
CREATE POLICY documents_reader_select ON documents
    FOR SELECT TO app_reader
    USING (
        deleted_at IS NULL
        AND (
            (tenant_id = 'global_public' AND access_role = 'public')
            OR (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
                AND access_role = ANY(
                    string_to_array(
                        COALESCE(NULLIF(current_setting('app.allowed_roles', true), ''), ''),
                        ','
                    )
                )
            )
        )
    );

DROP POLICY IF EXISTS chunks_reader_select ON chunks;
CREATE POLICY chunks_reader_select ON chunks
    FOR SELECT TO app_reader
    USING (
        deleted_at IS NULL
        AND (
            (tenant_id = 'global_public' AND access_role = 'public')
            OR (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
                AND access_role = ANY(
                    string_to_array(
                        COALESCE(NULLIF(current_setting('app.allowed_roles', true), ''), ''),
                        ','
                    )
                )
            )
        )
    );

DROP POLICY IF EXISTS artifacts_reader_select ON artifacts;
CREATE POLICY artifacts_reader_select ON artifacts
    FOR SELECT TO app_reader
    USING (
        (tenant_id = 'global_public' AND access_role = 'public')
        OR (
            tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
            AND access_role = ANY(
                string_to_array(
                    COALESCE(NULLIF(current_setting('app.allowed_roles', true), ''), ''),
                    ','
                )
            )
        )
    );

-- Explicit permissive policies for app_writer (ingestion & artifact persistence only; never used by query API)
DROP POLICY IF EXISTS documents_writer_all ON documents;
CREATE POLICY documents_writer_all ON documents
    FOR ALL TO app_writer
    USING (true)
    WITH CHECK (true);

DROP POLICY IF EXISTS chunks_writer_all ON chunks;
CREATE POLICY chunks_writer_all ON chunks
    FOR ALL TO app_writer
    USING (true)
    WITH CHECK (true);

DROP POLICY IF EXISTS artifacts_writer_all ON artifacts;
CREATE POLICY artifacts_writer_all ON artifacts
    FOR ALL TO app_writer
    USING (true)
    WITH CHECK (true);

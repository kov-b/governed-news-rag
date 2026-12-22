-- Phase Z1 security schema: server-issued threads (S14), artifact owner RLS (N17),
-- and non-chained auth_failures table (N15). Executed by gdelt_intel.db.migrate as app_owner.

-- 1. Server-issued thread ownership table (S14)
CREATE TABLE IF NOT EXISTS threads (
    thread_id UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_hash CHAR(64) NOT NULL,
    created_role TEXT NOT NULL CHECK (created_role IN ('public', 'analyst', 'restricted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_threads_owner
    ON threads (tenant_id, user_hash)
    WHERE deleted_at IS NULL;

GRANT SELECT ON threads TO app_reader;
GRANT SELECT, INSERT, UPDATE ON threads TO app_writer;
GRANT SELECT, UPDATE, DELETE ON threads TO app_maint;

ALTER TABLE threads ENABLE ROW LEVEL SECURITY;
ALTER TABLE threads FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS threads_reader_owner ON threads;
CREATE POLICY threads_reader_owner ON threads
    FOR SELECT TO app_reader
    USING (
        deleted_at IS NULL
        AND tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND user_hash = NULLIF(current_setting('app.user_hash', true), '')
    );

DROP POLICY IF EXISTS threads_writer_all ON threads;
CREATE POLICY threads_writer_all ON threads
    FOR ALL TO app_writer
    USING (true)
    WITH CHECK (true);

-- 2. Artifact owner-bound reads + explicit shared flag (N17)
ALTER TABLE artifacts
    ADD COLUMN IF NOT EXISTS shared BOOLEAN NOT NULL DEFAULT false;

DROP POLICY IF EXISTS artifacts_reader_select ON artifacts;
CREATE POLICY artifacts_reader_select ON artifacts
    FOR SELECT TO app_reader
    USING (
        (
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
        AND (
            shared = true
            OR owner_user_hash = NULLIF(current_setting('app.user_hash', true), '')
        )
    );

-- 3. Non-chained authentication/malformed-request failure table (N15)
CREATE TABLE IF NOT EXISTS auth_failures (
    id BIGSERIAL PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL DEFAULT now(),
    source_hash CHAR(64) NOT NULL,
    reason TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_auth_failures_ts
    ON auth_failures (ts);

GRANT INSERT, SELECT ON auth_failures TO app_writer;
GRANT USAGE, SELECT ON SEQUENCE auth_failures_id_seq TO app_writer;
GRANT SELECT ON auth_failures TO app_auditor;
GRANT SELECT, DELETE ON auth_failures TO app_maint;

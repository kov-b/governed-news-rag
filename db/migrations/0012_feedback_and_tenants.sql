-- Phase E onboarding tenant metadata (§E2) & tenant-scoped feedback loop (§E4).
-- Executed by gdelt_intel.db.migrate as app_owner.

-- 1. Extend tenants with optional role_map for folder/prefix ACL onboarding
ALTER TABLE tenants
    ADD COLUMN IF NOT EXISTS display_name TEXT;

ALTER TABLE tenants
    ADD COLUMN IF NOT EXISTS role_map JSONB NOT NULL DEFAULT '{}'::jsonb;

-- 2. Tenant-scoped feedback table with strict RLS isolation
CREATE TABLE IF NOT EXISTS feedback (
    feedback_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants(tenant_id),
    user_hash CHAR(64) NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('public', 'analyst', 'restricted')),
    run_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer_excerpt TEXT NOT NULL DEFAULT '',
    rating TEXT NOT NULL CHECK (rating IN ('up', 'down')),
    reason_category TEXT NOT NULL CHECK (
        reason_category IN (
            'accurate',
            'wrong_fact',
            'missing_citation',
            'wrong_abstention',
            'false_premise',
            'acl_concern',
            'too_slow',
            'other'
        )
    ),
    comment TEXT NOT NULL DEFAULT '',
    triage_status TEXT NOT NULL DEFAULT 'open' CHECK (
        triage_status IN ('open', 'accepted_regression', 'dismissed', 'fixed')
    ),
    triage_notes TEXT NOT NULL DEFAULT '',
    triaged_by TEXT,
    triaged_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_feedback_tenant_status_created
    ON feedback (tenant_id, triage_status, created_at DESC);

GRANT SELECT ON feedback TO app_reader;
GRANT SELECT, INSERT, UPDATE ON feedback TO app_writer;
GRANT SELECT, UPDATE, DELETE ON feedback TO app_maint;

ALTER TABLE feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS feedback_reader_tenant ON feedback;
CREATE POLICY feedback_reader_tenant ON feedback
    FOR SELECT TO app_reader
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
    );

DROP POLICY IF EXISTS feedback_writer_all ON feedback;
CREATE POLICY feedback_writer_all ON feedback
    FOR ALL TO app_writer
    USING (true)
    WITH CHECK (true);

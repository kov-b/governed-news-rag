-- Phase 7 governance lifecycle grants, checkpoint TTL timestamp, and tamper-evident audit hash chain (§P7.1-P7.3).
-- Executed by gdelt_intel.db.migrate as app_owner.

-- Maintenance lifecycle privileges for soft-delete/hard-delete/retention/tenant offboarding scripts.
GRANT DELETE, UPDATE ON documents, chunks, artifacts TO app_maint;
GRANT INSERT, UPDATE, DELETE ON tenants TO app_maint;
GRANT INSERT ON audit_log TO app_maint;
GRANT USAGE, SELECT ON SEQUENCE audit_log_id_seq TO app_maint;
GRANT UPDATE ON tenants TO app_writer;

-- Track checkpoint creation time for retention expiry (§P7.2).
ALTER TABLE checkpoints
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_checkpoints_created_at
    ON checkpoints (created_at);

-- Tamper-evident SHA-256 hash chain over audit_log inserts (§P7.3).
-- Uses PostgreSQL 18 built-in sha256(bytea) so no privileged CREATE EXTENSION is required.
CREATE OR REPLACE FUNCTION audit_log_hash_chain_fn()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
    v_prev CHAR(64);
    v_ts TEXT;
    v_lat TEXT;
    v_payload TEXT;
BEGIN
    PERFORM pg_advisory_xact_lock(71071071);

    SELECT COALESCE(row_hash, repeat('0', 64))
    INTO v_prev
    FROM audit_log
    ORDER BY id DESC
    LIMIT 1;

    IF v_prev IS NULL THEN
        v_prev := repeat('0', 64);
    END IF;

    v_ts := to_char(NEW.ts AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"');
    v_lat := to_char(round(COALESCE(NEW.latency_ms, 0)::numeric, 2), 'FM999999999990.00');

    v_payload := json_build_array(
        NEW.id,
        v_ts,
        COALESCE(NEW.trace_id, '-'),
        NEW.tenant_id,
        NEW.role,
        NEW.user_hash,
        NEW.actor,
        NEW.action,
        COALESCE(NEW.method, ''),
        COALESCE(NEW.tool, ''),
        COALESCE(NEW.args_sha256, ''),
        NEW.decision,
        COALESCE(NEW.reason, ''),
        v_lat,
        COALESCE(NEW.result_bytes, 0),
        COALESCE(NEW.offloaded, false),
        v_prev
    )::text;

    NEW.prev_hash := v_prev;
    NEW.row_hash := encode(sha256(convert_to(v_payload, 'UTF8')), 'hex');
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_log_hash_chain ON audit_log;
CREATE TRIGGER trg_audit_log_hash_chain
    BEFORE INSERT ON audit_log
    FOR EACH ROW
    EXECUTE FUNCTION audit_log_hash_chain_fn();

-- Fix concurrent audit_log hash-chain ID ordering under parallel asyncio MCP inserts (Phase 9).
-- Executed by gdelt_intel.db.migrate as app_owner.

CREATE OR REPLACE FUNCTION audit_log_hash_chain_fn()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
    v_last_id BIGINT;
    v_prev CHAR(64);
    v_ts TEXT;
    v_lat TEXT;
    v_payload TEXT;
BEGIN
    PERFORM pg_advisory_xact_lock(71071071);

    SELECT id, COALESCE(row_hash, repeat('0', 64))
    INTO v_last_id, v_prev
    FROM audit_log
    ORDER BY id DESC
    LIMIT 1;

    IF v_last_id IS NOT NULL AND (NEW.id IS NULL OR NEW.id <= v_last_id) THEN
        NEW.id := v_last_id + 1;
        PERFORM setval(pg_get_serial_sequence('public.audit_log', 'id'), NEW.id, true);
    END IF;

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

-- Phase 4 additive audit columns for MCP method and payload offload telemetry (§P4.7).
-- Executed by gdelt_intel.db.migrate as app_owner.

ALTER TABLE audit_log
    ADD COLUMN IF NOT EXISTS method TEXT NOT NULL DEFAULT '';

ALTER TABLE audit_log
    ADD COLUMN IF NOT EXISTS offloaded BOOLEAN NOT NULL DEFAULT false;

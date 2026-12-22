# Incident Response Runbook — Suspected Cross-Tenant Leak or Security Event

> **Trigger:** Any alert on `gdelt_rbac_denials_total`, unexpected canary pattern detection, audit chain verification failure, or suspected token compromise.

## 1. Immediate Containment (0–5 Minutes)

1. **Engage the emergency kill switch** (disables semantic cache and blocks all `/query`, `/stream`, and MCP `tools/call` executions with HTTP `503` while keeping `/health` and `/admin/*` forensics operational):
   ```bash
   export KILL_SWITCH_DISABLE_CACHE_AND_TOOLS=true
   # Restart API & MCP services with KILL_SWITCH_DISABLE_CACHE_AND_TOOLS=true
   ```
2. **Flush all semantic cache partitions in Redis immediately:**
   ```bash
   redis-cli --scan --pattern "sc:v1:*" | xargs -r redis-cli del
   ```
3. **Bump `tenants.cache_epoch` across affected tenants** so no pre-incident partition keys can ever match even after recovery:
   ```sql
   UPDATE tenants SET cache_epoch = cache_epoch + 1 WHERE tenant_id = '<affected_tenant>';
   ```

## 2. Audit & Forensic Investigation (`app_auditor` Read-Only Role)

1. **Verify tamper-evident SHA-256 `audit_log` integrity:**
   ```bash
   PYTHONPATH=. uv run python scripts/verify_audit_chain.py
   ```
2. **Query `audit_log` directly using `DATABASE_URL_AUDITOR` (`app_auditor`):**
   ```sql
   -- Recent denials, kill-switch trips, admin mutations, or anomalous cross-tenant access:
   SELECT id, ts, trace_id, tenant_id, role, actor, action, method, tool, decision, reason
   FROM audit_log
   WHERE ts >= now() - interval '24 hours'
     AND (decision = 'deny' OR action LIKE 'admin_%' OR tenant_id = '<affected_tenant>')
   ORDER BY id DESC
   LIMIT 200;
   ```
   ```sql
   -- Trace full lineage of a flagged request ID:
   SELECT id, ts, actor, action, tool, args_sha256, decision, reason, prev_hash, row_hash
   FROM audit_log
   WHERE trace_id = '<flagged_trace_id>'
   ORDER BY id ASC;
   ```

## 3. Credential & Data Remediation

1. **Rotate ES256 JWT signing keys** per [key_rotation.md](key_rotation.md), using a shortened overlap window (`<= 5 min`) and bumping `cache_epoch`.
2. **If unauthorized data persisted in artifacts or documents:** call `DELETE /admin/documents/{doc_id}` followed by `hard_delete_documents(...)` as `app_maint`.
3. **Verify zero regressions before lifting containment:**
   - Confirm `verify_audit_chain.py` exits `0` (`intact: true`).
   - Run RBAC security tests (`pytest tests/security/ -q`).
   - Set `KILL_SWITCH_DISABLE_CACHE_AND_TOOLS=false` and monitor `gdelt_rbac_denials_total` and `4xx/5xx` rates.

## 4. Blameless Postmortem Template

- **Incident ID / Date (UTC):**
- **Detection Signal & Time-to-Detect (TTD):**
- **Containment Actions & Time-to-Contain (TTC):**
- **Root Cause (5 Whys):**
- **Blast Radius (Tenants / Rows / Audit Chain State):**
- **Permanent Preventative Guardrail & Test Added:**

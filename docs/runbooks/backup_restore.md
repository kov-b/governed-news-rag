# Backup & Restore Runbook — `gdelt-intel-rag` (`app_maint` / `pgvector:pg18`)

## 1. Recovery Objectives (Measured Drill: `reports/governance/restore_drill_20261213T043809Z.json`)

- **Measured Recovery Time Objective (`RTO`):** 3.472<!--[src:reports/governance/restore_drill_20261213T043809Z.json#rto_sec]--> seconds (`dump_duration_sec =` 1.414<!--[src:reports/governance/restore_drill_20261213T043809Z.json#dump_duration_sec]--> s for 13.933<!--[src:reports/governance/restore_drill_20261213T043809Z.json#dump_size_mb]--> MB archive).
- **Target Recovery Point Objective (`RPO`):**
  - Hourly scheduled `pg_dump` snapshots cap database data loss at `<= 3600 s` (`1 h`) for tenant documents and audit history; GDELT Event Cards can additionally be idempotently re-ingested from the upstream 15-minute slot ledger (`900 s`).

## 2. Backup Procedure (Read-Only `app_maint` Role)

```bash
docker exec -e PGPASSWORD="${APP_MAINT_PASSWORD}" gdelt-intel-postgres \
  pg_dump -U app_maint -d gdelt_rag_live -Fc --no-owner > backup_gdelt_rag_live.dump
shasum -a 256 backup_gdelt_rag_live.dump
```

## 3. Isolated Fresh-Container Restore Procedure

> **CRITICAL:** Never restore directly over an unverified live instance when diagnosing corruption; always restore first into a clean database/container, verify row parity + RLS + audit chain, and then swap traffic.

1. **Boot a clean `pgvector/pgvector:pg18` instance:**
   ```bash
   docker run -d --name gdelt-intel-restore-drill \
     -e POSTGRES_PASSWORD="${POSTGRES_PASSWORD}" -p 5439:5432 pgvector/pgvector:pg18
   ```
2. **Initialize least-privilege roles & extensions (`db/roles.sql`):**
   ```bash
   PGHOST=127.0.0.1 PGPORT=5439 PGPASSWORD="${POSTGRES_PASSWORD}" bash db/init_db.sh
   ```
3. **Restore dump cleanly as `app_owner`:**
   ```bash
   docker exec -i -e PGPASSWORD="${APP_OWNER_PASSWORD}" gdelt-intel-restore-drill \
     pg_restore -U app_owner -d gdelt_rag_live --no-owner --no-comments --role=app_owner \
     < backup_gdelt_rag_live.dump
   ```
4. **Verify Restored Integrity:**
   - Row parity (`documents`, `chunks`, `events`, `audit_log`).
   - Run automated verification (`PYTHONPATH=. uv run python scripts/drills/run_restore_drill.py`), which confirmed 1,080<!--[src:reports/governance/restore_drill_20261213T043809Z.json#canary_probes_n]--> RBAC canary probes with 0<!--[src:reports/governance/restore_drill_20261213T043809Z.json#canary_leak_count]--> leaks, `25/25` smoke queries (`smoke_recall_at_5 =` 0.46<!--[src:reports/governance/restore_drill_20261213T043809Z.json#smoke_recall_at_5]-->), and `audit_chain_intact = true` across 3,629<!--[src:reports/governance/restore_drill_20261213T043809Z.json#audit_total_rows]--> audit rows.

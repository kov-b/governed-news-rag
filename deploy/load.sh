#!/usr/bin/env bash
# Runs once, while the image is built: make the database, load what the demo knows, stop again.
set -euo pipefail

# While building, everyone comes in through a local socket without a password. These are never used:
# start.sh sets new ones, or none, every time the demo starts.
for role in OWNER WRITER READER CHECKPOINT AUDITOR MAINT; do export "APP_${role}_PASSWORD=not-used"; done
at="@/gdelt_rag_live?host=/tmp"
export DATABASE_URL="postgresql://app_reader$at" DATABASE_URL_WRITER="postgresql://app_writer$at"
export DATABASE_URL_OWNER="postgresql://app_owner$at"
export PGHOST=/tmp POSTGRES_USER=postgres

initdb --username=postgres --auth-local=trust --auth-host=scram-sha-256 >/dev/null
pg_ctl start -w -s -o "-k /tmp -c listen_addresses='' -c fsync=off -c max_wal_size=48MB -c min_wal_size=32MB"
bash db/init_db.sh >/dev/null
python -m gdelt_intel.db.migrate --target live
python -m scripts.build_data --demo
psql -U postgres -d gdelt_rag_live -qc "VACUUM (FREEZE, ANALYZE)"
psql -U postgres -d postgres -qc "DROP DATABASE gdelt_rag_eval"
pg_ctl stop -w -s -m fast
du -sh "$PGDATA"

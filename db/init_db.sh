#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROLES_SQL="${SCRIPT_DIR}/roles.sql"
if [[ ! -f "${ROLES_SQL}" ]]; then
  ROLES_SQL="/opt/db/roles.sql"
fi

psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER:-postgres}" --dbname "${POSTGRES_DB:-postgres}" \
  -v app_owner_password="${APP_OWNER_PASSWORD:?APP_OWNER_PASSWORD must be set}" \
  -v app_writer_password="${APP_WRITER_PASSWORD:?APP_WRITER_PASSWORD must be set}" \
  -v app_reader_password="${APP_READER_PASSWORD:?APP_READER_PASSWORD must be set}" \
  -v app_checkpoint_password="${APP_CHECKPOINT_PASSWORD:?APP_CHECKPOINT_PASSWORD must be set}" \
  -v app_auditor_password="${APP_AUDITOR_PASSWORD:?APP_AUDITOR_PASSWORD must be set}" \
  -v app_maint_password="${APP_MAINT_PASSWORD:?APP_MAINT_PASSWORD must be set}" \
  -f "${ROLES_SQL}"

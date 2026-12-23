#!/usr/bin/env bash
set -euo pipefail

mode="${1:-api}"
if [[ $# -gt 0 ]]; then
  shift
fi

case "${mode}" in
  api)
    # The app reads the visitor's address itself (API_TRUSTED_PROXIES).
    exec uvicorn gdelt_intel.api.main:app --host 0.0.0.0 --port "${PORT:-8080}" --no-proxy-headers "$@"
    ;;
  mcp)
    exec uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app --factory --host 0.0.0.0 --port "${PORT:-8081}" "$@"
    ;;
  ingest)
    exec python -m gdelt_intel.ingestion.cli "$@"
    ;;
  migrate)
    exec python -m gdelt_intel.db.migrate "$@"
    ;;
  *)
    exec "${mode}" "$@"
    ;;
esac

#!/usr/bin/env bash
# Starts the four parts of the demo. If one of them dies, the container stops and is started again.
#
# Each runs as a Linux user of its own, so that breaking into one is not breaking into all. PostgreSQL trusts its user,
# who may do everything in it: "demo". What visitors reach is "web", which alone has the Claude key and the key that signs
# the badges. The tool server is "tools". Both need a password for the database, and neither is its administrator.
# Only this script stays root. It starts the others, waits, and listens to nobody.
set -euo pipefail

# become USER COMMAND...: ends the shell it is called in, so the command gets the signals itself
become() {
  local user=$1
  shift
  exec setpriv --reuid="$user" --regid="$user" --clear-groups --no-new-privs -- env HOME="/home/$user" "$@"
}
as() { (become "$@"); }

run=/tmp/demo # only the database's user can look inside
keys=/tmp/web # the tool server reads the public half here
install -d -m 700 -o demo -g demo "$run"
install -d -m 755 -o web -g web "$keys"
new_secret() { head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9'; }

# Only the app talks to Claude, so only the app will get the key.
claude_key=${ANTHROPIC_API_KEY:?Set ANTHROPIC_API_KEY}
unset ANTHROPIC_API_KEY
# In a rush there is more than one of these containers. With the same signing key each of them accepts
# the badges the others gave out. Without one, a new key is made below.
if [ -n "${SIGNING_KEY:-}" ]; then
  printf '%s\n' "$SIGNING_KEY" >"$keys/signing_key.pem"
  chown web:web "$keys/signing_key.pem" && chmod 600 "$keys/signing_key.pem"
fi
unset SIGNING_KEY

trap 'exit 0' TERM INT
trap 'kill $(jobs -p) 2>/dev/null || true; wait' EXIT

# Everything here is thrown away in the end, so nothing waits for a disk.
become demo postgres -k "$run" -c listen_addresses=127.0.0.1 -c max_connections=40 -c shared_buffers=64MB \
  -c fsync=off -c synchronous_commit=off -c full_page_writes=off -c wal_level=minimal -c max_wal_senders=0 \
  -c max_wal_size=64MB -c min_wal_size=32MB -c jit=off -c dynamic_shared_memory_type=mmap \
  -c log_min_messages=warning -c log_checkpoints=off &

become demo redis-server --bind 127.0.0.1 --port 6379 --dir "$run" --save "" --appendonly no \
  --maxmemory 64mb --maxmemory-policy noeviction --loglevel warning &

# New passwords every time, and a signing key if none was given. None of them is in the image.
export AUTH_PRIVATE_KEY_PATH="$keys/signing_key.pem" AUTH_JWKS_PATH="$keys/jwks.json"
as web python -c "from gdelt_intel.auth.tokens import ensure_keypair as new; from gdelt_intel.config import Settings
s = Settings(); new(s.auth_private_key_path, s.auth_jwks_path)"

reader=$(new_secret) writer=$(new_secret)
until as demo pg_isready -q -h "$run"; do sleep 0.1; done
as demo psql -q -h "$run" -U postgres -d postgres <<SQL
ALTER ROLE app_reader PASSWORD '$reader';
ALTER ROLE app_writer PASSWORD '$writer';
ALTER ROLE app_owner NOLOGIN;
ALTER ROLE app_checkpoint NOLOGIN;
ALTER ROLE app_auditor NOLOGIN;
ALTER ROLE app_maint NOLOGIN;
SQL
export DATABASE_URL="postgresql://app_reader:$reader@127.0.0.1:5432/gdelt_rag_live"
export DATABASE_URL_WRITER="postgresql://app_writer:$writer@127.0.0.1:5432/gdelt_rag_live"
export REDIS_URL=redis://127.0.0.1:6379/0

# Long results are kept a while for the visitor who may ask for more. Then they only take up memory.
while sleep 300; do
  as demo psql -q -h "$run" -U postgres -d gdelt_rag_live -c "DELETE FROM artifacts WHERE expires_at < now()" || true
done &

become tools uvicorn gdelt_intel.mcp_server.app:create_default_mcp_app --factory \
  --host 127.0.0.1 --port 8001 --no-access-log &

# Opens its door when the tool server has answered a first search (WARM_UP). The app reads the
# visitor's address itself (API_TRUSTED_PROXIES), so the server must not touch it.
ANTHROPIC_API_KEY=$claude_key become web uvicorn gdelt_intel.api.main:app --host 0.0.0.0 --port "${PORT:-8080}" \
  --no-access-log --no-server-header --no-proxy-headers --timeout-graceful-shutdown 8 &

wait -n || true
echo "One part of the demo stopped, so all of it stops." >&2
exit 1

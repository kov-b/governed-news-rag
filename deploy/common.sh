# shellcheck shell=bash
# What the scripts in this folder share: the names, a few messages, and who is signed in at Google.
# They load it. It does nothing when it is run on its own.

name=governed-news-rag
region=${REGION:-us-west1}
quiet=(--quiet --verbosity=error)

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
stop() {
  printf '\n\033[1mStopped.\033[0m %s\n' "$*" >&2
  exit 1
}
# New accounts and permissions take a minute to arrive everywhere at Google, so some steps need patience.
patiently() {
  local try
  for try in 1 2 3 4 5 6; do
    if "$@" 2>/tmp/$name.error; then return 0; fi
    [ "$try" = 6 ] || sleep "${PATIENCE:-15}"
  done
  cat /tmp/$name.error >&2
  return 1
}

# In every new session Cloud Shell asks if it may act for you, and until you say yes nothing works.
may_act() { gcloud auth print-access-token "${quiet[@]}" >/dev/null 2>&1; }
sign_in() {
  command -v gcloud >/dev/null || stop "Please run this in Google's Cloud Shell: https://shell.cloud.google.com"
  if ! may_act; then
    echo 'Google asks if Cloud Shell may act for you. Please click "Authorize".'
    for _ in $(seq 30); do
      if may_act; then break; fi
      sleep "${PATIENCE:-4}"
    done
    may_act || stop 'Google is still waiting for your permission. Run this again, and click "Authorize" in the window that opens.
  If no window opens, this asks you in another way: gcloud auth login'
  fi
}

# Sets $project: the chosen one, or the one that cloud-run.sh made before, or nothing.
find_project() {
  project=$(gcloud config get-value project 2>/dev/null || true)
  [ "$project" != "(unset)" ] || project=""
  if [ -z "$project" ]; then
    project=$(gcloud projects list --filter="labels.app=$name AND lifecycleState=ACTIVE" --limit=1 \
      --format="value(projectId)" "${quiet[@]}" 2>/dev/null || true)
  fi
}
use_project() {
  gcloud config set project "$project" "${quiet[@]}" 2>/dev/null || true
  export CLOUDSDK_CORE_PROJECT=$project
}

address() { gcloud run services describe "$name" --region="$region" --format="value(status.url)" "${quiet[@]}"; }

# The revision that visitors get. Google calls every version of a service that was put online a revision.
serving() {
  gcloud run services describe "$name" --region="$region" --format=json "${quiet[@]}" | python3 -c '
import json, sys
shares = json.load(sys.stdin)["status"]["traffic"]
print(max(shares, key=lambda share: share.get("percent") or 0)["revisionName"])'
}

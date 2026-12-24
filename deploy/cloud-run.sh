#!/usr/bin/env bash
# Puts the demo online with Google Cloud Run. Made for Google's Cloud Shell, where everything it
# needs is installed:
#
#   bash deploy/cloud-run.sh
#
# Safe to run again: it then updates what is there. It never deletes anything.
# Without a chosen project it makes one, and asks before it does.
#   NEW_KEY=1        ask for another Claude key
#   ALWAYS_ON=0      sleep while nobody visits: almost free, but the first visitor waits
#   REGION=...       another place than us-west1
set -euo pipefail
cd "$(dirname "$0")/.."

name=governed-news-rag
region=${REGION:-us-west1}
secret=$name-claude-key
signing=$name-signing-key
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

command -v gcloud >/dev/null || stop "Please run this in Google's Cloud Shell: https://shell.cloud.google.com"
# In every new session Cloud Shell asks if it may act for you, and until you say yes nothing works.
may_act() { gcloud auth print-access-token "${quiet[@]}" >/dev/null 2>&1; }
if ! may_act; then
  echo 'Google asks if Cloud Shell may act for you. Please click "Authorize".'
  for _ in $(seq 30); do
    if may_act; then break; fi
    sleep "${PATIENCE:-4}"
  done
  may_act || stop 'Google is still waiting for your permission. Run this again, and click "Authorize" in the window that opens.
  If no window opens, this asks you in another way: gcloud auth login'
fi
# The demo gets a project of its own. That keeps it apart from everything else you have at Google, and
# deleting that one project later removes all of it.
own_project() {
  local accounts account me
  me=$(gcloud config get-value account 2>/dev/null || true)
  accounts=$(gcloud billing accounts list --filter="open=true" \
    --format="value[separator='  '](name.basename(),displayName)" "${quiet[@]}") ||
    stop "Google didn't say who can pay. Copy the lines above and send them to whoever helps you."
  [ -n "$accounts" ] || stop "There is no credit in this Google account ($me).
  Is it in another one of yours? Then open Cloud Shell with that one.
  Otherwise switch it on here, and run this again: https://console.cloud.google.com/freetrial"
  account=$accounts
  if [ "$(wc -l <<<"$accounts")" -gt 1 ]; then
    printf 'These can pay:\n%s\n' "$accounts"
    read -rp "Paste the number at the beginning of the right line: " account
  fi
  project=$name-$(od -An -N4 -tx1 /dev/urandom | tr -d ' \n')
  printf '\nThe demo gets a project of its own:  %s\nPaid by:  %s\n' "$project" "$account"
  read -rp "Press Enter to go on, or Ctrl+C to stop. "
  gcloud projects create "$project" --name="News demo" --labels="app=$name" "${quiet[@]}" ||
    stop "Google didn't make the project. Copy the lines above and send them to whoever helps you."
  patiently gcloud billing projects link "$project" --billing-account="${account%% *}" "${quiet[@]}" >/dev/null ||
    stop "The project $project isn't connected to your credit yet. Do it here, and run this again:
  https://console.cloud.google.com/billing/projects"
}

project=$(gcloud config get-value project 2>/dev/null || true)
[ "$project" != "(unset)" ] || project=""
if [ -z "$project" ]; then # one that this script made before?
  project=$(gcloud projects list --filter="labels.app=$name AND lifecycleState=ACTIVE" --limit=1 \
    --format="value(projectId)" "${quiet[@]}" 2>/dev/null || true)
fi
[ -n "$project" ] || own_project
gcloud config set project "$project" "${quiet[@]}" 2>/dev/null || true
export CLOUDSDK_CORE_PROJECT=$project
say "Project: $project, place: $region"

say "1 of 5  Switching on the services (about a minute)"
patiently gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iam.googleapis.com "${quiet[@]}" ||
  stop "Google refused. Usually the project isn't connected to your credit yet. Open
  https://console.cloud.google.com/billing/projects
connect the project $project to your billing account, and run this again."

say "2 of 5  Your Claude key"
if [ -z "${NEW_KEY:-}" ] && gcloud secrets versions describe latest --secret="$secret" "${quiet[@]}" >/dev/null 2>&1; then
  echo "Already saved."
else
  read -rsp "Paste your Anthropic API key and press Enter. Nothing will show while you paste: " key && echo
  key=$(printf %s "$key" | tr -d '[:space:]')
  # The list of models costs nothing and answers only to a key that works.
  code=$(printf 'header = "x-api-key: %s"\n' "$key" | curl -s -o /dev/null -w '%{http_code}' --config - \
    -H "anthropic-version: 2023-06-01" https://api.anthropic.com/v1/models || true)
  [ "$code" = 200 ] || stop "Anthropic doesn't accept this key (answer $code). Copy it again, or make a new one at
  https://platform.claude.com/settings/keys"
  gcloud secrets describe "$secret" "${quiet[@]}" >/dev/null 2>&1 ||
    gcloud secrets create "$secret" --replication-policy=automatic "${quiet[@]}"
  printf %s "$key" | gcloud secrets versions add "$secret" --data-file=- "${quiet[@]}" >/dev/null
  unset key
  echo "It works, and is saved in Google's Secret Manager."
fi
# In a rush there are several containers. They sign with one key, so each accepts the others' badges.
if ! gcloud secrets versions describe latest --secret="$signing" "${quiet[@]}" >/dev/null 2>&1; then
  gcloud secrets describe "$signing" "${quiet[@]}" >/dev/null 2>&1 ||
    gcloud secrets create "$signing" --replication-policy=automatic "${quiet[@]}"
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 2>/dev/null |
    gcloud secrets versions add "$signing" --data-file=- "${quiet[@]}" >/dev/null
fi

say "3 of 5  Two accounts with as few rights as possible"
account() { # name, what it is for
  gcloud iam service-accounts describe "$1@$project.iam.gserviceaccount.com" "${quiet[@]}" >/dev/null 2>&1 ||
    gcloud iam service-accounts create "$1" --display-name="$2" "${quiet[@]}"
}
account "$name-run" "Runs the demo. May read its two keys and nothing else."
account "$name-build" "Builds the demo's image."
for key in "$secret" "$signing"; do
  patiently gcloud secrets add-iam-policy-binding "$key" "${quiet[@]}" --condition=None \
    --member="serviceAccount:$name-run@$project.iam.gserviceaccount.com" \
    --role=roles/secretmanager.secretAccessor >/dev/null || stop "The demo's account didn't get its rights."
done
patiently gcloud projects add-iam-policy-binding "$project" "${quiet[@]}" --condition=None \
  --member="serviceAccount:$name-build@$project.iam.gserviceaccount.com" \
  --role=roles/cloudbuild.builds.builder >/dev/null || stop "The build's account didn't get its rights."

say "4 of 5  Building (6 to 10 minutes, please leave this window open)"
gcloud artifacts repositories describe "$name" --location="$region" "${quiet[@]}" >/dev/null 2>&1 ||
  gcloud artifacts repositories create "$name" --repository-format=docker --location="$region" "${quiet[@]}"
version=$(git rev-parse --short HEAD 2>/dev/null || date +%s)
image=$region-docker.pkg.dev/$project/$name/demo:$version
in_the_cloud() {
  gcloud builds submit . --config=deploy/cloudbuild.yaml "${quiet[@]}" \
    --substitutions="_IMAGE=$image,_GIT_SHA=$version" \
    --service-account="projects/$project/serviceAccounts/$name-build@$project.iam.gserviceaccount.com" >/dev/null
}
right_here() {
  gcloud auth configure-docker "$region-docker.pkg.dev" "${quiet[@]}" &&
    docker build --quiet --file deploy/Dockerfile --tag "$image" --build-arg "GIT_SHA=$version" . &&
    docker push --quiet "$image"
}
in_the_cloud || {
  echo "Not yet, Google is still handing out the rights. Next try in a minute."
  sleep "${PATIENCE:-60}"
  in_the_cloud
} || {
  echo "Building in this window instead."
  right_here
} || stop "The build failed. Copy the lines above and send them to whoever helps you."

# One container is always awake. Google adds up to two when many people ask at once, because it sends
# nobody to a container whose processor is busy, and turns visitors away when there is no other.
say "5 of 5  Going online (about a minute)"
patiently gcloud run deploy "$name" --image="$image" --region="$region" "${quiet[@]}" \
  --service-account="$name-run@$project.iam.gserviceaccount.com" \
  --set-secrets="ANTHROPIC_API_KEY=$secret:latest,SIGNING_KEY=$signing:latest" --set-env-vars=API_TRUSTED_PROXIES=1 \
  --allow-unauthenticated --port=8080 --execution-environment=gen2 --cpu=2 --memory=2Gi --cpu-boost \
  --min-instances="${ALWAYS_ON:-1}" --max-instances=3 --concurrency=20 --timeout=120 \
  --startup-probe=httpGet.path=/health,httpGet.port=8080,periodSeconds=5,timeoutSeconds=4,failureThreshold=40 ||
  stop "Google didn't start the demo. Copy the lines above and send them to whoever helps you."
address=$(gcloud run services describe "$name" --region="$region" --format="value(status.url)" "${quiet[@]}")

say "Checking it, as a visitor would"
python3 deploy/check.py "$address"

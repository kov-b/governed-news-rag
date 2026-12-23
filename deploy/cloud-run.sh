#!/usr/bin/env bash
# Puts the demo online with Google Cloud Run. Made for Google's Cloud Shell, where everything it
# needs is installed:
#
#   bash deploy/cloud-run.sh
#
# Safe to run again: it then updates what is there. It never deletes anything.
#   NEW_KEY=1        ask for another Claude key
#   ALWAYS_ON=0      sleep while nobody visits: almost free, but the first visitor waits
#   REGION=...       another place than us-west1
set -euo pipefail
cd "$(dirname "$0")/.."

name=governed-news-rag
region=${REGION:-us-west1}
secret=$name-claude-key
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
project=$(gcloud config get-value project 2>/dev/null || true)
if [ -z "$project" ] || [ "$project" = "(unset)" ]; then
  mapfile -t projects < <(gcloud projects list --format="value(projectId)" 2>/dev/null)
  [ "${#projects[@]}" = 1 ] || stop "Choose a project first, then run this again:
  gcloud config set project PROJECT-ID
Your projects: ${projects[*]:-none yet, make one at https://console.cloud.google.com/projectcreate}"
  project=${projects[0]}
fi
export CLOUDSDK_CORE_PROJECT=$project
say "Project: $project, place: $region"

say "1 of 5  Switching on the services (about a minute)"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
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

say "3 of 5  Two accounts with as few rights as possible"
account() { # name, what it is for
  gcloud iam service-accounts describe "$1@$project.iam.gserviceaccount.com" "${quiet[@]}" >/dev/null 2>&1 ||
    gcloud iam service-accounts create "$1" --display-name="$2" "${quiet[@]}"
}
account "$name-run" "Runs the demo. May read one secret, the Claude key."
account "$name-build" "Builds the demo's image."
patiently gcloud secrets add-iam-policy-binding "$secret" "${quiet[@]}" --condition=None \
  --member="serviceAccount:$name-run@$project.iam.gserviceaccount.com" \
  --role=roles/secretmanager.secretAccessor >/dev/null || stop "The demo's account didn't get its right."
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

say "5 of 5  Going online (about a minute)"
patiently gcloud run deploy "$name" --image="$image" --region="$region" "${quiet[@]}" \
  --service-account="$name-run@$project.iam.gserviceaccount.com" \
  --set-secrets="ANTHROPIC_API_KEY=$secret:latest" --set-env-vars=API_TRUSTED_PROXIES=1 \
  --allow-unauthenticated --port=8080 --execution-environment=gen2 --cpu=2 --memory=2Gi --cpu-boost \
  --min-instances="${ALWAYS_ON:-1}" --max-instances=1 --concurrency=40 --timeout=120 \
  --startup-probe=httpGet.path=/health,httpGet.port=8080,periodSeconds=5,timeoutSeconds=4,failureThreshold=40 ||
  stop "Google didn't start the demo. Copy the lines above and send them to whoever helps you."
address=$(gcloud run services describe "$name" --region="$region" --format="value(status.url)" "${quiet[@]}")

say "Checking it, as a visitor would"
python3 deploy/check.py "$address"

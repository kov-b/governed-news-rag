#!/usr/bin/env bash
# Sets up what surrounds the demo: e-mails when something is wrong, a page with charts, and releases
# from GitHub without a key. Once, in Google's Cloud Shell, after deploy/cloud-run.sh:
#
#   bash deploy/setup.sh
#
# It asks a few questions, shows what would change, and changes it only if you say yes. Run it again
# to change an answer. What it makes is written down in infra/.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=deploy/common.sh
. deploy/common.sh

sign_in
find_project
[ -n "$project" ] || stop "Put the demo online first: bash deploy/cloud-run.sh"
use_project
address >/dev/null 2>&1 || stop "There is no $name in the project $project, in $region. Put it online first: bash deploy/cloud-run.sh"
say "Project: $project, place: $region"

say "1 of 4  Getting ready (about a minute)"
[ "$(uname -sm)" = "Linux x86_64" ] || stop "Please run this in Google's Cloud Shell: https://shell.cloud.google.com"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# Cloud Shell no longer brings Terraform along. This is the official one, and only if its fingerprint is right.
version=1.17.3
fingerprint=c020da3e2b9e6ab1484119034bfe4233aa2b1669fc10e2455edded020ccd0510
curl -fsSL -o "$work/terraform.zip" "https://releases.hashicorp.com/terraform/$version/terraform_${version}_linux_amd64.zip"
sha256sum --check --status <<<"$fingerprint  $work/terraform.zip" || stop "The download of Terraform isn't what it should be."
python3 -m zipfile -e "$work/terraform.zip" "$work" && chmod +x "$work/terraform"
export TF_DATA_DIR=$work/data CHECKPOINT_DISABLE=1
tf() { "$work/terraform" -chdir=infra "$@"; }

patiently gcloud services enable serviceusage.googleapis.com cloudresourcemanager.googleapis.com \
  storage.googleapis.com "${quiet[@]}" || stop "Google didn't switch on what Terraform needs."
# Terraform remembers there what it has made. With every older version, so that a mistake can be undone.
bucket=$project-terraform-state
if [ -z "$(gcloud storage buckets list --filter="name=$bucket" --format="value(name)" "${quiet[@]}")" ]; then
  gcloud storage buckets create "gs://$bucket" --location="$region" --uniform-bucket-level-access \
    --public-access-prevention "${quiet[@]}"
fi
gcloud storage buckets update "gs://$bucket" --versioning "${quiet[@]}"
GOOGLE_OAUTH_ACCESS_TOKEN=$(gcloud auth print-access-token "${quiet[@]}")
export GOOGLE_OAUTH_ACCESS_TOKEN
tf init -input=false -lockfile=readonly -backend-config="bucket=$bucket" >"$work/said" 2>&1 || {
  cat "$work/said"
  stop "Terraform didn't start. Copy the lines above and send them to whoever helps you."
}

say "2 of 4  A few questions (Enter takes what is in brackets)"
before() { tf output -raw "$1" 2>/dev/null || true; } # the answer from last time
ask() {                                               # the question, and what Enter means
  read -rp "$1${2:+ [$2]}: " answer
  answer=${answer:-$2}
}
ask "Who gets an e-mail when something is wrong" "$(before alert_email)"
email=$answer
origin=$(git remote get-url origin 2>/dev/null | sed -E 's#^.*github\.com[:/]##; s#(\.git)?/?$##' || true)
repository=$(before github_repository)
ask "The repository on GitHub, as owner/name" "${repository:-$origin}"
repository=$answer
# Google compares it letter by letter, so capitals count.
exact=$(curl -fsS "https://api.github.com/repos/$repository" 2>/dev/null |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["full_name"])' 2>/dev/null || true)
[ -n "$exact" ] || echo "GitHub doesn't show it to strangers. Please make sure that every letter is right."
repository=${exact:-$repository}
other=$(before other_site)
ask "Another site of yours to watch, with https:// (or: none)" "${other:-none}"
other=${answer/#none/}
budget=$(before monthly_budget)
ask "Say so when a month at Google costs more than (0: never)" "${budget:-50}"
budget=$answer
payer=$(gcloud billing projects describe "$project" --format="value(billingAccountName)" "${quiet[@]}")
export TF_VAR_project=$project TF_VAR_region=$region TF_VAR_alert_email=$email TF_VAR_other_site=$other \
  TF_VAR_github_repository=$repository TF_VAR_monthly_budget=$budget TF_VAR_billing_account=${payer##*/}

say "3 of 4  What would change"
plan() { tf plan -input=false -out="$work/plan" -detailed-exitcode; }
changes=0
plan || changes=$?
case $changes in
  0) echo "Everything is as it should be." ;;
  2)
    read -rp 'Type "yes" to make it so: ' answer
    [ "$answer" = yes ] || stop "Nothing was changed."
    # Google needs up to ten minutes until an alert may use a counter that is new, and new services
    # and accounts take a moment too. So what is left of the same plan is tried again.
    for try in $(seq 15); do
      if tf apply -input=false "$work/plan" 2>&1 | tee "$work/said"; then break; fi
      if [ "$try" = 15 ] ||
        ! grep -qiE "Cannot find metric|created recently|has not been used in project|is disabled|does not exist" "$work/said"; then
        stop "Copy the lines above and send them to whoever helps you. It is safe to run this again."
      fi
      echo "Google isn't ready for the rest yet. Next try in a minute. This can take ten."
      sleep "${PATIENCE:-60}"
      plan >/dev/null || [ $? = 2 ] || stop "Please run this again."
    done
    ;;
  *) stop "Terraform didn't accept that. The lines above say why." ;;
esac

say "4 of 4  Tell GitHub where the demo is"
cat <<END
Paste these lines where you are signed in to GitHub (gh auth login). None of them is a secret.

$(tf output -raw github_variables)

Or type them in by hand: https://github.com/$repository/settings/variables/actions
From then on this puts the newest version online: gh workflow run deploy.yml --repo $repository
To have it done after each change on main, add the four lines that stand at the top of
.github/workflows/deploy.yml

The page with the charts: $(tf output -raw dashboard)
What each e-mail means, and how to try one: docs/RUNBOOK.md
END

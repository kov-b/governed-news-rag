#!/usr/bin/env bash
# Puts the newest version online, but only after it has answered a question.
# .github/workflows/deploy.yml runs this on GitHub's machines.
#
# The new version starts beside the old one, at an address of its own that no visitor knows. There
# deploy/check.py asks what a visitor would ask. Only if all is well do visitors get the new version.
# Otherwise the old one goes on as if nothing had happened, and this script fails.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=deploy/common.sh
. deploy/common.sh

version=$(git rev-parse --short HEAD)
# The tests of an older change can end after those of a newer one. The older must not go online last.
if [ "$(git ls-remote origin refs/heads/main | cut -f1)" != "$(git rev-parse HEAD)" ]; then
  echo "::notice::$version isn't the newest change any more. The newest goes online when its own tests have passed."
  exit 0
fi

say "1 of 4  Building $version"
store=$region-docker.pkg.dev
gcloud auth configure-docker "$store" "${quiet[@]}"
image=$store/$CLOUDSDK_CORE_PROJECT/$name/demo:$version
# Without the build's own certificate, because Cloud Run wants a plain image and not a list of them.
docker build --provenance=false --file deploy/Dockerfile --tag "$image" --build-arg "GIT_SHA=$version" .
docker push --quiet "$image"
# A tag can be moved to another image later. This name can't: it is the image's fingerprint.
image=$(docker inspect --format='{{index .RepoDigests 0}}' "$image")

say "2 of 4  Starting it beside the old one"
before=$(serving)
suffix=$version-${GITHUB_RUN_NUMBER:-0}-${GITHUB_RUN_ATTEMPT:-0}
# While a version has a tag, Google keeps a container awake for it, and that costs money.
no_tag() { gcloud run services update-traffic "$name" --region="$region" "${quiet[@]}" --remove-tags=candidate >/dev/null; }
trap 'no_tag || echo "::warning::The tag candidate is still there. Please remove it."' EXIT
# Only the image is new. Everything else stays as deploy/cloud-run.sh has set it.
gcloud run deploy "$name" --image="$image" --region="$region" "${quiet[@]}" \
  --no-traffic --tag=candidate --revision-suffix="$suffix" --update-labels="replaces=$before"

say "3 of 4  Checking it, as a visitor would"
where=$(address)
python3 deploy/check.py "${where/https:\/\//https:\/\/candidate---}" || {
  echo "::error::$version didn't pass. Visitors still get $before."
  exit 1
}

say "4 of 4  Giving it to the visitors"
gcloud run services update-traffic "$name" --region="$region" "${quiet[@]}" --to-revisions="$name-$suffix=100" >/dev/null
visitors_get_it() { [[ $(curl -fsS --max-time 20 "$where/version") == *"\"git_sha\":\"$version"* ]]; }
patiently visitors_get_it || {
  echo "::error::Google was told to show $version, but $where still shows another one."
  exit 1
}
echo "Visitors get $name-$suffix now. Back to the old one: bash deploy/rollback.sh" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"

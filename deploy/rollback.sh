#!/usr/bin/env bash
# Back to the version that was online before this one, in about a minute. For Google's Cloud Shell:
#
#   bash deploy/rollback.sh             the one before
#   bash deploy/rollback.sh REVISION    a certain one
#
# Nothing is built and nothing is deleted. Only the visitors go somewhere else.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=deploy/common.sh
. deploy/common.sh

sign_in
find_project
[ -n "$project" ] || stop "Which project is it in? Choose it: gcloud config set project PROJECT"
use_project

now=$(serving) || stop "There is no $name in the project $project, in $region."
back=${1:-}
if [ -z "$back" ]; then
  # Written there when it went online. It names a version that visitors had, never one that failed its check.
  back=$(gcloud run revisions describe "$now" --region="$region" --format="value(metadata.labels.replaces)" "${quiet[@]}")
fi
if [ -z "$back" ]; then
  gcloud run revisions list --service="$name" --region="$region" --limit=10 "${quiet[@]}"
  stop "$now doesn't say what was there before it. Choose from the list: bash deploy/rollback.sh REVISION"
fi
[ "$back" != "$now" ] || stop "Visitors get $now already."

say "From $now back to $back"
gcloud run services update-traffic "$name" --region="$region" "${quiet[@]}" --to-revisions="$back=100" >/dev/null ||
  stop "Google didn't do it. Visitors still get $now."
cat <<END
Done. Visitors get $back.
  To undo this:  bash deploy/rollback.sh $now
  The next change on main goes online by itself, and what was wrong goes with it. So take the bad
  change back there now (git revert), or pause the releases: gh workflow disable deploy.yml
END

where=$(address)
say "Checking it, as a visitor would"
python3 deploy/check.py "$where"

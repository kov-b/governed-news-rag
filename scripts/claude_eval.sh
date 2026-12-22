#!/usr/bin/env bash
# One measured run of the agent, start to finish: the frozen data, the judge's own check, then one split.
#
#   export ANTHROPIC_API_KEY=... LLM_MODEL=... JUDGE_MODEL=...
#   scripts/claude_eval.sh dev      # first; read the result before going on
#   scripts/claude_eval.sh test     # once per model: a second TEST run is refused
#
# It costs money on the Claude API. Results are new files under evals/results/ and reports/judge_validation/.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

SPLIT="${1:-dev}"
SNAPSHOT="${SNAPSHOT_ID:-snap_20261209}"
case "$SPLIT" in dev | test) ;; *) echo "usage: scripts/claude_eval.sh dev|test" >&2; exit 2 ;; esac
: "${ANTHROPIC_API_KEY:?set it in your shell; never write it into a file here}"
: "${LLM_MODEL:?the model that answers}" "${JUDGE_MODEL:?the model that grades}"
export LLM_PROVIDER=anthropic
# The app's own limits suit a person waiting; here a slow answer must not be counted as "no answer".
export LLM_TIMEOUT_SEC="${LLM_TIMEOUT_SEC:-60}" HARNESS_RUN_TIMEOUT_SEC="${HARNESS_RUN_TIMEOUT_SEC:-60}"

uv run python scripts/check_eval_run.py before --split "$SPLIT" --model "$LLM_MODEL"

DUMP="data/snapshots/$SNAPSHOT.dump"
if [ ! -f "$DUMP" ]; then
  # Kept as a release file, not in git. The restore checks it against the SHA-256 in the committed manifest.
  REPO="${GITHUB_REPOSITORY:-$(git remote get-url origin | sed -E 's#^.*[:/]([^/]+/[^/]+)$#\1#; s#\.git$##')}"
  echo "==> Downloading the frozen data ($SNAPSHOT)"
  curl -fsSL --retry 3 -o "$DUMP.part" "https://github.com/$REPO/releases/download/data-$SNAPSHOT/$SNAPSHOT.dump" || {
    echo "No file $SNAPSHOT.dump in a release tagged data-$SNAPSHOT of $REPO. Publish it there, or copy it to $DUMP." >&2
    exit 1
  }
  mv "$DUMP.part" "$DUMP"
fi

[ -f .env ] || cp .env.example .env
make up
uv run python -m gdelt_intel.db.migrate --target both
uv run python scripts/snapshot.py restore "$SNAPSHOT"

JUDGE_REPORT="reports/judge_validation/faithfulness_v2_$JUDGE_MODEL.json"
if [ ! -f "$JUDGE_REPORT" ]; then
  echo "==> Checking the judge against the labelled examples"
  uv run python -m evals.label_cli --validate --report "$JUDGE_REPORT"
fi

echo "==> $SPLIT: $LLM_MODEL answers, $JUDGE_MODEL grades"
uv run python -m evals.run_v03_eval --split "$SPLIT" --judge-validation "$JUDGE_REPORT"
uv run python scripts/check_eval_run.py after --split "$SPLIT" --model "$LLM_MODEL"

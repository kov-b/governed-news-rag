---
description: Run an evaluation correctly and record immutable results.
---
# /eval-run <pipeline> <split>
1. Refuse if split=test and the user has not explicitly asked for a test-split run in this phase.
2. Confirm EVAL database points at the frozen snapshot named in docs/progress.md.
3. Run `uv run python -m evals.run_eval --pipeline <pipeline> --split <split> --snapshot <id>`.
4. Confirm a NEW results file was written (never overwrite) and per-query JSONL is redacted.
5. If a baseline exists, run the paired comparison (bootstrap CI + McNemar) and save it.
6. Run `uv run python scripts/build_ledger.py`. Summarise results in the Step Note with src tags.

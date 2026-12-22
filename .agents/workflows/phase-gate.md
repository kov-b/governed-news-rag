---
description: Run the phase gate and produce a Walkthrough with evidence for every acceptance criterion.
---
# /phase-gate <N>
1. `make up` (if not running) and wait for healthy containers.
2. Run `make check` (full suite, coverage report) and `make gate P=<N>`.
3. Run `uv run python scripts/build_ledger.py` and
   `uv run python scripts/claims.py verify $(git diff --name-only main -- '*.md')`.
4. Run `uv run python scripts/claims.py lint README.md BENCHMARKS.md`.
5. Produce a Walkthrough artifact: a table mapping EVERY acceptance criterion of §P<N> to the
   evidence (test name, file path, JSON key, screenshot). Mark any unmet criterion clearly as
   UNMET with the reason. Include real terminal summaries (test counts, coverage %).
6. Update docs/progress.md: phase status ("gate passed — awaiting human review" or "blocked"),
   date, version tag, links to the results JSON.
7. Do not merge. Tell the user which commands to re-run themselves.

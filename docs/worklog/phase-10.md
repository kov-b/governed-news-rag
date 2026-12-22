# Worklog — Phase 10 (`release`: Packaging, Benchmarks, Resume Kit & Release Gate `v1.1.0`)

- **Branch:** `phase-10-packaging-release` -> `main` (`tags phase-10-done`, `v1.1.0`)
- **Date:** `2026-12-13`

## Summary of Work Executed
1. **Packaging, `Makefile`, and System Architecture PNG (`A10.1`):**
   - Added `make demo` to `Makefile` (migrations + CI fixture check + MCP `:8001` & API `:8000` local launcher) and created `scripts/render_architecture_png.py` rendering `docs/architecture.png` (`200 DPI`, 4 trust boundaries, MCP/AG-UI/A2A protocol layer, pgvector HNSW + FORCE RLS + OTel/Redis).
   - Replaced the Phase 0 stub `README.md` with a Staff-ready overview, embedded architecture image, 3-protocol table, 8-control security index, `v0.1 -> v1.1` results table, 3-command quickstart, and honest limitations (`DEV-001`–`DEV-005`).
2. **Final `BENCHMARKS.md` (`A10.1`):**
   - Appended `§15` (5 concrete root-cause-to-delta failure dissections), `§16` (exact reproduction commands), and `§17` (reference environment), passing `claims.py verify` and `claims.py lint` cleanly.
3. **Personal interview preparation:** not part of the public repository (`DEV-006`).
4. **Release Gate, Entry #11 & Gate P10 (`A10.4`):**
   - Completed `docs/release_gate.md` (`15` Diamond release-gate items verified), appended `Entry #11` in `docs/engineering_log.md`, updated `docs/progress.md` (`P0`–`P10` complete) and `CHANGELOG.md`, expanded CI Markdown verification/lint in `.github/workflows/ci.yml`, created `scripts/gates/phase_10.sh`, passed `make gate P=10`, passed CI on GitHub, and released tagged `v1.1.0`.

## Step note, `2026-12-22`: one command to measure the agent on Claude
- **Why:** the Claude numbers are still missing, and the steps to get them were ten commands long.
- **What:** `scripts/claude_eval.sh dev|test` restores the frozen data (checked against its SHA-256), checks the judge on the
  labelled examples, runs one split and then `scripts/check_eval_run.py`. That check fails on a leak, on a run that
  answered nothing, and on a drop against the same model's last run. It also refuses a second TEST run for a model.
- **Difficulty:** `nightly-eval.yml` could never have run: it passed options that `evals.run_v03_eval` does not have. It was
  switched off, so nothing showed it. `tests/unit/test_eval_commands.py` now compares every command with its runner.
- **Not done:** no run on the real Claude API yet. The script was rehearsed against a local stand-in, whose results were
  thrown away.

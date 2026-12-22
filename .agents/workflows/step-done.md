---
description: Close a sub-step - verify, record the Step Note, and commit.
---
# /step-done <N.M>
1. Run `uv run ruff check . && uv run ruff format --check .` and fix issues.
2. Run `uv run mypy --strict src` and fix issues (no blanket `type: ignore`; justify any narrow one).
3. Run the relevant tests, then `uv run pytest -q`. Never weaken an assertion to pass; if a test
   is wrong, explain why in the Step Note and ask the user.
4. If this step produced numbers: make sure a script saved them to a JSON under reports/ or
   evals/results/ (schema in spec §S6), then cite them with [src:...] tags.
5. Append a Step Note to docs/worklog/phase-<NN>.md using docs/templates/step_note.md.
   Fill every field; write "none" rather than deleting a field.
6. Run `uv run python scripts/claims.py verify docs/worklog/phase-<NN>.md`.
7. Commit: `<type>(p<N>.<M>): <summary>` and print the commit SHA.

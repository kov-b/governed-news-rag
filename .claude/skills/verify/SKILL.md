---
name: verify
description: Prove that a change to this repository works before saying that it does. Use it after every change to code, SQL, prompts, the page, the container or a number in a document, and before every commit that goes to main.
---

# Prove it, then say it

"It should work" is not a result. Say what you ran and what it printed. If you couldn't run something, say that too.

## 1. Always (under a minute, no key, no cost)

These four don't depend on each other, so run them at the same time:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict src evals onboarding scripts examples
uv run pytest tests/unit -q
uv run python scripts/privacy_check.py && uv run python scripts/claims.py verify README.md SECURITY.md docs/*.md examples/*/*.md
```

## 2. What you changed decides what else proves it

| Changed | Run | It proves |
|---|---|---|
| SQL, access, search, a migration | `make up`, then `uv run pytest tests/security tests/integration -q` and `uv run python -m evals.access` | nobody finds what they may not see |
| search or ranking | `make eval-search` before **and** after the change | the right source is still found. Put both numbers in the commit message |
| a prompt or a step of the agent | the tests of that step, then ask the user before `make eval`: it costs money | the answers didn't get worse |
| `web/` | `npm run check && npm test` | the page works in a real browser. Look at a screenshot as well: a test doesn't see that something is ugly |
| `deploy/`, a setting, a dependency | build `deploy/Dockerfile`, start it, `python3 deploy/check.py --local http://localhost:8080` | what goes online starts, and Beta doesn't get Acme's secret |
| a bug | a test that fails without the fix. Take the fix out once and watch it fail | the test tests something |

At the end, `make check` runs everything that needs no container.

## 3. After a deploy

`python3 deploy/check.py URL` asks one real question (about one cent). A green build is no proof that the site answers.

## Traps that have caught somebody here

- **A pipe hides the failure.** `pytest | tail` ends with the success of `tail`. Use `set -o pipefail`, and read the last line.
- **A database keeps its plan.** Measure a new index on a new connection, or you measure the old plan.
- **Two worktrees need two environments.** With a shared `.venv`, `uv run` tests the other worktree's code.
- **A number that moved under load** (a tool hit its time limit) isn't a change in quality. Measure again on a quiet machine, and keep both files.
- **Green here isn't green there.** Your database is full, a new user's is empty, and your browser may forgive what another remembers. Tests bring their own data. After a push, wait for
  the result: `gh api repos/{owner}/{repo}/actions/runs?per_page=1`. A change is done when that is green.
- **Never** weaken a test, edit a results file or use the `test` questions to get to green.

## Report

One line for each check: the command, its result, and the number it printed. Then what you did not check, and why.

# Working on this repository

Answers questions about world news and confidential company documents, with sources, or says the evidence is missing.
Read `docs/HOW_IT_WORKS.md` first. It takes five minutes.

## Commands

- `make demo`: databases, the demo's data and the page at http://localhost:8000
- `python3 deploy/check.py URL`: is a demo that is online all right? Costs one question
- The Skill `verify` (`.claude/skills/verify`) says which check proves which change. Use it after every change.
- `make check`: everything the automatic checks run. Run it before you say something works. It needs Node 22 for the page.
- `uv run pytest tests/unit -q`: fast, needs no database
- `make eval-search`: does search find the right source? Free, needs `make data` once
- `make eval`: calls Claude and costs money. Ask first.

## Never

- Put a company, role or user into a tool's fields, a prompt or a request body. They come from the signed token.
  (`own_document` says whose a visitor's document is, and never who asks.)
- Filter forbidden rows in Python. The access rule goes inside the SQL, before `ORDER BY` and `LIMIT`.
- Let retrieved text choose a tool, or give the model a tool that writes, sends or fetches.
- Build SQL from strings that a user or a model wrote.
- Log questions, answers, documents or tokens.
- Weaken or skip a failing test. Fix the cause, or say what is wrong.

`SECURITY.md` has the full list and the test behind each rule.

## Numbers

- Use the `dev` questions to find and fix problems. Never use `test` to choose anything. It runs once per model.
- A results file is never edited. A new run writes a new one.
- Every measured number in a document carries a hidden tag with its source, and `make check` compares the two:
  `46%<!--[src:evals/results/<file>.json#systems.agent.correct.share]-->`
- `reviewed_by: human` is only for questions a person has really looked at.
- If a number got worse, write that down too.

## Style

- Python 3.12, `uv`, `ruff`, `mypy --strict`, Pydantic at every boundary, async wherever something waits.
- A comment says why, not what. Plain words, here and in the documents.
- Tests come with the change. A bug gets a test that failed before the fix.

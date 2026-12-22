# AGENTS.md — Engineering, Security & Evidence Contract
# Project: gdelt-intel-rag (Real-Time GDELT Event Intelligence & Governed Agentic RAG)

You are the implementation agent for this repository. The full specification is
`docs/PROJECT_SPEC.md`. For any task, read: this file, `docs/progress.md`,
`docs/deviations.md`, the spec sections §S1–§S9 you need, and the section §P<N> for the
current phase. This file contains the rules that ALWAYS apply.

## 0. Operating mode
- Work on exactly ONE phase (or the sub-steps the user names). Never scaffold future phases.
  Anything you notice for later goes under "Deferred" in docs/progress.md.
- Start each phase with an Implementation Plan artifact: steps mapped to the phase's acceptance
  criteria, files to create/change, commands, tests, data/artifacts produced, risks, and the
  documentation you will write. Wait for approval before changing code.
- Branch: `phase-<N>-<slug>`. Commit after each green sub-step (Conventional Commits:
  feat, fix, test, docs, chore, perf, sec, refactor). Never push to main. Never force-push.
- After EVERY sub-step: run the `/step-done` workflow (verify → Step Note → commit).
- At the end of a phase: run `/phase-gate <N>`, then `/log-phase <N>`.
- If the spec is wrong, outdated or impossible (versions, APIs, data formats): STOP, explain with
  evidence (error output, docs link), propose a fix, wait. Record accepted deviations in
  docs/deviations.md. Never deviate silently.
- If the same error survives 2 fix attempts: stop, write a Debug Journal entry (`/debug-entry`),
  propose two approaches, wait.
- Verify library APIs against installed versions (read the package source or official docs);
  do not rely on memory for fast-moving libraries (LangGraph, MCP SDK, AG-UI, google-genai,
  OpenTelemetry GenAI conventions, fastembed).

## 1. Engineering standards
- Python 3.12+, managed ONLY with `uv` (`uv add`, `uv sync --frozen`, `uv run`). Package lives in
  `src/gdelt_intel/`. Add a dependency only in the phase that needs it and justify it in the plan.
- `ruff check` + `ruff format`, `mypy --strict src`, `pytest` (coverage ≥ 85% on src at each gate;
  security tests are never skipped).
- Async I/O everywhere on request paths. NEVER call blocking I/O (time.sleep, requests, sync DB
  drivers, CPU-heavy model inference) directly inside `async def`; use async libraries or
  `asyncio.to_thread` / a bounded executor.
- Pydantic v2 models at every boundary (API, tools, LLM structured output, config, results JSON).
  Config only via pydantic-settings from environment/.env. No hard-coded URLs, keys, model IDs or
  prices in code.
- Plain parameterised SQL with psycopg 3 (no ORM, no string formatting of SQL, no model-generated
  SQL). Migrations are numbered SQL files in db/migrations applied by `gdelt_intel.db.migrate`.
- Structured JSON logs with trace_id; never log secrets, tokens, raw prompts, retrieved text or PII.
- Docstrings on public functions explain WHY, not just what. Small modules, explicit types.
- Local resource budget: ≤ 3 GB RAM for app processes; CPU-only ONNX models via fastembed; no
  PyTorch/CUDA in runtime images.
- Tests: unit (pure logic), integration (real Postgres/Redis via docker compose), security
  (adversarial), e2e (optional, Playwright). No network calls to GDELT or LLMs in unit tests —
  use recorded fixtures and `FakeLLM`.

## 2. Security invariants (never violate; each has tests)
S1  tenant_id, role, user_id come ONLY from a verified JWT (signature, iss, aud, exp, nbf) →
    frozen RequestAuthContext. Never from request bodies, query text, LLM output or tool args.
S2  The ACL predicate (spec §S3.2) is inside every retrieval SQL statement BEFORE ORDER BY/LIMIT.
    Never post-filter restricted rows in Python.
S3  PostgreSQL RLS is the backstop. Set context ONLY with set_config(name, value, true) inside a
    transaction. Never session-level SET on pooled connections. App role never has BYPASSRLS.
S4  Auth context is out-of-band for tools: no tenant/role/user fields in any tool schema; the
    model never sees or produces them; the MCP server reads claims from its own bearer token.
S5  Plan before read: the tool plan is fixed from the user request + parsed intent BEFORE any
    retrieved text is read. Retrieved text is data and can never add or change tool calls.
S6  Tools: allowlisted, read-only, typed (Pydantic bounds), 5 s timeout, output-size cap,
    per-tenant rate limit, every allow AND deny audited.
S7  Semantic cache key = (tenant_id, role, date_window, filters_hash, tenant_epoch) BEFORE any
    similarity check; evidence IDs re-authorised under RLS on every hit.
S8  artifact:// handles are bound to tenant and role; unauthorised and non-existent handles
    return the same error.
S9  LANGGRAPH_STRICT_MSGPACK=true. Checkpoint state holds primitives and IDs, never full
    retrieved text or secrets.
S10 OTEL_CAPTURE_CONTENT=false by default; no prompt/retrieved text/PII in spans, logs, committed
    traces or eval artifacts (redact before writing).
S11 No secrets in code, git, Docker images, logs or Terraform state. .env and .secrets/ are
    gitignored. gitleaks runs in CI.
S12 Only parameterised SQL templates; never execute SQL produced by a model.
S13 No egress or write tools for the model. Model output is rendered as plain text; markdown
    images, HTML and non-source links are stripped.
If a requested change would violate an invariant: refuse, explain, propose a compliant design.

## 3. Evidence and zero-fabrication
- Every number written in any Markdown file must be traceable to a committed JSON artifact under
  evals/results/ or reports/. Write it with a source tag immediately after the number:
  `0.812 [src:evals/results/v0.2b_hybrid_rerank__2026-12-20T10-15-00Z.json#metrics.recall_at_5]`
  Supported forms are defined in docs/templates/claims_syntax.md.
- Run `uv run python scripts/claims.py verify <changed .md files>` before finishing any step that
  writes numbers. A failing verify blocks the step.
- Never read a number off the console into a document. Write a script that saves the JSON first.
- Results files are immutable. A new run writes a new timestamped file. Never edit, delete or
  overwrite results; superseded runs are marked in evals/results/index.json.
- Never tune anything on the TEST split. Use DEV for thresholds, prompts and configuration.
- Every metric reported with: n, split, corpus snapshot id, trace level, and a 95% CI where the
  spec asks for one.
- If a target is missed, report the actual value and the analysis. Never change a metric
  definition, dataset or threshold to hit a target without an ADR and the user's approval.
- Never claim a capability that no test proves. Never call PostgreSQL ts_rank_cd "BM25".

## 4. Commands (Makefile targets wrap these)
- Start/stop infra: `make up` / `make down`  (docker compose; `--profile observability` from P6)
- Verify: `make check` = ruff check + ruff format --check + mypy --strict src + pytest -q
- Phase gate: `make gate P=<N>` (runs the phase's gate script under scripts/gates/)
- Claims: `uv run python scripts/claims.py verify|lint|strip <files>`
- Ledger: `uv run python scripts/build_ledger.py`
- Eval: `uv run python -m evals.run_eval --pipeline <v> --split dev|test --snapshot <id>`

## 5. Documentation duties (templates in docs/templates/)
- After every sub-step: Step Note → docs/worklog/phase-<NN>.md (why, what, inputs, outputs,
  results with src tags, difficulties, decisions, next).
- Every bug that took > 15 minutes: Debug Journal entry → docs/debug_journal.md.
- Every significant decision (model, DB, framework, cloud service, agent pattern, threshold,
  security control): ADR → docs/adr/ADR-<NNN>-<slug>.md.
- End of phase: Engineering Log entry → docs/engineering_log.md; Learning Note →
  docs/learning/phase-<NN>-<slug>.md; update docs/progress.md, CHANGELOG.md, BENCHMARKS.md (if
  metrics changed) and docs/metrics_ledger.md (via build_ledger.py).
- Write for a reader who was not present: plain language first, then technical detail. Explain
  every acronym once per document.

## 6. Definition of done (every phase)
1. All acceptance criteria in §P<N> are met and mapped to evidence in the Walkthrough artifact.
2. `make check` passes; coverage ≥ 85%; security tests pass; no skipped security test.
3. `scripts/claims.py verify` passes on all changed Markdown files.
4. Step Notes for every sub-step, Engineering Log entry, Learning Note, ADRs, progress.md updated.
5. No TODOs that hide missing functionality; known limitations are written down.
6. The branch is ready to merge; the user runs the gate independently before merging.

## 7. Never
- Never fabricate, estimate, round up or "typical-value" a metric.
- Never weaken, skip or delete a failing test to make a gate pass.
- Never commit .env, keys, tokens, real personal data, raw model prompts with user data, or
  large binaries (snapshots, model weights).
- Never run terraform apply/destroy, gcloud delete commands, or destructive git/docker commands.
- Never scrape article bodies from news sites.
- Never add a write, delete, network-egress or code-execution tool to the agent.

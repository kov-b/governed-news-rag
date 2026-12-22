# ADR-000: Record Architecture Decisions

- **Status:** accepted
- **Date / author:** 2026-12-09 · repository maintainer

## Context and constraints
`gdelt-intel-rag` spans 11 engineering phases across data ingestion, retrieval tuning, stateless MCP tooling, bounded LangGraph orchestration, semantic caching, governance drills, and Cloud Run deployment. Future maintainers and reviewers need traceable rationale for every significant architectural, model, security, and operational choice without re-reading git history or source code.

## Decision drivers and non-goals
- Capture the *why*, concrete options evaluated, empirical measurements (with `[src:...]` tags where applicable), consequences, and explicit revisit triggers.
- Follow a lightweight, immutable-numbered Markdown convention under `docs/adr/ADR-NNN-<slug>.md`.
- Non-goal: heavyweight external architecture boards or duplicating low-level step logs stored in `docs/worklog/`.

## Options considered (with measurements and src tags where empirical)
1. **Inline comments & README prose only:** Zero extra files, but decisions scatter across code and get overwritten during refactors.
2. **External wiki / issue tracker:** Rich formatting, but disconnected from code reviews, git branches, and `scripts/claims.py` verification.
3. **Repository-native Markdown ADRs (`docs/adr/ADR-NNN-<slug>.md`):** Version-controlled alongside code, reviewed in PRs, and machine-verified by `scripts/claims.py`.

## Chosen option and rationale
Option 3 — store Architecture Decision Records as numbered Markdown files in `docs/adr/` using `docs/templates/adr.md`. Every ADR begins as `proposed` and transitions to `accepted` upon human sign-off or `superseded by ADR-NNN` when replaced.

## Security and privacy consequences
- ADRs must never contain secrets, personal identifiers, or raw restricted tenant data.
- Security-relevant decisions explicitly record threat impacts and invariants affected (`S1`–`S13`).

## Reliability and performance consequences
- None directly; establishes governance and clarity for reliability/performance trade-offs in `ADR-001` onward.

## Cost and operational consequences
- Negligible authoring cost (~15 minutes per decision); prevents costly rework when revisiting stack choices in later phases.

## Reversibility and migration path
- Reversible at any time by superseding an ADR with a new numbered ADR (`superseded by ADR-NNN`). Never rewrite historical decision records silently.

## Validation plan and evidence
- Presence of `docs/adr/ADR-000-record-architecture-decisions.md` and `docs/templates/adr.md`.
- `scripts/claims.py verify` passes on all ADRs containing numeric claims.

## Revisit trigger and owner
- **Trigger:** Any change to documentation structure or repository layout (`§S9`).
- **Owner:** Project maintainer.

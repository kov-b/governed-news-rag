---
description: Start a phase - load context, create the branch, and produce the Implementation Plan.
---
# /phase-start <N>
1. Read AGENTS.md, docs/progress.md, docs/deviations.md and docs/PROJECT_SPEC.md §P<N>
   (plus any §S sections it references). Read the last Engineering Log entry.
2. Confirm the previous phase is marked "gate passed" in docs/progress.md. If not, stop and say so.
3. Run `git status`; the tree must be clean. Create branch `phase-<N>-<slug>` from main.
4. Verify the versions of any library this phase introduces (installed source or official docs).
   List any spec item that looks outdated and propose a deviation.
5. Produce an Implementation Plan artifact with these headings:
   Goal · Acceptance criteria → planned evidence (table) · Sub-steps (numbered N.1, N.2 …) ·
   Files to create/change · Commands · Tests to add · Data/artifacts produced (paths) ·
   Documentation to write · Risks and mitigations · Human tasks I need from the user · Open questions.
6. Stop and wait for approval.

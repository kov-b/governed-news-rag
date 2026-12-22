---
description: Write the end-of-phase Engineering Log entry and Learning Note.
---
# /log-phase <N>
1. Collect: all Step Notes for this phase, Debug Journal entries, ADRs, results JSON, gate output.
2. Append an entry to docs/engineering_log.md using docs/templates/engineering_log_entry.md.
   Entry number = previous + 1. Every number has a [src:...] tag. Include before → after tables.
3. Write docs/learning/phase-<NN>-<slug>.md using docs/templates/learning_note.md. Explain each
   concept so the user could teach it: plain-language definition, why it matters here, where it
   lives in the code (file:function), the parameters we chose and why, a worked example with our
   data, pitfalls, and 5 self-check questions with answers.
4. Add 2–4 resume-bullet candidates (XYZ form, src-tagged) to the entry's section 14.
5. Update CHANGELOG.md and BENCHMARKS.md if metrics changed.
6. Run `uv run python scripts/claims.py verify docs/engineering_log.md docs/learning/*.md BENCHMARKS.md`.
7. Commit `docs(p<N>): engineering log entry #<NN> and learning note`.

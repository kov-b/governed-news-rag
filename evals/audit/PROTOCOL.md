# Can the final test be believed? What was fixed before the audit

Written on 31 December 2026, before the answers were read for this audit.

**The claim.** "The app got 209 of 212 questions right" ([README](../../README.md), result `test__2026-12-22T23-26-14Z`).

**Who looks.** The [exam auditor](https://github.com/kov-b/graha-gati/tree/main/exam-auditor) of the sister project, used through its Skill. Claude wrote the app's code, the questions, this audit and the auditor.
Another Claude model was the judge. So this is a check of our own work by its own family, and no outside opinion.

**What was known before.** Three kinds of invented wrong answers pass the grader for numbers: one that denies the figure, one that gives it to another record, one with a wrong date beside it. About 15 of the
saved answers had been seen while that was tried.

**What counts as a finding.** Only what code can repeat: words that stand in a saved answer or a question, or an answer that the grader really passes or fails. A fault of the grader that no saved answer used is
reported, and doesn't change the number.

**What happens to the claim.** A verdict that is shown to be wrong is taken off, or added, one by one. The new number is published beside the old one, whichever way it moves. The old result file stays as it is.

**The repair.** The grader returns "not sure" for such answers, so that the judge decides. Every saved answer is then graded again into a new file. If one that code had passed now needs the judge, that costs money and
is asked for first.

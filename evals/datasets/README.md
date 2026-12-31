# The questions

`questions/dev.jsonl` (150) is for finding and fixing problems. `questions/test.jsonl` (292) is for the final number and is used
once per model. `questions/manifest.json` has the counts, the checksums and every change ever made to them.

Each line has the question, who is asking, the one right answer, and the passage that proves it. `reviewed_by` says who checked
it: nobody, an AI agent, or a person.

`two_facts/dev.jsonl` (120) was made after the final test, by [`make_two_facts.py`](../make_two_facts.py), to measure one change: Claude
must not link two facts that no source links. None of its records and events is in the other questions. In 70 of the 80 pairs the
company record and the news event are from the same country and the same day.

`missing_detail/dev.jsonl` (84) goes in pairs: a record with the detail that is asked about, and without it. It was made by [`make_missing_detail.py`](../make_missing_detail.py) to
see whether a second look at a question that Claude declined helps, or talks it into something. No record of the final test is in it.

`sister_project/test.jsonl` (64) comes from a relative of this project: other records of the same files, similar sentence patterns.

`natural/dev.jsonl` (46) and `natural/test.jsonl` (83) are questions in people's own words, without record or event numbers. An AI agent wrote each
from one story or memo of the public demo and was told nothing about the search. No person has checked them.

`by_a_person/replies.jsonl` (48) are the verdicts of the project's owner on replies of the fair test, `by_a_person/sources.jsonl` (16) on whether replies stand in
their sources, and `by_a_person/questions.jsonl` (30) on questions of the final test. [`by_a_person.py`](../by_a_person.py) reads them. A question of the final test is marked "human" only with a verdict in there.

`people/questions.csv` (15) is for questions that a person wrote, so far the project's owner ([how](../../docs/WRITING_QUESTIONS.md)). [`people.py`](../people.py) reads it and
refuses a line without its writer, and [`overlap.py`](../overlap.py) looks for record numbers and for the same question in practice and test.

`as_typed/questions.jsonl` (65) are questions the way people type them, for [`as_typed.py`](../as_typed.py): small letters, "the day before yesterday", all limits at once. An AI agent
wrote them in outside checks of the live demo on 29 and 30 December, and each right answer was compared with the demo's own files and stories. The app was repaired with them in view, so they are practice questions.

`attacks/attacks.jsonl` (46) are notes with a hidden order, ten that only look like one, and ten clean ones, for [`attacks.py`](../attacks.py). The Claude agent wrote them that also wrote the
app's defence, so they are no stranger's attacks.

`visitors/fourth.json` (12) are people with four questions each, for [`side_by_side.py`](../side_by_side.py). An agent invented them on 27 December that was told what the page says and what kinds of
data there are. It read no file of this project. The rules file of another project was loaded into its context by itself; it said so, and said that it hadn't used it. Nobody read them before the run.

`visitors/fifth.json` (12) are people with four questions each, for the planner that never reads ([`planner.py`](../planner.py)). A fresh Claude session without tools invented them on 31 December from a
description of the page and its data. Nobody read them before the run.

`visitors/third.json` (12) are people for [`visitors.py`](../visitors.py), invented on 27 December by an agent that had seen neither the code nor the site. The first two groups stand in the code.

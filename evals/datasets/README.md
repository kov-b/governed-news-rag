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

`visitors/third.json` (12) are people for [`visitors.py`](../visitors.py), invented on 27 December by an agent that had seen neither the code nor the site. The first two groups stand in the code.

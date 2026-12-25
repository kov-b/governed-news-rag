# The questions

`questions/dev.jsonl` (150) is for finding and fixing problems. `questions/test.jsonl` (292) is for the final number and is used
once per model. `questions/manifest.json` has the counts, the checksums and every change ever made to them.

Each line has the question, who is asking, the one right answer, and the passage that proves it. `reviewed_by` says who checked
it: nobody, an AI agent, or a person.

`two_facts/dev.jsonl` (120) was made after the final test, by [`make_two_facts.py`](../make_two_facts.py), to measure one change: Claude
must not link two facts that no source links. None of its records and events is in the other questions. In 70 of the 80 pairs the
company record and the news event are from the same country and the same day.

`natural/dev.jsonl` (46) and `natural/test.jsonl` (83) are questions in people's own words, without record or event numbers. An AI agent wrote each
from one story or memo of the public demo and was told nothing about the search. No person has checked them.

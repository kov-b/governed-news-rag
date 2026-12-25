# Results

One file per run, never edited afterwards. `records/` has every question, answer and verdict of that run.

- `search__dev__...` runs use no model. They only measure whether search finds the right source.
- `dev__...` and `test__...` runs are the full evaluation on Claude.
- `support__...` runs judge the saved answers of a run again, after the judge had been corrected. No question was asked twice.
- `handcheck__...` is a person's verdict on 40 of those answers, given without knowing the judge's.
- `visitors__first__...` and `visitors__second__...` are conversations with simulated visitors, on the data of the public demo. The first group
  was for finding faults, the second was the test. `visitors__nothing__...` was the first try, on the data of the evaluation.
- `two_facts__...` runs ask 120 questions that were made after the final test.
- `compare__...` puts two runs, or two setups of one run, side by side, question by question.
- `replay__...` runs put saved answers through newer code, to show what it changes. No model is asked.
- `rounds__...` puts three rounds of the practice questions together. Two of them were never saved, so it holds what their logs say.
- `natural__...` runs ask in people's own words and look only at what search finds. The documents use those from 22:22 on: they rank twelve passages, as the
  agent does, and `told_what_it_is_about` searches as the app does once Claude has told files from news. The earlier ones lack that, and the first four ranked
  all twenty. `natural__dev__2026-12-25T17-56-35Z` is a change that was tried and dropped.
- `care__rehearsal__...` tries the look for somebody in danger on messages by an agent that knew none of its rules.
- `load__...` says how many people one container can answer, with a stand-in for Claude.
- `history/` holds six runs of earlier versions, on Gemini, that the documents quote. Five of them used an older and easier to
  misjudge set of questions, so don't compare them with newer ones.

# Results

One file per run, never edited afterwards. `records/` has every question, answer and verdict of that run.

- `search__dev__...` runs use no model. They only measure whether search finds the right source.
- `dev__...` and `test__...` runs are the full evaluation on Claude.
- `support__...` runs judge the saved answers of a run again, after the judge had been corrected. No question was asked twice.
- `handcheck__...` is a person's verdict on 40 of those answers, given without knowing the judge's.
- `replay__...` runs put saved answers through newer code, to show what it changes. No model is asked.
- `history/` holds six runs of earlier versions, on Gemini, that the documents quote. Five of them used an older and easier to
  misjudge set of questions, so don't compare them with newer ones.

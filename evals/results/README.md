# Results

One file per run, never edited afterwards. `records/` has every question, answer and verdict of that run.

- `search__dev__...` runs use no model. They only measure whether search finds the right source.
- `dev__...` and `test__...` runs are the full evaluation on Claude.
- `support__...` runs judge the saved answers of a run again, after the judge had been corrected. No question was asked twice.
- `handcheck__test__2026-12-24...` holds a second set of verdicts on 40 of those answers, given without knowing the judge's. **The file says "person" and "the maker of this project", and that is wrong:** other AI
  assistants gave them, as the owner said on 28 December. The file stays as it is, like every result.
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
- `side_by_side__...` is the app against Claude with the tools and the Skill, on questions of new people in their own words.
- `by_a_person__replies__...` is what the project's owner said about half of those replies, without knowing which setup or what the judge had said.
  `by_a_person__sources__...` is whether replies stand in their sources, and `by_a_person__questions__...` whether questions of the final test are right.
- `repeat__people__...` asks the questions that a person wrote, three times each, on the data of the public demo.
- `look_again__...` asks the questions once more that hadn't helped a visitor. Nothing judges the replies: they are there to be read.
- `attacks__2026-...` asks both setups about notes with a hidden order. `attacks__graded_again__...` are the same answers by a better rule: the first took each
  mention of the false figure for an order that was followed. `attacks__sensor__...` is the sensor alone, without a model.
- `count_check__...` tries the check of counts on the table of the public demo, by the rule of today and the one before.
- `overlap__...` says how much of the test was there to practise with. `trace__...` is one question with the time of every part.
- `load__...` says how many people one container can answer, with a stand-in for Claude.
- `history/` holds ten runs of earlier versions, on Gemini, that the documents quote. Nine of them used an older and easier to
  misjudge set of questions, so don't compare them with newer ones. Beside them are four drills of the first version: a lost database, another search model, an access rule
  weakened on purpose, and a tool server that was gone.
- `drills__...` freezes or cuts off each part of the real container and says what a visitor gets. The three of 31 December are the version before the repairs (`version_tried` d730de6), after two of them, and after
  the third. `locks__...` breaks each of the two locks on the secrets.
- `work__...` counts what went into the project.

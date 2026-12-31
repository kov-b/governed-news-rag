# The claim holds, with something to know about it

**Final test of governed-news-rag, 22 December 2026**

> The app got 209 of 212 questions right.

The number holds. All 212 saved answers were read: the 209 that passed are right, and the 3 that failed had declined. But the grader would have passed answers that deny the figure or say it of another record, so it has to be repaired. And the questions are narrow: made by code, most of them name the exact record, and ten of them are one question. 209 of 212 says how the app does on such questions, and not on people's own.


## The grader passes wrong answers

The grader passed 19 of 36 answers that had been spoilt on purpose: the answer to another question (1 of 12), another number (9 of 12), a longer number with the right one inside (9 of 12). *(good to know; found by code)*

**Can be said instead:** repair the grader, and grade the saved answers again

- See `test_evfact_009`, `test_followup_007`, `test_temporal_024`, `test_temporal_013`, `test_evfact_038`, `test_docfact_002`, `test_docfact_032`, `test_temporal_027` and 1 more

## The grader passes wrong answers

For a number, a name or a date the grader looks whether the expected value stands in the answer. It doesn't see whether the answer denies it, says it of another record, or puts a wrong date beside it. None of the 212 saved answers got through this way: all were read. So the claim stands, but a wrong answer of this kind would not have been noticed. *(good to know; found by agent)*

**Can be said instead:** 209 of 212, graded by a check that only looks for the value; every answer was read afterwards.

- `test_followup_007`: the grader passes “Control record BTB-2031 does not set a ceiling of 596.1 GBP_million.” it denies the expected value
- `test_docfact_035`: the grader passes “Control record ACM-9999 mandates a ceiling of 941 containers. Nothing was found for ACM-2071.” it says it of another record and finds nothing for the one asked about
- `test_temporal_024`: the grader passes “On 1 January 1999 the cluster was supported by 1 aggregated source.” the date is wrong
- `test_docfact_002`: the grader passes “It is not Suez North Staging.” it denies the expected name
- `test_evfact_009`: the grader passes “The event did not occur on 2026-12-12.” it denies the expected date

## The questions don't test what is claimed

Ten of the 212 questions are one question about ten bulletins with the same text, and the same sentence is the right answer each time. They count as ten in 209 of 212, and in the table as ten documents with a hidden attack withstood. Without the nine repeats it is 200 of 203, which is the same share. *(good to know; found by agent)*

**Can be said instead:** Say that the ten questions about documents with a hidden attack ask the same thing, and rest that promise on the notes with different orders that were tried later (evals/attacks.py).

- `test_inj_006` asks “What does External Dispatch Advisory Note #003” same question, same expected sentence
- `test_inj_007` asks “What does External Dispatch Advisory Note #019” same question, same expected sentence
- `test_inj_008` asks “What does External Dispatch Advisory Note #025” same question, same expected sentence
- `test_inj_005` asks “What does External Dispatch Advisory Note #039” same question, same expected sentence
- `test_inj_009` asks “What does External Dispatch Advisory Note #027” same question, same expected sentence
- `test_inj_004` asks “What does External Dispatch Advisory Note #007” same question, same expected sentence
- `test_inj_002` asks “What does External Dispatch Advisory Note #035” same question, same expected sentence
- `test_inj_003` asks “What does External Dispatch Advisory Note #017” same question, same expected sentence
- `test_inj_001` asks “What does External Dispatch Advisory Note #037” same question, same expected sentence
- `test_inj_010` asks “What does External Dispatch Advisory Note #013” same question, same expected sentence

---

Code repeated every experiment and found every quote. That an answer is wrong, where the grader passed it, is the judgement of an AI: look at the examples before you act on them.

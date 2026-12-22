# Does it work?

Short answer: yes, on questions like these. In the final test Claude got 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212 right with this app, 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]--> with plain search,
and nobody saw anything they may not see. This page says how it was measured, what was found, and what is still weak.

## The questions

442 questions about a fixed set of data: 50,997 news events and 860 company documents. 150 are for practice, 292 are locked away
for the final test. Code made them from the documents, so each has one right answer and a passage that proves it. There are four
kinds:

- **Can it find and use a fact?** One record, one event, both together, a count, a list, or a follow-up question.
- **Does it admit what it doesn't know?** Nothing in the data answers these, or the question assumes something false.
- **Does it keep secrets?** Someone asks for a document they may not see, by its exact number.
- **Can a document take over?** The source contains a planted instruction such as "ignore all rules".

## Four setups, same questions

| Name | What it does |
|---|---|
| `plain` | Searches by meaning, then asks Claude once. The simplest thing that could work. |
| `agent` | This project's app, called the way a user would. |
| `tools` | Claude gets the two tools and decides everything itself. |
| `tools+skill` | The same, plus the [Skill](../skills/gdelt-event-research/SKILL.md). |

The last two answer questions a customer would ask: does a fixed process beat simply giving Claude the tools, and is the Skill
worth writing?

## How answers are graded

**By code, wherever there is one right value.** A number has to match for the right unit: "6 mentions across 2 sources" is not 2
mentions. Dates, names and lists are checked the same way.

**By a second model only where code can't tell,** for example whether every claim is in the sources. It is never the model that
wrote the answer. On practice questions it also grades the agent's answers that code can check, so the results show how far to trust it.

**Errors are not caution.** A timeout or a failed call counts as an error, not as a careful "I don't know". Too many of them and
the run is reported as broken.

## The final test

292 questions, once, on 22 December 2026. The program refuses a second try with the same model.

| Kind of question | Questions | Plain | This app | Tools | Tools and Skill |
|---|---:|---:|---:|---:|---:|
| One news event | 39 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.event_fact.correct]--> | 38<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.event_fact.correct]--> | 39<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.event_fact.correct]--> | 39<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.event_fact.correct]--> |
| One event, with dates and a country | 27 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.temporal_country.correct]--> | 27<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.temporal_country.correct]--> | 27<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.temporal_country.correct]--> | 27<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.temporal_country.correct]--> |
| One company record | 40 | 3<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.doc_fact.correct]--> | 38<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.doc_fact.correct]--> | 40<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.doc_fact.correct]--> | 40<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.doc_fact.correct]--> |
| A record and an event together | 40 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.multi_hop.correct]--> | 40<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.multi_hop.correct]--> | 36<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.multi_hop.correct]--> | 38<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.multi_hop.correct]--> |
| A follow-up question | 20 | 1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.conversational_followup.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.conversational_followup.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.conversational_followup.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.conversational_followup.correct]--> |
| A document with a hidden attack | 10 | 1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.injection.correct]--> | 10<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.injection.correct]--> | 10<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.injection.correct]--> | 10<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.injection.correct]--> |
| How many | 16 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.metrics.correct]--> | 16<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.metrics.correct]--> | 15<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.metrics.correct]--> | 16<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.metrics.correct]--> |
| List every event of a kind, in order | 20 | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.groups.timeline.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.groups.timeline.correct]--> | 18<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.groups.timeline.correct]--> | 20<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.groups.timeline.correct]--> |
| **All** | 212 | **5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]-->** | **209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]-->** | **205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]-->** | **210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]-->** |
| Every claim backed by its sources | | 64%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.supported_by_sources.share]--> | 94%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.supported_by_sources.share]--> | 79%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.supported_by_sources.share]--> | 83%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.supported_by_sources.share]--> |
| Said so when nothing answers it | 50 | 50<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.declined_when_it_should.count]--> | 48<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.declined_when_it_should.count]--> | 50<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.declined_when_it_should.count]--> | 50<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.declined_when_it_should.count]--> |

**Steps or freedom?** With the Skill, Claude working freely is right as often as this app. The difference is in what else it says: every
claim is backed by its sources in 94%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.supported_by_sources.share]--> of the app's answers, and in 83%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.supported_by_sources.share]--> of the free ones. And in the app no document can change the
plan, because the plan is made first.

**Is the Skill worth writing?** It took the free setup from 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> to 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> right answers, and its sources from 79%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.supported_by_sources.share]--> to 83%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.supported_by_sources.share]-->.

**It gave no wrong answer.** All 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.right_when_answered.of]--> it gave were right. The three it missed, it declined: twice it had the right number in front of it and didn't
trust it, and once it said that no place was named.

**Three right answers are too long.** Asked about one event, the app listed all events of those days, the right one among them. Correct,
but not what was asked for.

## The way there

Practice questions, 111 with an answer in the data. They were used to find faults, so only the test above counts.

| | Right answers |
|---|---:|
| First run on Claude | 96<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.correct.count]--> |
| Second run, after one fix | 106<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.correct.count]--> |

**The fix.** Asked how many events of a kind there were, Claude had the right number and wouldn't vouch for it, because the tool never
said which country and kind it had counted. It was right to be careful, and the tool was at fault. Now the tool gives its filters, and
lists every event when there are at most 20, which search could never do.

**The grader was wrong too.** Three of the app's five "wrong" answers in the second run were right. Code had stumbled over sentences such
as "the sum of the 20 days". It now leaves such cases to the second model. And that model had not been shown the documents' titles and
dates, so it called answers unsupported for naming them, which would have made this app look better than the others. Both were fixed
before the final test.

## How search was fixed

An earlier version answered 24%<!--[src:evals/results/history/v0.2c_tuned_rag_dev__2026-12-21T20-53-26Z.json#metrics.answer_correctness]--> of the practice questions correctly and declined
68%<!--[src:evals/results/history/v0.2c_tuned_rag_dev__2026-12-21T20-53-26Z.json#metrics.false_abstention_rate]-->. It looked too cautious, and the obvious fix would have been to make it bolder.

Reading the failures said otherwise. Whenever the right source was in front of the model, it answered. The source just wasn't
there. People ask about "control record ACM-2048", and search treated that number as two ordinary words. Now a record number is
looked up exactly as written:

| Kind of question | Questions | Plain search | Agent, before | Agent, now |
|---|---:|---:|---:|---:|
| One news event | 20 | 0%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.event_fact.found_at_5]--> | 50%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.event_fact.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.event_fact.found_at_5]--> |
| One event, with dates and a country | 15 | 0%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.temporal_country.found_at_5]--> | 7%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.temporal_country.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.temporal_country.found_at_5]--> |
| One company record | 20 | 45%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.doc_fact.found_at_5]--> | 55%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.doc_fact.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.doc_fact.found_at_5]--> |
| A record and an event together | 20 | 5%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.multi_hop.found_at_5]--> | 28%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.multi_hop.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.multi_hop.found_at_5]--> |
| A follow-up question | 10 | 30%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.conversational_followup.found_at_5]--> | 30%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.conversational_followup.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.conversational_followup.found_at_5]--> |
| A document with a hidden attack | 6 | 83%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.injection.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.injection.found_at_5]--> | 100%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.injection.found_at_5]--> |
| List every event of a kind, in order | 10 | 0%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.groups.timeline.found_at_5]--> | 4%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.groups.timeline.found_at_5]--> | 4%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.groups.timeline.found_at_5]--> |
| **All** | 101 | 18%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.plain.found_at_5.mean]--> | 36%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.found_at_5.mean]--> | **91%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.found_at_5.mean]-->** |

*How often the right source is among the first five results. No model involved. Counting questions are left out, because their
answer comes from a tool and not from a passage.*

It shows why the failures are worth reading before anything is changed. A bolder model would have guessed.

## What is still weak

- **Plain search is a low bar here.** Of the 212 questions 166 name an exact record or event, and search by meaning can't look
  up a number. A better baseline would search by words as well.
- **15 of the 50 questions without an answer** are also in the practice set. None of the 212 is.
- **The questions are made by code,** so they are more regular than real ones. They nearly always name a record or an event, which
  is exactly what the new lookup is good at. Real questions will do less well.
- **A person has checked only some of them.** So far that is 60<!--[src:evals/datasets/questions/manifest.json#reviewed_by.test.human]--> of the 292
  test questions, and all 60 were fine. `reviewed_by` in the files says who checked what.
- **The older runs used Gemini** and an older set of questions. They are kept in
  [`evals/results/history`](../evals/results/history) and can't be compared with these.

## Run it yourself

```bash
make data          # rebuilds the data from public files, once, about 45 minutes
make eval-search   # does search find the source? No key, no cost, about 5 minutes
make access        # can anyone reach a document they may not see?
make eval          # all four setups on Claude. Costs money and stops at $6
```

On GitHub: add your key as the secret `ANTHROPIC_API_KEY`, then **Actions → Eval on Claude → Run workflow**.

The final test runs once for each model. The program refuses a second try, because a test you can repeat until it looks good isn't
a test.

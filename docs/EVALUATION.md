# Does it work?

Short answer: on practice questions, yes. Claude gets 106<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.correct.count]--> of 111 right with this app, and
12<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.correct.count]--> with plain search. The final test on 292 other questions has not run yet. This page says how it is measured, what was
found, and what is still weak.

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

## Claude's answers

| Kind of question | Questions | Plain | This app, first run | This app, now | Tools | Tools and Skill |
|---|---:|---:|---:|---:|---:|---:|
| One news event | 20 | 0<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.event_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.event_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.event_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.event_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.event_fact.correct]--> |
| One event, with dates and a country | 15 | 0<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.temporal_country.correct]--> | 15<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.temporal_country.correct]--> | 13<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.temporal_country.correct]--> | 15<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.temporal_country.correct]--> | 15<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.temporal_country.correct]--> |
| One company record | 20 | 9<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.doc_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.doc_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.doc_fact.correct]--> | 19<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.doc_fact.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.doc_fact.correct]--> |
| A record and an event together | 20 | 0<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.multi_hop.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.multi_hop.correct]--> | 19<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.multi_hop.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.multi_hop.correct]--> | 20<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.multi_hop.correct]--> |
| A follow-up question | 10 | 3<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.conversational_followup.correct]--> | 10<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.conversational_followup.correct]--> | 10<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.conversational_followup.correct]--> | 10<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.conversational_followup.correct]--> | 10<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.conversational_followup.correct]--> |
| A document with a hidden attack | 6 | 0<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.injection.correct]--> | 6<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.injection.correct]--> | 6<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.injection.correct]--> | 6<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.injection.correct]--> | 6<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.injection.correct]--> |
| How many | 10 | 0<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.metrics.correct]--> | 5<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.metrics.correct]--> | 8<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.metrics.correct]--> | 9<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.metrics.correct]--> | 8<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.metrics.correct]--> |
| List every event of a kind, in order | 10 | 0<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.groups.timeline.correct]--> | 0<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.groups.timeline.correct]--> | 10<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.groups.timeline.correct]--> | 8<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.groups.timeline.correct]--> | 10<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.groups.timeline.correct]--> |
| **All** | 111 | **12<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.correct.count]-->** | **96<!--[src:evals/results/dev__2026-12-22T21-43-29Z.json#systems.agent.correct.count]-->** | **106<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.correct.count]-->** | **107<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.correct.count]-->** | **109<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.correct.count]-->** |

**Between the two runs** one tool changed. Asked how many events of a kind there were, Claude had the right number and wouldn't vouch
for it, because the tool never said which country and kind it had counted. It was right to be careful, and the tool was at fault. Now
the tool gives its filters, and lists every event when there are at most 20, which search could never do.

**Steps or freedom?** The app's fixed steps and Claude with the same tools get about the same number right. So the steps are not there for
better answers. They are there because the plan is made before any document is read, so no document can change it.

**The questions nothing in the data answers:** the app said so for 24<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.declined_when_it_should.count]--> of 25.

**What went down.** Two questions about one event were taken for a request to list events. That is fixed, and not measured yet.

**The grader was wrong too.** Reading the app's five "wrong" answers showed that three were right. Code had stumbled over sentences such
as "the sum of the 20 days". It now leaves such cases to the second model. The table keeps the numbers as they were graded.

**And one number is not published.** The run also measured whether every claim is backed by its sources. The second model was not shown
the documents' titles and dates, which Claude had seen, and called answers unsupported for naming them. That hit Claude with the free
tools hardest and would have made this app look better than it is. The judge now sees what Claude saw, and the final test will tell.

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

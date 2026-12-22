# Does it work?

Short answer: search now finds the right source for 91%<!--[src:evals/results/search__dev__2026-12-22T14-44-09Z.json#systems.agent.found_at_5.mean]--> of the practice questions, up from 36%<!--[src:evals/results/search__dev__2026-12-22T14-50-36Z.json#systems.agent.found_at_5.mean]-->. How often
Claude then gives the right *answer* is the next measurement. This page says how it is measured, what was found, and what is still
weak.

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

## What was found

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

- **Lists of events.** Asked for every protest in a country, search returns the most similar events, not all of them. This needs a
  tool that lists events, not better search.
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

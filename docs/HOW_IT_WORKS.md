# How it works

One question, followed from start to finish.

> An analyst at Acme Corp asks: "What ceiling does control record ACM-2048 set, and what happened in Belgium on 13 December?"

```mermaid
flowchart LR
    A[Person, signed in] --> B[API]
    B --> C[Agent]
    C -- "short-lived token,<br/>only this person's rights" --> D[MCP server]
    D --> E[(PostgreSQL<br/>news events and<br/>company documents)]
    C --> F[Claude]
    G[Claude Code or any<br/>other MCP client] --> D
```

1. **Sign in.** The token says who is asking: company, role, user. Nothing later can change that, not the question and not the
   model. ([`auth/`](../src/gdelt_intel/auth))
2. **Plan.** Claude reads the question, code checks what it read, and the tool calls are fixed. No document has been read yet, so no document
   can influence the plan. ([`agent/steps/plan.py`](../src/gdelt_intel/agent/steps/plan.py))
   One kind of question takes a short cut here. "Is any Busan limit above 900 tonnes?" needs every limit, and a search brings a few. So code
   reads all that this person may read, compares them, and answers without Claude. It does so only where it knows every word of the
   question, and only for limits written as in this demo's files. ([`agent/limits.py`](../src/gdelt_intel/agent/limits.py))
3. **Search.** Three searches run together: by meaning, by words, and by exact record number. The access rule is part of each
   SQL statement, so a forbidden passage is never fetched. ([`retrieval/`](../src/gdelt_intel/retrieval))
4. **Rank.** A small model on the CPU puts the best passages first. A passage with the exact record number stays on top.
5. **Write.** Claude gets the passages, marked as untrusted text, and returns a typed answer: sentences, each with the IDs of its
   sources, or a statement that the evidence is missing. ([`llm/claude.py`](../src/gdelt_intel/llm/claude.py))
6. **Check.** Plain code compares every cited ID with what was really found and allowed. A sentence without a valid source is
   removed, and so is one with a figure, a date or a record number that no source has. A count has to be [that of the country, day or kind](../src/gdelt_intel/agent/counts.py) which the sentence names. Not looked at are figures written as words,
   one or two digits without a unit, and what a sentence denies. Only now does text reach the person. Whether a
   sentence says the same as its source is beyond code. That is [measured](EVALUATION.md#do-the-answers-stick-to-their-sources) instead.
   ([`agent/guardrails.py`](../src/gdelt_intel/agent/guardrails.py))

## The two tools

| Tool | For | Example |
|---|---|---|
| `hybrid_search` | what happened, what a document says | "What does ACM-2048 say?" |
| `query_event_metrics` | how many, how much, trends, and all events of a kind | "How many protests were there in France last week?" |

They live in an [MCP server](../src/gdelt_intel/mcp_server) that keeps no session. The list of tools is pinned by a hash, so a
changed description is noticed before it is used. The server also hands out a
[Skill](../skills/gdelt-event-research/SKILL.md), a page that teaches Claude when to use which tool.

## Decisions worth explaining

**A fixed agent, not a free one.** The agent follows the same steps every time. That makes it predictable and easy to defend,
but it can't try a second idea. Asked "What does ACM-2048 say, and what happened in Belgium that week?", it can't look the week up, because
the date stands in the document and a document may not decide what is searched for. It says so, and the person can ask again with the date. The evaluation therefore also runs Claude with the same tools and no fixed steps, to see what that
safety costs. ([results](EVALUATION.md))

**And a second lane, where it is free.** With `FREE_LANE_ENABLED=true` only records, counts, complete lists and a visitor's own document take the fixed steps. Any other question goes to Claude with the same two tools, and Claude may search again after it has read. It gives each sentence with
the words of the source that prove it, and code looks for these words there. A sentence that doesn't hold goes back once, and then it is taken out. ([`agent/steps/freely.py`](../src/gdelt_intel/agent/steps/freely.py), [what it is worth](EVALUATION.md#two-lanes))

**Follow-ups without a memory.** The public demo keeps no conversations. So the page sends the visitor's last three questions along,
and Claude first writes the new one out in full: "And the day before?" becomes "What happened in Japan on 2 December 2026?" From there
on it runs like any single question. Code checks that no record number got lost or was made up. Claude is given the earlier questions
and never the earlier answers: an answer repeats what stands in documents, and an order planted there could otherwise steer the next search. In the free lane it does get them, because there a document may be read before a search anyway.

**A document of the visitor's own.** In the demo you can bring one along and see for yourself who gets it. It is sent with each question, and
never stored. The tool server cuts it into pieces and asks the database which of them this person may read, by the same rule as for every
file. It sends back references without the text, and the app, which has the text, looks them up. From there on they are passages like any
others: ranked with the rest, checked for orders, given to Claude as untrusted text, and named as a source. The day and the place in a
question don't hide the document. ([`retrieval/own.py`](../src/gdelt_intel/retrieval/own.py), [what protects it](../SECURITY.md#a-document-that-a-visitor-brings-along))

**PostgreSQL for everything.** Vectors, text search, access rules and the audit log share one database. A separate vector
database might search faster, but then the access rule would have to be right in two places.

**Claude behind a small interface.** `LLMClient` has two methods. Claude is the default. Gemini and a local model also fit, which
made it possible to compare them and lets the tests run without any model.

**Haiku writes, Sonnet grades.** Questions like these need care more than depth, so the smallest model gets the first try. A
larger one checks it, because a model shouldn't grade its own work.

**Saying no is a feature.** The agent declines when the search finds nothing close, when the model says the evidence is missing,
and when no cited source holds up. The reason is recorded each time, so a cautious system can be told apart from a broken one.
When Claude declines although the record that the question names was found, it is asked once more, [and only once](EVALUATION.md#when-claude-says-no-and-has-the-answer).

**The public demo is one container.** Its data never changes and nothing is kept, so it needs no servers around it.
[What protects it, and what a customer would need instead](HOSTING.md)

## Working with customers

[`onboarding/`](../onboarding) is what you'd use on the first day with a new customer: read their files (Markdown, HTML, Word,
PDF), take out personal data, load them, then try the customer's own questions.

```bash
uv run python -m onboarding.cli demo-folder --out-dir /tmp/fintech
uv run python -m onboarding.cli ingest --tenant-id fintech --display-name Fintech --source-dir /tmp/fintech
uv run python -m onboarding.cli check --tenant-id fintech --questions /tmp/fintech/questions.csv
```

The last command reports which questions found the right document and whether anyone was shown something they shouldn't see. When a
user marks an answer as wrong, it can be turned into a test
([`feedback_triage.py`](../onboarding/feedback_triage.py)).

## Where things are

| You want to... | Look at |
|---|---|
| follow a question from the door to the reply | [`api/runs.py`](../src/gdelt_intel/api/runs.py), then [`agent/graph.py`](../src/gdelt_intel/agent/graph.py) |
| change one step of the agent | [`agent/steps/`](../src/gdelt_intel/agent/steps), one file each, in this order: guard, follow_up, cache, intent, limits, plan, tools, biggest, rank, grade, answer, finish |
| see what Claude is told | [`agent/steps/prompts.py`](../src/gdelt_intel/agent/steps/prompts.py) |
| understand who may read what | [`retrieval/access.py`](../src/gdelt_intel/retrieval/access.py), [`db/migrations/0001_init.sql`](../db/migrations/0001_init.sql), [`db/rls.py`](../src/gdelt_intel/db/rls.py) |
| add a tool | [`mcp_server/tools.py`](../src/gdelt_intel/mcp_server/tools.py), its rules in [`policy.py`](../src/gdelt_intel/mcp_server/policy.py), then run [`scripts/generate_tools_lock.py`](../scripts/generate_tools_lock.py) |
| use another model | [`llm/factory.py`](../src/gdelt_intel/llm/factory.py) and one setting |
| know why it is built like this | [Decisions](DECISIONS.md) |
| call it from a program | [For developers](API.md) |
| build something like it | [Patterns](PATTERNS.md) and [one file to copy](../examples/permission_aware_rag) |

## The work behind it

| | |
|---|---|
| **Real news** | 105,843<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#data.reports_read_from_gdelt]--> reports from 30<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#data.days]--> days of GDELT, put together into 50,997<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#data.news_events]--> events |
| **Company files** | 860<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#data.company_documents]-->: US government notices, World Bank reports and invented memos, with 40 planted attacks among them |
| **Tests** | 1,636<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#tests.python]--> in Python and 53<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#tests.in_a_browser]--> in a real browser. All of them run on every change |
| **Questions written to test it** | 866<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#questions.all]-->, and 292<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#questions.count]--> of them were locked away until the final test |
| **Replies by Claude, kept with their verdicts** | 4,868<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#kept_from_claude.replies]--> from 32<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#kept_from_claude.runs]--> runs, [every one open to read](../evals/results/records) |
| **Attempts to reach a secret** | 2,160<!--[src:evals/results/access__2026-12-26.json#probes]-->, and none got through |
| **Result files of all measurements** | 132<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#results_files]-->. None is ever changed, also where a number got worse |
| **Repairs** | 71<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#history.repairs]--> of 239<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#history.changes]--> changes mend something, each in a commit of its own. 20<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#history.pull_requests_merged]--> pull requests went in, each after every test had run on GitHub |

The live demo carries 3,000<!--[src:evals/results/work__2026-12-31T23-03-02Z.json#data.stories_in_the_demo]--> of the events, 100 for each day, so that it starts in seconds. [A script counts all this](../evals/count_work.py).

## What was tried, and what became of it

All but the last were held against the version without them, on the same questions. Known answers decided, or a judge who doesn't know which reply is whose. What didn't win isn't in the app, and its numbers are here all the same.

| Tried | What came out | Today |
|---|---|---|
| A rule for Claude: quote what proves a sentence, and add nothing | every claim backed in 10<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.better]--> answers more and 0<!--[src:evals/results/compare__two_facts__2026-12-24T03-09-28Z.json#every_claim_backed.worse]--> fewer | [in the app](EVALUATION.md) |
| One page of instructions, a Skill, for Claude with free tools | 210<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.after.count]--> right answers instead of 205<!--[src:evals/results/compare__test__tools-tools+skill__2026-12-24T04-41-39Z.json#right.before.count]-->, which can be chance | [there to copy](../skills), no more is claimed for it |
| Two lanes: fixed steps for records and counts, free Claude for people's own words | helped with 43<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.count]--> questions of 48<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.of]--> instead of 21<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.helped.count]--> | [in the app](../evals/TWO_LANES.md), against our own first design |
| The same on the Claude Agent SDK | helped with 39<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.helped.count]-->, and few of its sources held | an example |
| A planner that never reads what it finds, so that no document can lead it | 13<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#compared.planner_after_agent.helped.better]--> replies better, 5<!--[src:evals/results/side_by_side__where_nothing_broke__2026-12-31T07-12-33Z.json#compared.planner_after_agent.helped.worse]--> worse, at four times the price | [not built in](EVALUATION.md#a-planner-that-never-reads) |
| A third tool that lists the main limit of every record, so that nothing is called "the only one" by mistake | 18<!--[src:evals/results/as_typed__ask__2026-12-31T22-49-05Z.json#right.count]--> of 24<!--[src:evals/results/as_typed__ask__2026-12-31T22-49-05Z.json#right.of]--> practice questions right, and 20 were needed. The try before had 21<!--[src:evals/results/as_typed__ask__2026-12-31T22-23-56Z.json#right.count]--> and lost right answers elsewhere | [left out](../evals/TWO_LANES.md#a-third-tool), by the rule that was written down before |
| A repair for company files that the locked questions had suggested | the practice questions didn't support it | [taken out](EVALUATION.md#people-ask-differently): questions that measure must not choose |
| Claude's cache for the fixed part of each request | worked out, not measured | [built in and switched off](DECISIONS.md#7-claudes-cache-is-built-in-and-switched-off) |

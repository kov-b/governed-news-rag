# Governed News RAG

An agent on Claude, and the evaluation that shows where it works and where it doesn't. Ask about world news and your company's own documents: it answers with sources, or says that
the evidence isn't there. Nobody sees another company's documents, however they ask.

**[Try the live demo](https://governed-news-rag-rhlixkdzga-uw.a.run.app)**: press "Ask as both companies". Acme Corp gets its answer, Beta Bank gets
"not enough evidence". Then add a short document of your own and see who can read it. Or do [the three checks](https://governed-news-rag-rhlixkdzga-uw.a.run.app/#check).

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## The problem

A company wants one assistant for public news and confidential files. A chatbot can invent an answer, or quote a file to somebody who may not read it.
Here the database decides who may read what, before Claude is asked. Code then removes every sentence whose source wasn't really found.

## Results

**Nobody saw what isn't theirs.** 0<!--[src:evals/results/access__2026-12-26.json#leaks]--> leaks in 2,160<!--[src:evals/results/access__2026-12-26.json#probes]--> attempts to reach 60<!--[src:evals/results/access__2026-12-26.json#restricted_documents]--> restricted documents. [The database itself applies the rule](db/migrations/0001_init.sql), so
neither a clever question nor a forgotten filter gets round it.

**Asked for a record, an event or a date, it is as right as Claude working freely, for about half the money.** The same model (Claude Haiku 5.5) and the same data, a final test taken once:

| | Right of 212 | US$ for 1,000 questions | Seconds, typical | Seconds, slowest 5% from |
|---|---:|---:|---:|---:|
| **This app:** the steps are fixed before a document is read | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | **0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** | 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> | 12.1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p95]--> |
| Claude with the same tools and [a Skill](skills/gdelt-event-research/SKILL.md), free to decide | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> | 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> | **5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]-->** | 10.2<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p95]--> |
| Claude with the tools alone | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> | 1.51<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.cost_usd_per_1000]--> | 4.8<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p50]--> | 8.3<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p95]--> |

Question by question, 2<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.better]--> only the app got right, 3<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.worse]--> only the other: no difference that this test could show. The fixed steps are cheaper and no document can change them; the free setup is faster.

**In people's own words, Claude working freely is much more helpful.** Twelve invented people asked both setups the same 48 questions. This app helped with 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]-->, Claude with the tools with **45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->**. It says what it can't do and keeps the thread, while the fixed
steps take everything for a search. An AI judged that. The project's owner then read half of it without knowing which was which, and [found the same order but fewer helpful replies](docs/EVALUATION.md#and-what-does-a-person-say): 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.count]--> of 20<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.of]--> against 16<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.count]--> of 22<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.of]-->. Neither showed anybody a file that wasn't theirs. So [our recommendation has changed](docs/FIXED_STEPS_OR_TOOLS.md): begin with Claude and the tools, and keep the fixed steps for questions of known kinds, high volume, and where no document
may have a say.

## What these results don't show

- Code wrote the final test, from 16 sentence patterns, and 14 of them are in the practice questions as well. The visitors are closer to what you will see.
- 166 of the 212 questions name an exact record or event. Plain search can't look one up and got 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]-->, so it isn't in the table. [Counted apart](docs/EVALUATION.md#with-and-without-a-number), this app got all 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.count]--> of the
  46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.of]--> without a number right.
- The final test was taken by the version of 22 December. What changed since has [tests of its own](docs/EVALUATION.md). They found one weakness: asked for a detail that a record lacks, Claude
  invented none in the last run of 42, and in the run before it gave one wrong answer.
- An AI judged part of the answers, and a person [has checked only a small part of that](docs/EVALUATION.md#then-a-person-looked). [Two sentences here said otherwise until 28 December](docs/EVALUATION.md#a-second-ai-and-no-person), and [one published number had to be withdrawn](docs/EVALUATION.md#a-correction).
- It mixes up company files that resemble each other. Of [the first 13 questions that a person wrote](docs/EVALUATION.md#questions-that-a-person-wrote) it got 10<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.right_every_time]--> right in all three rounds and 3<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.never_right]--> in none.
- The two companies are invented, and no real customer has used it. The news is real, from [GDELT](https://www.gdeltproject.org/).

## How it works

```mermaid
flowchart LR
    Q[Question] --> P[Plan]
    P --> S[(PostgreSQL:<br/>access rule in every query)]
    S --> C[Claude writes<br/>from what was found]
    C --> K[Code checks<br/>every source]
    K --> R[Answer with sources,<br/>or an honest no]
```

1. **Plan.** The agent chooses its searches before it reads any document, so no document can influence that.
2. **Search.** By meaning, by words and by exact record number. The access rule is [inside every database query](db/migrations/0001_init.sql).
3. **Answer.** Claude writes from the passages it was given and names the source of every sentence.
4. **Check.** [Code compares each source](src/gdelt_intel/agent/guardrails.py) with what was really found.

Built with Python, the Anthropic SDK, an MCP server, an Agent Skill, LangGraph, PostgreSQL and Google Cloud Run.

## Why it is safe to try

- **It keeps nothing you type.** The demo saves no question, no answer and no document of yours, and [writes none into a log](SECURITY.md#the-rules). There are no accounts, no cookies and no trackers.
- **A document you add is forgotten.** The server looks into it for that one question. [No table, log or file has a word of it afterwards](SECURITY.md#a-document-that-a-visitor-brings-along).
- **The database keeps the secrets, and not the AI.** Whatever Claude is told or talked into, it never had the other company's files.
- **Each of the two locks holds alone.** We [opened them on purpose](SECURITY.md#each-lock-broken-on-purpose), in a copy: with one of them open, 0<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_the_rule_in_the_search.leaks]--> forbidden passages came up. With both open it was 35,005<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_both.leaks]-->.
- **It says so when something breaks.** [Five parts were frozen or cut off](docs/FIRST_VERSION.md#and-todays-version). A visitor gets the right answer or an honest "it's on our side", and never a made-up one.
- **It can only read.** No tool here writes, sends or opens anything, so an order hidden in a document has nothing to call.
- **It can't run up a bill.** There are at most three copies of the demo. Each stops for the day at US$1 or 1,000 questions, and [one visitor gets 100](docs/HOSTING.md).
- **Each of the 19<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#security_rules_with_a_test]--> rules has a test** that fails when somebody breaks it: [the list](SECURITY.md).

What does leave the demo: your question, and the passages that answer it, go to Anthropic, whose AI writes the answer. It [normally deletes them within 30 days](https://governed-news-rag-rhlixkdzga-uw.a.run.app/about).
Google, which runs the demo, keeps a record of visits for 30 days. So please use no real secrets.

## What went wrong first

This is the second version. The first had an agent, a tool server, a cache and 248 passing tests. Each step found more sources than plain search, and each gave fewer right answers:

| The first version | Right source among the first five | Right answers |
|---|---:|---:|
| Search by meaning | 40.8%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> | 33.1%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]--> |
| Also by words, and ranked again | 50.4%<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.recall_at_5]--> | 30.0%<!--[src:evals/results/history/v0.2b_hybrid_rerank__2026-12-09T22-18-02Z.json#metrics.answer_correctness]--> |
| An agent with tools on top | 45.4%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.recall_at_5]--> | 26.2%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.answer_correctness]--> |

What helped was reading the wrong answers one by one. People ask for "record ACM-2048", and search took the number for two ordinary words. [What else it taught](docs/FIRST_VERSION.md), and the [problems an audit found](docs/AUDIT.md).
(Those were other questions, on another model, so these numbers can't be compared with the ones above.)

## Why this approach

- **The access rule is in the database, and not in the prompt.** A prompt can be talked round. A row that was never fetched can't be told.
- **The plan stands before anything is read.** That costs a second idea: if the date stands in the document, the agent can't look that day up. In return no document can send it anywhere.
- **Code checks what code can check.** It is free, instant and gives the same verdict every time. A second model judges only the rest, and a person agreed with it on [13<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#agree.count]--> of 15<!--[src:evals/results/by_a_person__sources__2026-12-29T04-32-12Z.json#agree.of]--> answers](docs/EVALUATION.md#then-a-person-looked).
- **The other way was built as well.** Claude with the same tools and no fixed steps gets the same questions, so the choice rests on numbers. For questions in people's own words they speak against the fixed steps. [All decisions, with their price](docs/DECISIONS.md)

## The work behind it

| | |
|---|---|
| **Real news** | 105,843<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#data.reports_read_from_gdelt]--> reports from 30<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#data.days]--> days of GDELT, put together into 50,997<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#data.news_events]--> events |
| **Company files** | 860<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#data.company_documents]-->: US government notices, World Bank reports and invented memos, with 40 planted attacks among them |
| **Tests** | 1,428<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#tests.python]--> in Python and 53<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#tests.in_a_browser]--> in a real browser. All of them run on every change |
| **Questions written to test it** | 855<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#questions.all]-->, and 292<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#questions.count]--> of them were locked away until the final test |
| **Replies by Claude, kept with their verdicts** | 3,758<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#kept_from_claude.replies]--> from 17<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#kept_from_claude.runs]--> runs, [every one open to read](evals/results/records) |
| **Attempts to reach a secret** | 2,160<!--[src:evals/results/access__2026-12-26.json#probes]-->, and none got through |
| **Result files of all measurements** | 98<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#results_files]-->. None is ever changed, also where a number got worse |

The live demo carries 3,000<!--[src:evals/results/work__2026-12-31T01-58-55Z.json#data.stories_in_the_demo]--> of the events, 100 for each day, so that it starts in seconds. [A script counts all this](evals/count_work.py).

## Run it, or copy the idea

You need Docker, [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
export ANTHROPIC_API_KEY=...
make demo        # a few minutes the first time, then open http://localhost:8000
```

**Or in your own Claude Code,** without an API key and without Docker:

```bash
python3 examples/claude_code/try_it.py && cd news-in-claude-code && claude
```

It signs you in to the public demo as somebody invented and puts the tools and the Skill into one new folder. [What it does](examples/claude_code).

**Three examples to copy**

| | |
|---|---|
| [`examples/claude_code`](examples/claude_code) | The tools and the Skill in your own Claude Code, with one command |
| [`examples/agent_sdk`](examples/agent_sdk) | Two small agents with the same tools, one of them on the Claude Agent SDK |
| [`examples/permission_aware_rag`](examples/permission_aware_rag) | The whole idea in one short file, without a database server |

## Read more

- [Without technical words](docs/FOR_DECISION_MAKERS.md): what it does for a company, and what it doesn't
- [Fixed steps or Claude with tools?](docs/FIXED_STEPS_OR_TOOLS.md) A recommendation for a customer, on one page
- [Technical overview](docs/TECHNICAL_OVERVIEW.md), in the usual terms, for engineers
- [How it works](docs/HOW_IT_WORKS.md), [decisions](docs/DECISIONS.md) and [patterns to reuse](docs/PATTERNS.md)
- [How it was measured, and what is weak](docs/EVALUATION.md)
- [From two companies to 500](docs/SCALING.md)
- [Security](SECURITY.md): each rule with the test behind it, and [how the demo is protected](docs/HOSTING.md)
- [What the first version taught](docs/FIRST_VERSION.md), and [what went wrong on the way](docs/AUDIT.md)
- Missing, and prepared: [five real people](docs/TRY_IT_WITH_PEOPLE.md) and [questions that people wrote](docs/WRITING_QUESTIONS.md)

Built by kov, who set the goals and the rules, with AI coding agents (Google Antigravity, Cursor, Claude Code). [MIT License](LICENSE); [the data](data/README.md) keeps its own licences.

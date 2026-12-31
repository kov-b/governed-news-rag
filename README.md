# Governed News RAG

<picture><source media="(max-width: 600px)" srcset="docs/pictures/hero-phone.svg"><img src="docs/pictures/hero.svg" width="100%" alt="An AI assistant that can keep a secret. 0 of 2,160 attempts reached a secret. 0 of 2,160 answers betray that one exists. 209 of 212 right, and the test itself was audited. US$0.87 for 1,000 questions. The way of a question: a plan that is fixed before anything is read, a database with the access rule in every query, Claude, which writes with sources, and code that checks every source."></picture>

**[Try it live](https://governed-news-rag-rhlixkdzga-uw.a.run.app)** · [Three checks for doubters](https://governed-news-rag-rhlixkdzga-uw.a.run.app/#check) · [Advice for a customer, one page](docs/FIXED_STEPS_OR_TOOLS.md) · [Without technical words](docs/FOR_DECISION_MAKERS.md) · [Code to copy](#run-it-or-copy-the-idea)

An agent on Claude that answers from world news and a company's own files. It names its sources, or says that the evidence isn't there. Press **"Ask as both companies"** on the live page: one gets its answer, the other gets "not enough evidence".

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## The problem

A company wants one assistant for public news and confidential files. A chatbot can invent an answer, or quote a file to somebody who may not read it.
Here the database decides who may read what, before Claude is asked. Code then removes every sentence whose source wasn't really found.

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
2. **Search.** By meaning, by words and by exact record number, with the access rule [inside every query](db/migrations/0001_init.sql).
3. **Answer.** Claude writes from the passages it was given and names the source of every sentence.
4. **Check.** [Code compares each source](src/gdelt_intel/agent/guardrails.py) with what was really found.

**Built with** Claude through the Anthropic SDK, an MCP server and an Agent Skill, LangGraph, FastAPI, PostgreSQL with pgvector and row-level security, hybrid search with reranking, Redis, OpenTelemetry, Docker, Terraform,
GitHub Actions and Google Cloud Run. [Every decision, with its price](docs/DECISIONS.md)

## The hard parts

A chatbot over documents takes an afternoon. These took the time:

| The question | What we did | What it showed |
|---|---|---|
| **Can it keep a secret?** | The rule stands inside every query, and the database applies it once more. Then we [opened each lock on purpose](SECURITY.md#each-lock-broken-on-purpose) | One lock open: 0<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_the_row_security.leaks]--> forbidden passages. Both open: 35,005<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_both.leaks]--> |
| **Can you notice that a secret exists?** | [Two databases](SECURITY.md#can-somebody-notice-that-a-secret-file-exists), the same but for the secret files, and the same 2,160<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.outsiders.questions]--> questions to both | 0<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.outsiders.answers_that_differ]--> answers differ. With an earlier index 495<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.one_index_for_all.answers_that_differ]--> did, while every leak test was green |
| **Can a document give orders?** | All searches are fixed [before anything is read](SECURITY.md#why-an-attack-inside-a-document-fails) | 0<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.agent.orders_followed.count]--> of 22<!--[src:evals/results/attacks__2026-12-31T07-02-32Z.json#setups.agent.orders_followed.of]--> hidden orders followed, in other words, languages and codes |
| **Is every figure from its source?** | [Code compares them](src/gdelt_intel/agent/guardrails.py) after Claude has written | 932<!--[src:evals/results/figures__2026-12-29T18-55-52Z.json#noticed_as.or_with_another_record]--> of 1,081<!--[src:evals/results/figures__2026-12-29T18-55-52Z.json#swapped_for_a_neighbours_figure]--> figures of a neighbouring record were noticed, before that none |
| **Does it hold with 500 companies?** | [We simulated them](docs/SCALING.md) and split the index | Small ones had silently got 88.6<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.own_files_found]-->% of their own best passages. Now 100.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.own_files_found]-->%, in 19<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.p50_ms]--> ms instead of 90<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.p50_ms]--> |
| **Can our own best number be believed?** | [An agent audited it](evals/audit/REPORT.md) | The number held, the grader didn't: it would have passed "the record does *not* set 596.1" |
| **Where do wrong answers get lost?** | [One part at a time is swapped](docs/EVALUATION.md#where-an-answer-gets-lost) until the answer turns right | Of 83<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.questions]--> questions 1<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.search]--> was lost in the search, where most people look first, and 10<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.reading]--> in the reading |

**And what we threw away:** a first version that [found more and answered worse](docs/FIRST_VERSION.md), and [a planner that never reads](docs/EVALUATION.md#a-planner-that-never-reads), at four times the price for a gain that can be chance.

## Results

**Asked for a record, an event or a date, it is as right as Claude working freely, for about half the money.** The same model (Claude Haiku 5.5) and the same data, a final test taken once:

| | Right of 212 | US$ for 1,000 questions | Seconds, typical | Seconds, slowest 5% from |
|---|---:|---:|---:|---:|
| **This app:** the steps are fixed before a document is read | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | **0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** | 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> | 12.1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p95]--> |
| Claude with the same tools and [a Skill](skills/gdelt-event-research/SKILL.md), free to decide | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> | 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> | **5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]-->** | 10.2<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p95]--> |
| Claude with the tools alone | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> | 1.51<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.cost_usd_per_1000]--> | 4.8<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p50]--> | 8.3<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p95]--> |

Question by question, 2<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.better]--> only the app got right, 3<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.worse]--> only the other: no difference that this test could show. The fixed steps are cheaper and no document can change them; the free setup is faster.

**In people's own words, Claude working freely is much more helpful.** Twelve invented people asked both setups the same 48 questions. This app helped with 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]-->, Claude with the tools with **45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->**. It says what it can't do and keeps the thread, while the fixed
steps take everything for a search. An AI judged that. The owner then read half of it blind, and [found the same order but fewer helpful replies](docs/EVALUATION.md#and-what-does-a-person-say): 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.count]--> of 20<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.of]--> against 16<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.count]--> of 22<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.of]-->. Neither showed anybody a file that wasn't theirs. So [our recommendation has changed](docs/FIXED_STEPS_OR_TOOLS.md): begin with Claude and the tools, and keep the fixed steps for questions of known kinds, high volume, and where no document
may have a say.

## What these results don't show

- Code wrote the final test, from 16 sentence patterns, and most of its questions name a record or an event. [Without a number](docs/EVALUATION.md#with-and-without-a-number) the app got all 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.count]--> of the 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.of]--> right.
- An AI judged part of the answers, and a person [has checked only a small part of that](docs/EVALUATION.md#then-a-person-looked). [One published number had to be withdrawn](docs/EVALUATION.md#a-correction).
- The app of 22 December took the test. What changed since has [tests of its own](docs/EVALUATION.md). It still mixes up company files that resemble each other: it got 3<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.never_right]--> of [the first 13 questions that a person wrote](docs/EVALUATION.md#questions-that-a-person-wrote) wrong every time.
- The two companies are invented, and no real customer has used it. The news is real, from [GDELT](https://www.gdeltproject.org/).

## Why it is safe to try

- **It keeps nothing you type.** The demo saves no question, no answer and no document of yours, and [writes none into a log](SECURITY.md#the-rules).
- **It can only read.** No tool here writes, sends or opens anything, so an order hidden in a document has nothing to call.

Your question and the passages that answer it go to Anthropic, so please use no real secrets. [The whole list](SECURITY.md#why-it-is-safe-to-try)

**The work behind it:** 1,520<!--[src:evals/results/work__2026-12-31T03-58-46Z.json#tests.python]--> automatic tests, 866<!--[src:evals/results/work__2026-12-31T03-58-46Z.json#questions.all]--> questions and 3,758<!--[src:evals/results/work__2026-12-31T03-58-46Z.json#kept_from_claude.replies]--> saved replies by Claude, each with its verdict. [All of it, counted by a script](docs/HOW_IT_WORKS.md#the-work-behind-it)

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

**Three examples to copy**

| | |
|---|---|
| [`examples/claude_code`](examples/claude_code) | The tools and the Skill in your own Claude Code, with one command |
| [`examples/agent_sdk`](examples/agent_sdk) | Two small agents with the same tools, one of them on the Claude Agent SDK |
| [`examples/permission_aware_rag`](examples/permission_aware_rag) | The whole idea in one short file, without a database server |

## Read more

- [Technical overview](docs/TECHNICAL_OVERVIEW.md) and [how it works](docs/HOW_IT_WORKS.md), [patterns to reuse](docs/PATTERNS.md), [from two companies to 500](docs/SCALING.md)
- [How it was measured, and what is weak](docs/EVALUATION.md), and [what went wrong on the way](docs/AUDIT.md)
- [Security](SECURITY.md): each rule with the test behind it, and [how the demo is protected](docs/HOSTING.md)
- Missing, and prepared: [five real people](docs/TRY_IT_WITH_PEOPLE.md) and [questions that people wrote](docs/WRITING_QUESTIONS.md)

Built by kov, who set the goals and the rules, with AI coding agents (Google Antigravity, Cursor, Claude Code). [MIT License](LICENSE); [the data](data/README.md) keeps its own licences.

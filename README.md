# Governed News RAG

<picture><source media="(max-width: 600px)" srcset="docs/pictures/hero-phone.svg"><img src="docs/pictures/hero.svg" width="100%" alt="An AI assistant that can keep a secret. 0 of 2,160 attempts reached a secret. 0 of 2,160 answers betray that one exists. 209 of 212 right, and the test itself was audited. US$0.87 for 1,000 of these. The way of a question: one of two lanes, fixed steps or a free search, a database with the access rule in every query, Claude, which writes with sources, and code that checks every source."></picture>

**[Try it live](https://governed-news-rag-rhlixkdzga-uw.a.run.app)** · [Three checks for doubters](https://governed-news-rag-rhlixkdzga-uw.a.run.app/#check) · [Advice for a customer, one page](docs/FIXED_STEPS_OR_TOOLS.md) · [Without technical words](docs/FOR_DECISION_MAKERS.md)

An agent on Claude that answers from world news and a company's own files. It names its sources, or says that the evidence isn't there. A chatbot can invent an answer, or quote a file to somebody who may not read it. **Here the database decides who may read what, before Claude is asked, and code removes every sentence whose source wasn't really found.**

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## How it works

```mermaid
flowchart LR
    Q[Question] --> W{A record, a count,<br/>a complete list?}
    W -->|yes| P[Fixed steps, planned<br/>before anything is read]
    W -->|no| F[Claude with three tools.<br/>It may search again]
    P --> S[(PostgreSQL:<br/>access rule in every query)]
    F <--> S
    P --> K[Code checks<br/>every source]
    F --> K
    K --> R[Answer with sources,<br/>or an honest no]
```

Claude writes in both ways. The rule is [inside every query](db/migrations/0001_init.sql), and [code compares each source](src/gdelt_intel/agent/guardrails.py) with what was really found. In the free way it looks for [the words that prove a sentence](src/gdelt_intel/agent/steps/freely.py), too.

**Built with** Claude through the Anthropic SDK, an MCP server and an Agent Skill, LangGraph, FastAPI, PostgreSQL with pgvector and row-level security, hybrid search with reranking, Redis, OpenTelemetry, Docker, Terraform,
GitHub Actions and Google Cloud Run. [Every decision, with its price](docs/DECISIONS.md)

## The hard parts

A chatbot over documents takes an afternoon. These took the time:

| The question | What we did | What it showed |
|---|---|---|
| **Can it keep a secret?** | The rule stands inside every query, and the database applies it once more. Then we [opened each lock on purpose](SECURITY.md#each-lock-broken-on-purpose) | One lock open: 0<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_the_row_security.leaks]--> forbidden passages. Both open: 35,005<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_both.leaks]--> |
| **Can you notice that a secret exists?** | [Two databases](SECURITY.md#can-somebody-notice-that-a-secret-file-exists), the same but for the secret files, and the same 2,160<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.outsiders.questions]--> questions to both | 0<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.outsiders.answers_that_differ]--> answers differ. With an earlier index 495<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.one_index_for_all.answers_that_differ]--> did, while every leak test was green |
| **Can a document give orders?** | In the fixed steps [none has a say](SECURITY.md#why-an-attack-inside-a-document-fails). In the free way it could, so [we tried](SECURITY.md#the-free-lane) | 0<!--[src:evals/results/attacks__2026-12-31T08-47-06Z.json#setups.two lanes.orders_followed.count]--> of 22<!--[src:evals/results/attacks__2026-12-31T08-47-06Z.json#setups.two lanes.orders_followed.of]--> hidden orders followed, in other words, languages and codes |
| **Is every figure from its source?** | [Code compares them](src/gdelt_intel/agent/guardrails.py) after Claude has written | 932<!--[src:evals/results/figures__2026-12-29T18-55-52Z.json#noticed_as.or_with_another_record]--> of 1,081<!--[src:evals/results/figures__2026-12-29T18-55-52Z.json#swapped_for_a_neighbours_figure]--> figures of a neighbouring record were noticed, before that none |
| **Does it hold with 500 companies?** | [We simulated them](docs/SCALING.md) and split the index | Small ones had silently got 88.6<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.own_files_found]-->% of their own best passages. Now 100.0<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.own_files_found]-->%, in 19<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.the_app.small.p50_ms]--> ms instead of 90<!--[src:evals/results/scale__500_companies__2026-12-26T04-43-04Z.json#ways.one_index.small.p50_ms]--> |
| **Can our own best number be believed?** | [An agent audited it](evals/audit/REPORT.md) | The number held, the grader didn't: it would have passed "the record does *not* set 596.1" |
| **Where do wrong answers get lost?** | [One part at a time is swapped](docs/EVALUATION.md#where-an-answer-gets-lost) until the answer turns right | Of 83<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.questions]--> questions 1<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.search]--> was lost in the search, where most people look first, and 10<!--[src:evals/results/where_lost__test__2026-12-31T07-09-29Z.json#all.lost_at.reading]--> in the reading |

**Built, measured, thrown away:** a first version that [found more and answered worse](docs/FIRST_VERSION.md), and [a planner that never reads](docs/EVALUATION.md#a-planner-that-never-reads), four times the price for a gain that can be chance.

## Results

**Asked for a record, an event or a date, the fixed steps are as right as Claude working freely, for about half the money.** The same model (Claude Haiku 5.5) and the same data, a final test taken once:

| | Right of 212 | US$ for 1,000 questions | Seconds, typical | Seconds, slowest 5% from |
|---|---:|---:|---:|---:|
| **This app's fixed steps** | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | **0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** | 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> | 12.1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p95]--> |
| Claude with the same tools and [a Skill](skills/gdelt-event-research/SKILL.md), free to decide | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> | 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> | **5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]-->** | 10.2<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p95]--> |
| Claude with the tools alone | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> | 1.51<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.cost_usd_per_1000]--> | 4.8<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p50]--> | 8.3<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p95]--> |

**In people's own words it helped with 43<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.count]--> of 48<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.helped.of]--> questions, and with the fixed steps alone it was 21<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent.helped.count]-->.** Twelve new invented people asked. Claude working freely helped with 42<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.helped.count]-->, and the same on the Claude Agent SDK with 39<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.helped.count]-->. What the
app adds is the check behind each sentence: every claim was backed in 29<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.every_claim_backed.count]--> of 38<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.every_claim_backed.of]--> answers with a source, and with free Claude in 6<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.every_claim_backed.count]--> of 13<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.every_claim_backed.of]-->. Such questions cost US$2.97<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.two lanes.cost_usd_per_1000]--> for 1,000. Many of the helpful replies say that nothing was found, because nothing is there. An AI judged that, and [a person who read half of an earlier comparison](docs/EVALUATION.md#and-what-does-a-person-say) was stricter. What had to come out for the second lane was [written down before](evals/TWO_LANES.md). It passed at the third set of questions. [Which one to
choose](docs/FIXED_STEPS_OR_TOOLS.md)

## What these results don't show

- Code wrote the final test, from 16 sentence patterns. An AI judged part of the answers, and a person [has checked only a small part of that](docs/EVALUATION.md#then-a-person-looked). [One published number had to be withdrawn](docs/EVALUATION.md#a-correction).
- The app of 22 December took the final test. What changed since has [tests of its own](docs/EVALUATION.md).
- The two companies are invented, and no real customer has used it. The news is real, from [GDELT](https://www.gdeltproject.org/).

**It is safe to try.** The demo saves [no question, no answer and no document](SECURITY.md#why-it-is-safe-to-try) of yours, and no tool here can write, send or open anything. Your question and the passages that answer it go to Anthropic, so please use no real secrets.

**The work behind it:** 1,632<!--[src:evals/results/work__2026-12-31T20-17-16Z.json#tests.python]--> automatic tests, 866<!--[src:evals/results/work__2026-12-31T20-17-16Z.json#questions.all]--> questions and 4,784<!--[src:evals/results/work__2026-12-31T20-17-16Z.json#kept_from_claude.replies]--> saved replies by Claude, each with its verdict, and 71<!--[src:evals/results/work__2026-12-31T20-17-16Z.json#history.repairs]--> repairs, each in a commit of its own. [All of it, counted by a script](docs/HOW_IT_WORKS.md#the-work-behind-it), and [what was tried and didn't make it](docs/HOW_IT_WORKS.md#what-was-tried-and-what-became-of-it)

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

**To copy:** [the tools and the Skill in your own Claude Code](examples/claude_code), [two small agents, one of them on the Claude Agent SDK](examples/agent_sdk), and [the whole idea in one short file](examples/permission_aware_rag).

**Read more:** [technical overview](docs/TECHNICAL_OVERVIEW.md) · [how it was measured, and what is weak](docs/EVALUATION.md) · [security, each rule with its test](SECURITY.md) · [patterns to reuse](docs/PATTERNS.md) · [what went wrong on the way](docs/AUDIT.md) · [five real people, still missing](docs/TRY_IT_WITH_PEOPLE.md)

Built by kov, who set the goals and the rules, with AI coding agents (Google Antigravity, Cursor, Claude Code). [MIT License](LICENSE); [the data](data/README.md) keeps its own licences.

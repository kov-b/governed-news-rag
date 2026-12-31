# Governed News RAG

An agent on Claude, and the evaluation that shows where it works and where it doesn't. Ask about world news and your company's own documents: it answers with sources, or says that
the evidence isn't there. Nobody sees another company's documents, however they ask.

**[Try the live demo](https://governed-news-rag-rhlixkdzga-uw.a.run.app)**: press "Ask as both companies". Acme Corp gets its answer, Beta Bank gets
"not enough evidence". Then add a short document of your own and see who can read it. Or do [the three checks](https://governed-news-rag-rhlixkdzga-uw.a.run.app/#check).

**For a customer:** [a recommendation on one page](docs/FIXED_STEPS_OR_TOOLS.md) · [the same idea without technical words](docs/FOR_DECISION_MAKERS.md) · [code to copy](#run-it-or-copy-the-idea)

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## The problem

A company wants one assistant for public news and confidential files. A chatbot can invent an answer, or quote a file to somebody who may not read it.
Here the database decides who may read what, before Claude is asked. Code then removes every sentence whose source wasn't really found.

## Results

**Nobody saw what isn't theirs.** 0<!--[src:evals/results/access__2026-12-26.json#leaks]--> leaks in 2,160<!--[src:evals/results/access__2026-12-26.json#probes]--> attempts to reach 60<!--[src:evals/results/access__2026-12-26.json#restricted_documents]--> restricted documents. [The database itself applies the rule](db/migrations/0001_init.sql), so
neither a clever question nor a forgotten filter gets round it. Nobody can even notice that a secret file exists: with one loaded, [0<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.outsiders.answers_that_differ]--> of 2,160<!--[src:evals/results/twins__2026-12-31T06-41-51Z.json#asked.outsiders.questions]--> replies of the search change](SECURITY.md#can-somebody-notice-that-a-secret-file-exists).

**Asked for a record, an event or a date, it is as right as Claude working freely, for about half the money.** The same model (Claude Haiku 5.5) and the same data, a final test taken once:

| | Right of 212 | US$ for 1,000 questions | Seconds, typical | Seconds, slowest 5% from |
|---|---:|---:|---:|---:|
| **This app:** the steps are fixed before a document is read | 209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> | **0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]-->** | 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> | 12.1<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p95]--> |
| Claude with the same tools and [a Skill](skills/gdelt-event-research/SKILL.md), free to decide | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> | 1.65<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.cost_usd_per_1000]--> | **5.7<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p50]-->** | 10.2<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.seconds.p95]--> |
| Claude with the tools alone | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> | 1.51<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.cost_usd_per_1000]--> | 4.8<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p50]--> | 8.3<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.seconds.p95]--> |

[We had this test audited](evals/audit/REPORT.md) by the [exam auditor](https://github.com/kov-b/graha-gati/tree/main/exam-auditor) of the sister project. The number held, the grader didn't: it would have passed "the record does not set 596.1". It is repaired, and no saved answer had got through that way. Question by question, 2<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.better]--> only the app got right, 3<!--[src:evals/results/compare__test__tools+skill-agent__2026-12-27T20-53-10Z.json#right.worse]--> only the other: no difference that this test could show. The fixed steps are cheaper and no document can change them; the free setup is faster.

**In people's own words, Claude working freely is much more helpful.** Twelve invented people asked both setups the same 48 questions. This app helped with 26<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.agent.helped.count]-->, Claude with the tools with **45<!--[src:evals/results/side_by_side__2026-12-27T21-08-48Z.json#setups.tools+skill.helped.count]-->**. It says what it can't do and keeps the thread, while the fixed
steps take everything for a search. An AI judged that. The owner then read half of it blind, and [found the same order but fewer helpful replies](docs/EVALUATION.md#and-what-does-a-person-say): 8<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.count]--> of 20<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.agent.helped_says_the_person.of]--> against 16<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.count]--> of 22<!--[src:evals/results/by_a_person__replies__2026-12-29T00-35-17Z.json#setups.tools+skill.helped_says_the_person.of]-->. Neither showed anybody a file that wasn't theirs. So [our recommendation has changed](docs/FIXED_STEPS_OR_TOOLS.md): begin with Claude and the tools, and keep the fixed steps for questions of known kinds, high volume, and where no document
may have a say.

## What these results don't show

- Code wrote the final test, from 16 sentence patterns, and most of its questions name a record or an event. [Without a number](docs/EVALUATION.md#with-and-without-a-number) the app got all 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.count]--> of the 46<!--[src:evals/results/by_number__test__2026-12-27T20-51-30Z.json#systems.agent.without.of]--> right.
- An AI judged part of the answers, and a person [has checked only a small part of that](docs/EVALUATION.md#then-a-person-looked). [One published number had to be withdrawn](docs/EVALUATION.md#a-correction).
- The app of 22 December took the test. What changed since has [tests of its own](docs/EVALUATION.md). It still mixes up company files that resemble each other: it got 3<!--[src:evals/results/repeat__people__2026-12-29T04-34-49Z.json#setups.agent.never_right]--> of [the first 13 questions that a person wrote](docs/EVALUATION.md#questions-that-a-person-wrote) wrong every time.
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
2. **Search.** By meaning, by words and by exact record number, with the access rule [inside every query](db/migrations/0001_init.sql).
3. **Answer.** Claude writes from the passages it was given and names the source of every sentence.
4. **Check.** [Code compares each source](src/gdelt_intel/agent/guardrails.py) with what was really found.

**Built with** Claude through the Anthropic SDK, an MCP server and an Agent Skill, LangGraph, FastAPI, PostgreSQL with pgvector and row-level security, hybrid search with reranking, Redis, OpenTelemetry, Docker, Terraform,
GitHub Actions and Google Cloud Run. [Every decision, with its price](docs/DECISIONS.md)

## Why it is safe to try

- **It keeps nothing you type.** The demo saves no question, no answer and no document of yours, and [writes none into a log](SECURITY.md#the-rules).
- **Each of the two locks holds alone.** We [opened them on purpose](SECURITY.md#each-lock-broken-on-purpose), in a copy: with one of them open, 0<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_the_rule_in_the_search.leaks]--> forbidden passages came up. With both open it was 35,005<!--[src:evals/results/locks__2026-12-31T01-50-38Z.json#probed.without_both.leaks]-->.
- **It can only read.** No tool here writes, sends or opens anything, so an order hidden in a document has nothing to call.

Your question and the passages that answer it go to Anthropic, so please use no real secrets. [The whole list](SECURITY.md#why-it-is-safe-to-try)

## What went wrong first

This is the second version. The first got an agent, tools and a better search, found more (40.8%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.recall_at_5]--> to 45.4%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.recall_at_5]-->) and answered less well (33.1%<!--[src:evals/results/history/v0.1_naive_dense__2026-12-09T21-32-11Z.json#metrics.answer_correctness]--> to 26.2%<!--[src:evals/results/history/v0.3_harness_mcp__2026-12-10T05-48-55Z.json#metrics.answer_correctness]-->), until somebody read the wrong answers one by one. [What it taught](docs/FIRST_VERSION.md)

Behind it are 1,520<!--[src:evals/results/work__2026-12-31T03-58-46Z.json#tests.python]--> automatic tests, 866<!--[src:evals/results/work__2026-12-31T03-58-46Z.json#questions.all]--> questions and 3,758<!--[src:evals/results/work__2026-12-31T03-58-46Z.json#kept_from_claude.replies]--> saved replies by Claude, each with its verdict. [All of it, counted by a script](docs/HOW_IT_WORKS.md#the-work-behind-it)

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

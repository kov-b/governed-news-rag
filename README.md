# Governed News RAG

Ask about world news and your company's own documents. Claude answers with sources, or says that the evidence isn't there. Nobody sees another
company's documents, however they ask.

**[Try the live demo](https://governed-news-rag-rhlixkdzga-uw.a.run.app)**: press "Ask as both companies". Acme Corp gets its answer, Beta Bank gets
"not enough evidence". Then add a short document of your own and see who can read it.

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## The problem

A company wants one assistant for public news and confidential files. A chatbot can invent an answer, or quote a file to somebody who may not read it.
Here the database decides who may read what, before Claude is asked. Code then removes every sentence whose source wasn't really found.

## Results

| Test | Result |
|---|---|
| Right answers in the final test, taken once, with Claude Haiku 5.5 | **209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212**. Plain search with the same Claude: 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]--> |
| Says so when nothing in the data answers | 48<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.declined_when_it_should.count]--> of 50 |
| Forbidden documents shown | 0<!--[src:evals/results/access__2026-12-26.json#leaks]--> in 2,160<!--[src:evals/results/access__2026-12-26.json#probes]--> attempts to reach one, and 0 in the 30<!--[src:evals/results/access__2026-12-26.json#forbidden_questions_in_the_final_test]--> questions of the final test that ask for one |
| Price and time of a question | US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> for 1,000, and 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> seconds |
| Questions in people's own words, from 12 new visitors played by Claude | 31<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.before]--> of 48<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.of]--> replies helped. After repairs, asked the same again: 36<!--[src:evals/results/visitors__third__what_changed__2026-12-27.json#helped.after]--> |

## What these results don't show

- Code wrote the final test, from 16 sentence patterns, and 14 of them are in the practice questions as well. The last row is closer to what you will see.
- Plain search is an easy opponent: 166 of the 212 questions name an exact record or event, and search by meaning can't look one up. The fair opponent is Claude with the same
  tools and a Skill, free to decide: 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]-->, as good as this app. The fixed steps cost about half as much, and no document can change them.
- The final test was taken by the version of 22 December. What changed since has [tests of its own](docs/EVALUATION.md). They found one weakness: asked for a detail that a record lacks, Claude
  invented none in the last run of 42, and in the run before it gave one wrong answer.
- An AI judged part of the answers. A person checked 40 of its verdicts by hand, and [one published number had to be withdrawn](docs/EVALUATION.md#a-correction).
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

## Run it, or copy the idea

You need Docker, [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
export ANTHROPIC_API_KEY=...
make demo        # a few minutes the first time, then open http://localhost:8000
```

[One short file](examples/permission_aware_rag) has the whole idea and needs no database server. [Two small agents](examples/agent_sdk) use the same tools, one of them
with the Claude Agent SDK.

## Read more

- [Without technical words](docs/FOR_DECISION_MAKERS.md): what it does for a company, and what it doesn't
- [How it works](docs/HOW_IT_WORKS.md), [decisions](docs/DECISIONS.md) and [patterns to reuse](docs/PATTERNS.md)
- [How it was measured, and what is weak](docs/EVALUATION.md)
- [From two companies to 500](docs/SCALING.md)
- [Security](SECURITY.md): each rule with the test behind it, and [how the demo is protected](docs/HOSTING.md)
- [What went wrong on the way](docs/AUDIT.md)

Built by kov, who set the goals and the rules, with AI coding agents (Google Antigravity, Cursor, Claude Code). [MIT License](LICENSE); [the data](data/README.md) keeps its own licences.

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
| Forbidden documents shown | 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leaks]--> in 292<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leak_checks]--> answers |
| Price and time of a question | US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> for 1,000, and 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> seconds |
| Questions in people's own words, from visitors played by Claude | 38<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.helped.after.count]--> of 48<!--[src:evals/results/visitors__second__2026-12-24T04-53-02Z.json#before_and_after.understood.after.of]--> replies helped |

## What these results don't show

- Code wrote the final test, from 16 sentence patterns, and 14 of them are in the practice questions as well. The last row is closer to what you will see.
- Claude with the same tools and a Skill, free to decide, is as good (210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]-->). The fixed steps cost about half as much, and no document can change them.
- An AI judged part of the answers. A person checked 40 of its verdicts by hand, and [one published number had to be withdrawn](docs/EVALUATION.md#a-correction).
- The two companies are invented, and no real customer has used it. The news is real, from [GDELT](https://www.gdeltproject.org/).

## How it works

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

- [How it works](docs/HOW_IT_WORKS.md), [decisions](docs/DECISIONS.md) and [patterns to reuse](docs/PATTERNS.md)
- [How it was measured, and what is weak](docs/EVALUATION.md)
- [From two companies to 500](docs/SCALING.md)
- [Security](SECURITY.md): each rule with the test behind it, and [how the demo is protected](docs/HOSTING.md)
- [What went wrong on the way](docs/AUDIT.md)

Built with AI coding agents (Google Antigravity, Cursor, Claude Code). A person set the goals and rules. [MIT License](LICENSE); [the data](data/README.md) keeps its own licences.

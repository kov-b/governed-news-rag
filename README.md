# Governed News RAG

Ask about world news and your company's own documents. You get an answer with its sources, or a plain "not enough evidence".
Nobody sees another company's documents, however they ask.

It runs on Claude, through the Anthropic SDK, an MCP server and an Agent Skill.

![The demo: the same question asked by two companies. Acme Corp gets 970 tonnes, Beta Bank gets "Not enough evidence".](web/static/preview.png)

## Try it

**Live: https://governed-news-rag-rhlixkdzga-uw.a.run.app**. Press **"Ask as both companies"**. Acme Corp gets its answer, Beta Bank gets "not
enough evidence", and you see every step.

On your own computer you need Docker, [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
export ANTHROPIC_API_KEY=...
make demo        # a few minutes the first time, then open http://localhost:8000
```

At the bottom of the page is a command that adds the same tools to your own Claude Code. The rules hold there too. How the demo is hosted and
protected: [The public demo](docs/HOSTING.md)

## Results

The final test: 292 questions kept aside until the end, 212 of them with an answer in the data. Claude Haiku 5.5 answered them once, and
this is what came out:

| | Right answers | Every claim backed by its sources |
|---|---:|---:|
| Plain search, then Claude | 5<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.correct.count]--> of 212 | 64%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.plain.supported_by_sources.share]--> |
| **This app** | **209<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.correct.count]--> of 212** | **94%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.supported_by_sources.share]-->** |
| Claude, free to use the same tools | 205<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.correct.count]--> of 212 | 79%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools.supported_by_sources.share]--> |
| The same, with the Agent Skill | 210<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.correct.count]--> of 212 | 83%<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.tools+skill.supported_by_sources.share]--> |

- **Nobody was shown anything they may not see:** 0<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leaks]--> leaks in 292<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.leak_checks]--> answers.
- **It gave no wrong answer:** the three it missed, it declined.
- **It says when it doesn't know:** for 48<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.declined_when_it_should.count]--> of the 50 questions nothing in the data answers.
- **It costs** about US$0.87<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.cost_usd_per_1000]--> for 1,000 questions, and takes 7.6<!--[src:evals/results/test__2026-12-22T23-26-14Z.json#systems.agent.seconds.p50]--> seconds for a typical one.

It is the same small model in every row. What changes the result is what Claude is given to work with, and the Skill helps too. The
app's fixed steps don't make it more often right than Claude with the Skill. They make it stick to its sources, and no document can
change what it does next.

**Read these numbers with care.** Code made the questions, and most name an exact record or event, which this search is built for and
plain search is not. Real questions will do less well. [How it was measured, and what is weak](docs/EVALUATION.md)

What got it there was reading wrong answers. Search didn't look up record numbers such as `ACM-2048`. And the count tool gave the right
number without saying what it had counted, so Claude, rightly, wouldn't vouch for it.

## How it works

1. **Plan.** The agent decides which tools to use before it reads any document, so no document can influence that.
2. **Search.** By meaning, by words and by exact record number, all at once. The rule about who may read what is inside the
   database query.
3. **Answer.** Claude writes from the passages it was given and names the source of every sentence.
4. **Check.** Plain code compares each source with what was really found. What doesn't hold up is removed before anyone sees it.

More in [How it works](docs/HOW_IT_WORKS.md). The rules and the test behind each one are in [Security](SECURITY.md).

## What went wrong on the way

The first version had 248 passing tests and scores that looked great. An audit then found 33 problems, and rebuilding it turned
up more. The AI grader had been "validated" on labels that an AI wrote. The daily spending limit never counted a cent. The MCP
server only worked with this project's own client.

All of it is written down in [The audit](docs/AUDIT.md), with what was changed and the test that now guards it.

## Good to know

- Acme Corp, Beta Bank and their memos are invented. The news events are real, from [GDELT](https://www.gdeltproject.org/).
  [About the data](data/README.md)
- It has never been used by real customers or tested by a security company.
- It was built with AI coding agents: Google Antigravity, Cursor and Claude Code.
- The code is free to use under the [MIT License](LICENSE). The data keeps the licences listed in [About the data](data/README.md).
- `make check` runs every test. [CLAUDE.md](CLAUDE.md) has the rules for working on it.

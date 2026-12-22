# Governed News RAG

Ask about world news and your company's own documents. You get an answer with its sources, or a plain "not enough evidence".
Nobody sees another company's documents, however they ask.

It runs on Claude, through the Anthropic SDK, an MCP server and an Agent Skill.

## Try it

You need Docker, [uv](https://docs.astral.sh/uv/) and a Claude API key.

```bash
export ANTHROPIC_API_KEY=...
make demo        # a few minutes the first time, then open http://localhost:8000/ui
```

Press **"A secret, asked by both companies"**. Acme Corp gets its answer. Beta Bank gets "not enough evidence".

To use the same tools from Claude Code, start the demo with tokens that last an hour instead of five minutes:

```bash
export MCP_TOKEN_TTL_SEC=3600
make demo        # and in a second terminal, with the same export:
claude mcp add --transport http news http://localhost:8001/mcp --header \
  "Authorization: Bearer $(uv run python -m scripts.mint_token --tenant acme_corp --role analyst --user me --aud mcp)"
```

## Results

Claude Haiku 5.5 answered 150 practice questions, 111 of which have an answer in the data:

| | Right answers |
|---|---:|
| Plain search, then Claude | 12<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.plain.correct.count]--> of 111 |
| **This app** | **106<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.correct.count]--> of 111** |
| Claude, free to use the same tools | 107<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools.correct.count]--> of 111 |
| The same, with the Agent Skill | 109<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.tools+skill.correct.count]--> of 111 |

Nobody was shown anything they may not see. This app costs about US$0.90<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.cost_usd_per_1000]--> for 1,000 questions and
takes 6.3<!--[src:evals/results/dev__2026-12-22T22-19-41Z.json#systems.agent.seconds.p50]--> seconds for a typical one.

It is the same small model in every row. What changes the result is what Claude is given to work with. With good tools it does as well
without this app's fixed steps. The steps are there for another reason: no document can change what the app does next.

Two fixes got it there, both found by reading wrong answers. Search didn't look up record numbers such as `ACM-2048`. And the count
tool gave the right number without saying what it had counted, so Claude, rightly, wouldn't vouch for it.

These are practice questions, made by code and used to find those faults, so real questions will do less well. The final test on 292
others has not run yet. How it is measured, and what is still weak: [Does it work?](docs/EVALUATION.md)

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
- It has never been used by real customers or tested by outside attackers.
- It was built with AI coding agents: Google Antigravity, Cursor and Claude Code.
- The code is free to use under the [MIT License](LICENSE). The data keeps the licences listed in [About the data](data/README.md).
- `make check` runs every test. [CLAUDE.md](CLAUDE.md) has the rules for working on it.

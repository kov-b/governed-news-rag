# Claude decides what to search for

In the app the searches are planned before a document is read. Here Claude is free: it searches, reads, and decides what to do next. The same
agent is written twice, on the same tools: this project's [MCP server](../../src/gdelt_intel/mcp_server), with its three read-only tools.

| | What it is |
|---|---|
| [`with_agent_sdk.py`](with_agent_sdk.py) | The [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview): Claude Code as a library. It brings the loop along. |
| [`with_messages_api.py`](with_messages_api.py) | The plain `anthropic` SDK. The loop is written out, so that you see what the other one takes over. |
| [`shared.py`](shared.py) | The address of the server, a token for it, and what Claude is told. |

```bash
export ANTHROPIC_API_KEY=...
uv run python -m examples.agent_sdk.with_agent_sdk
uv run python -m examples.agent_sdk.with_messages_api "How many protests were there in France from 1 to 7 December 2026?"
```

Both sign in to the public demo as an invented analyst of Acme Corp and get a token for an hour. For your own copy run `make demo` and set
`NEWS_URL=http://localhost:8000`. The question they ask by default needs two steps: the second search depends on a date that stands in the
document. That is what a plan made up front can't do.

**How good is it?** Both were asked the 48 questions of [twelve invented people](../../docs/EVALUATION.md#two-lanes), with Claude Haiku 5.5. The agent on the SDK helped with 39<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.helped.count]-->, the written-out loop with a Skill with 42<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.helped.count]--> (that can be chance), and neither showed anybody a file
that wasn't theirs. The SDK took 10.4<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.agent sdk.seconds.p50]--> seconds against 7.5<!--[src:evals/results/side_by_side__2026-12-31T09-07-34Z.json#setups.tools+skill.seconds.p50]-->. For a server that answers one question after the other we would take the loop, and for work that needs files, sessions or helpers the SDK.

**Without writing code:** [the same tools and the Skill in your own Claude Code](../claude_code), with one command.

## What the Agent SDK takes over

| Job | Written out | Agent SDK |
|---|---|---|
| Ask again until Claude is done | the `for` loop in `ask` | does it |
| Connect to the server, fetch the tools, run the calls | the MCP client, and `run` | `mcp_servers` |
| Hand back results, errors and Claude's thinking | two lines in `ask` | does it |
| Stop in time | a number of rounds | a number of rounds, and an amount of money |
| Conversations that get too long, sessions, sub-agents, files, a shell | not there | there, unless you take them away |

The last line is why most of `with_agent_sdk.py` takes things away. Each option has its reason next to it. Three of them are easy to miss, and
we saw each happen when it was left out:

- **`tools=[]` is not enough to keep files out.** A question that contains `@/etc/os-release` still put that file into the request. `verbatim_prompts`
  stops it.
- **The conversation, documents included, is written to the disk** under `~/.claude`. `CLAUDE_CODE_SKIP_PROMPT_HISTORY` stops it.
- **If the server can't be reached, Claude goes on without the tools.** So the script looks at the connection before it asks.

And one that stays: the SDK also tells Claude the working directory, the operating system and the date. Start it in an empty folder (`cwd`).

## When to use which

- **A fixed plan** ([`permission_aware_rag`](../permission_aware_rag)): one question, one round of searches. Cheaper in our test, and the
  easiest to defend, because no document has a say in what happens next.
- **The plain SDK with your own loop:** a few tools of your own inside a web service, and you want to see, log or approve each call.
  If you only want to save yourself the loop, the same package has a
  [tool runner](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-runner), in beta.
- **The Agent SDK:** the work is long and needs what Claude Code can do, such as files, commands, sub-agents or sessions that go on tomorrow. It
  starts a program of its own for each session, so it is heavier than a request. For the one question here the plain loop would do.

## What a free agent gives up

A document can influence the next search. What it can't do: the company and the role are in the signed token, the tools only read, and
there is no tool that sends anything out. So the worst that a planted text can do is a useless search or a wrong answer. Unlike in `ask.py`,
no code checks the sources that Claude names. [How the two compare in numbers](../../docs/PATTERNS.md#fixed-plan-or-free-agent)

[The tests](../../tests/unit/test_example_agent_sdk.py) run without a key. Both scripts have also run from start to finish against the real tool
server, with a small program in Claude's place that gives prepared replies. How Claude itself does with them has not been measured.

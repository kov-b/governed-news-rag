# In your own Claude Code, with one command

```bash
python3 examples/claude_code/try_it.py
cd news-in-claude-code && claude
```

Then ask: *What ceiling does record ACM-2032 set, and what was in the news in Singapore that week?*

No API key, no Docker, no database. Claude Code runs on your own plan, and the tools are those of the public demo.

| What the command puts into one new folder | What it is |
|---|---|
| `.mcp.json` | The address of the [MCP server](../../src/gdelt_intel/mcp_server) with its two read-only tools, and a token for an hour |
| `.claude/skills/gdelt-event-research` | The [Skill](../../skills/gdelt-event-research/SKILL.md): which tool to take when, and how to search well |

Your own settings stay as they are. To be rid of it, delete the folder.

**See the access rule at work.** You are an invented analyst of Acme Corp. Sign in as the other company, and ask the same:

```bash
python3 examples/claude_code/try_it.py --as beta_bank:analyst --folder news-in-claude-code-beta
```

Record ACM-2032 isn't there, however you ask. Company and role stand in the signed token, neither tool has a field for them, and the database
applies them inside every query.

**What differs from the app.** Here Claude decides what to search for, and reads before it searches again. In the app the plan is made before a
document is read. [Which of the two to choose](../../docs/FIXED_STEPS_OR_TOOLS.md), with numbers.

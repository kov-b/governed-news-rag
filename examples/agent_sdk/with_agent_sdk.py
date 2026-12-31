"""Claude's own agent loop with this project's tools, through the Claude Agent SDK.

    export ANTHROPIC_API_KEY=...
    uv run python -m examples.agent_sdk.with_agent_sdk

Most of this file takes away what the agent doesn't need. README.md says when to use it.
"""

from __future__ import annotations

import asyncio
import sys

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    ToolUseBlock,
)
from examples.agent_sdk.shared import MAX_ROUNDS, MODEL, QUESTION, RULES, TOOLS, URL, get_token


def agent_options(token: str, url: str = URL) -> ClaudeAgentOptions:
    """The SDK starts as Claude Code, which can edit files and run commands. This takes it away."""
    return ClaudeAgentOptions(
        model=MODEL,
        system_prompt=RULES,
        tools=[],  # none of the built-in tools: no shell, no files, no web
        mcp_servers={
            "news": {
                "type": "http",
                "url": f"{url}/mcp",
                # Filled in from `env`. Written here, it would show in the computer's process list.
                "headers": {"Authorization": "Bearer ${NEWS_TOKEN}"},
            }
        },
        strict_mcp_config=True,  # no other servers that this computer has set up
        allowed_tools=[f"mcp__news__{name}" for name in TOOLS],
        permission_mode="dontAsk",  # whatever isn't allowed is refused, nobody is asked
        setting_sources=[],  # no CLAUDE.md, hooks or permissions from this computer
        verbatim_prompts=True,  # an "@/some/file" in a question must not read that file
        max_turns=MAX_ROUNDS,
        max_budget_usd=0.10,
        env={
            "NEWS_TOKEN": token,
            "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1",  # no copy of the documents on this disk
        },
    )


async def ask(agent: ClaudeSDKClient, question: str) -> str:
    """The SDK runs the loop. What is left to do is to watch it and to take the answer."""
    # Without this check Claude would go on without the tools, and answer from memory.
    for _ in range(300):
        server = (await agent.get_mcp_status())["mcpServers"][0]
        if server["status"] != "pending":
            break
        await asyncio.sleep(0.2)
    if server["status"] != "connected":
        raise RuntimeError(f"No connection to the tools: {server.get('error', server['status'])}")

    await agent.query(question)
    answer = None
    async for message in agent.receive_response():
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    print(f"  {block.name} {block.input}")
        elif isinstance(message, ResultMessage):
            if message.is_error:
                raise RuntimeError(f"No answer ({message.subtype}: {message.result})")
            answer = message.result
    return answer or "No answer"


async def main(question: str) -> None:
    async with ClaudeSDKClient(agent_options(get_token())) as agent:
        print(await ask(agent, question))


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or QUESTION))

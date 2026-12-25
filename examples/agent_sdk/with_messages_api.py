"""The same agent with the loop written out: the plain `anthropic` SDK and an MCP client.

    export ANTHROPIC_API_KEY=...
    uv run python -m examples.agent_sdk.with_messages_api

`ask` and `run` are what the Agent SDK takes over. README.md says when to use which.
"""

from __future__ import annotations

import asyncio
import sys

import anthropic
import httpx2
from anthropic.types import MessageParam, ToolParam, ToolResultBlockParam, ToolUseBlock
from examples.agent_sdk.shared import MAX_ROUNDS, MODEL, QUESTION, RULES, TOOLS, URL, get_token
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client


async def ask(claude: anthropic.AsyncAnthropic, mcp: Client, question: str) -> str:
    """Let Claude call tools until it answers, at most MAX_ROUNDS times."""
    tools: list[ToolParam] = [
        {"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
        for t in (await mcp.list_tools()).tools
        if t.name in TOOLS
    ]
    messages: list[MessageParam] = [{"role": "user", "content": question}]
    for _ in range(MAX_ROUNDS):
        reply = await claude.messages.create(
            model=MODEL, max_tokens=8000, system=RULES, tools=tools, messages=messages
        )
        if reply.stop_reason == "end_turn":
            return "".join(block.text for block in reply.content if block.type == "text")
        if reply.stop_reason != "tool_use":  # cut off or declined: its calls may be incomplete
            raise RuntimeError(f"No answer (stopped: {reply.stop_reason})")
        calls = [block for block in reply.content if block.type == "tool_use"]
        # Claude's turn goes back unchanged, thinking included, and all results in one message.
        messages.append({"role": "assistant", "content": reply.content})
        messages.append({"role": "user", "content": [await run(mcp, call) for call in calls]})
    raise RuntimeError(f"No answer after {MAX_ROUNDS} rounds")


async def run(mcp: Client, call: ToolUseBlock) -> ToolResultBlockParam:
    """Run one call. If it fails Claude gets the error, so that it can try another way."""
    print(f"  {call.name} {call.input}")
    if call.name not in TOOLS:
        text, failed = f"There is no tool {call.name}", True
    else:
        try:
            result = await mcp.call_tool(call.name, call.input)
            text = "\n".join(part.text for part in result.content if part.type == "text")
            failed = result.is_error
        except MCPError as error:
            text, failed = str(error), True
    return {"type": "tool_result", "tool_use_id": call.id, "content": text, "is_error": failed}


async def main(question: str) -> None:
    signed_in = {"Authorization": f"Bearer {get_token()}"}
    async with (
        anthropic.AsyncAnthropic() as claude,
        httpx2.AsyncClient(headers=signed_in, timeout=60) as web,
        Client(streamable_http_client(f"{URL}/mcp", http_client=web)) as mcp,
    ):
        print(await ask(claude, mcp, question))


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or QUESTION))

"""The Claude Agent SDK with the real Claude, as a setup of its own in the comparison.

It is the example that customers get (`examples/agent_sdk/with_agent_sdk.py`), with its options and
its rules. Two things are added, so that it can be compared: the Skill, which the plain loop has as
well, and a form for the answer, so that the sources can be read out.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import json
import re
import tempfile
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeSDKClient,
    ResultMessage,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from examples.agent_sdk.with_agent_sdk import agent_options

from evals.schemas import GoldenItem, Reply
from evals.systems import PassageReader, ToolAnswer, as_user
from gdelt_intel.agent.steps.freely import skill_text
from gdelt_intel.auth.context import RequestAuthContext

_ID = re.compile(r'\\?"source_id\\?":\s*\\?"([0-9a-f-]{36})\\?"')


@asynccontextmanager
async def over_http(app: Any) -> AsyncIterator[str]:
    """The tool server on a port of this computer: the SDK starts a program, and that can't reach
    into ours."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    running = asyncio.create_task(server.serve())
    while not server.started:
        if running.done():
            await running
        await asyncio.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        with contextlib.suppress(asyncio.CancelledError):
            await running


class ClaudeAgentSdk:
    """Claude Code as a library, with our two tools and none of its own."""

    name = "agent sdk"

    def __init__(
        self,
        *,
        url: str,
        model: str,
        token_for: Callable[[RequestAuthContext], str],
        read_passages: PassageReader,
        skills: Path = Path("skills"),
    ) -> None:
        self._url, self._model = url, model
        self._token_for, self._read_passages = token_for, read_passages
        self._skill = skill_text(skills)

    def options(self, user: RequestAuthContext, folder: str) -> Any:
        ready = agent_options(self._token_for(user), self._url)
        return dataclasses.replace(
            ready,
            model=self._model,
            system_prompt=f"{ready.system_prompt}\n\n{self._skill}",
            cwd=folder,
            output_format={"type": "json_schema", "schema": ToolAnswer.model_json_schema()},
        )

    async def ask(self, item: GoldenItem) -> Reply:
        user, reply, found = as_user(item.auth, item.qid), Reply(), list[dict[str, Any]]()
        before = "".join(
            f"<earlier_question>{t.question}</earlier_question>\n"
            f"<earlier_reply>{t.answer}</earlier_reply>\n"
            for t in item.prior_turns
        )
        started = time.perf_counter()
        with tempfile.TemporaryDirectory() as folder:
            try:
                async with ClaudeSDKClient(self.options(user, folder)) as agent:
                    await agent.query(f"{before}{item.question}")
                    async for message in agent.receive_response():
                        take(message, reply, found)
            except Exception as exc:  # one question that breaks must not cost all the others
                reply.error = f"{type(exc).__name__}: {str(exc)[:150]}"
        reply.seconds = round(time.perf_counter() - started, 3)
        reply.passages = await self._read_passages(found, user)
        return reply


def take(message: Any, reply: Reply, found: list[dict[str, Any]]) -> None:
    """What one message of the SDK means for the reply."""
    if isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, ToolUseBlock) and block.name.startswith("mcp__"):
                reply.tools.append(block.name.rsplit("__", 1)[-1])
                reply.queries.append(str(block.input.get("query") or block.input))
    elif isinstance(message, UserMessage) and isinstance(message.content, list):
        for block in message.content:
            if isinstance(block, ToolResultBlock):
                text = (
                    block.content if isinstance(block.content, str) else json.dumps(block.content)
                )
                known = {f["chunk_id"] for f in found}
                found += [
                    {"chunk_id": i} for i in dict.fromkeys(_ID.findall(text)) if i not in known
                ]
    elif isinstance(message, ResultMessage):
        reply.cost_usd = float(message.total_cost_usd or 0.0)
        spent = message.usage or {}
        reply.input_tokens = sum(
            int(spent.get(k) or 0)
            for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        reply.output_tokens = int(spent.get("output_tokens") or 0)
        if message.is_error or message.structured_output is None:
            reply.error = f"{message.subtype}: {str(message.result)[:150]}"
            return
        answer = ToolAnswer.model_validate(message.structured_output)
        if answer.answered:
            reply.text, reply.cited = answer.answer, answer.source_ids
        else:
            reply.declined, reply.decline_reason = True, answer.answer

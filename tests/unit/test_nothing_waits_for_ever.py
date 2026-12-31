"""A part that hangs is worse than one that is gone: nobody hears that it is broken.

Both were found by freezing PostgreSQL in the real container (`evals/drills.py`).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from gdelt_intel.api.models import QueryRequest
from gdelt_intel.api.runs import Run
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.db.pool import DatabasePools

pytestmark = pytest.mark.unit


async def test_nobody_waits_half_a_minute_for_a_connection() -> None:
    pools = DatabasePools(Settings())
    assert pools.reader.timeout == pools.writer.timeout == Settings().db_pool_timeout_sec <= 5


async def test_a_question_ends_even_when_a_step_never_does(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def for_ever(*_: Any, **__: Any) -> None:
        await asyncio.sleep(3600)

    state = SimpleNamespace(
        settings=Settings(harness_run_timeout_sec=1),
        llm_client=object(),
        mcp_client_factory=lambda *_: object(),
        db_pools=None,
        reranker=None,
        semantic_cache=None,
        reference_date=None,
        clock=None,
        active_checkpointer=None,
        checkpointer=None,
        compiled_graph=SimpleNamespace(ainvoke=for_ever),
    )
    monkeypatch.setattr("gdelt_intel.api.runs.GRACE_SEC", 0.0)
    ctx = RequestAuthContext(user_id="u", tenant_id="acme_corp", role="public")
    run = Run(state, QueryRequest(question="What happened?"), ctx, "token", "thread")  # type: ignore[arg-type]
    async with asyncio.timeout(5):
        with pytest.raises(HTTPException) as refused:
            await run.ask()
    assert refused.value.status_code == 503

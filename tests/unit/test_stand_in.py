"""The stand-in for Claude in the browser tests of the container (`tests/browser/stand_in.py`),
asked by the real client over HTTP. When the demo got its second lane the stand-in couldn't search,
and that only came out after ten minutes, in the check that builds the container."""

from __future__ import annotations

import runpy
import threading
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from typing import Any

import pytest
from tests.unit.test_freely import ONE, Tools, ask, passage, said

from gdelt_intel.llm.claude import AnthropicLLMClient

pytestmark = pytest.mark.unit


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> Iterator[AnthropicLLMClient]:
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), runpy.run_path("tests/browser/stand_in.py")["StandIn"]
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    for name in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    ):
        monkeypatch.delenv(name, raising=False)
    yield AnthropicLLMClient(api_key="none", model="claude-haiku-5-5")
    server.shutdown()


def news(country: str) -> dict[str, Any]:
    text = f'Place: Capital, {country}.\nHeadline: "A strike of {country} fishers ended".'
    return passage(ONE, text, source_type="gdelt_event", tenant_id="global_public", title="News")


async def test_it_searches_first_and_then_answers_with_the_words_that_prove_it(
    claude: AnthropicLLMClient,
) -> None:
    tools = Tools({"What happened in Norway this week?": [news("Norway")]})
    result = await ask("What happened in Norway this week?", claude, tools)  # type: ignore[arg-type]
    assert "Norway: A strike of Norway fishers ended." in said(result)
    assert [c["chunk_id"] for c in result["answer"]["citations"]] == [ONE]


async def test_it_understands_the_follow_up_of_the_page(claude: AnthropicLLMClient) -> None:
    tools = Tools({"What happened in Iceland this week?": [news("Iceland")]})
    before = {"earlier_questions": ["What happened in Norway this week?"], "earlier_replies": ["x"]}
    result = await ask("And in Iceland?", claude, tools, say=before)  # type: ignore[arg-type]
    assert "Iceland: A strike of Iceland fishers ended." in said(result)


async def test_where_nothing_is_found_it_says_so(claude: AnthropicLLMClient) -> None:
    result = await ask("What happened in Chile this week?", claude, Tools())  # type: ignore[arg-type]
    assert result["abstained"] and "I found nothing" in said(result)

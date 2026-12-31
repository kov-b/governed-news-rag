"""The official MCP client can use this server.

It connects, reads the tools, calls them and follows a link to a large result, and it checks every
answer against the published schema on the way. The server used to pass only with this project's own
client, which made the same mistakes as the server did.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx2
import psycopg
import pytest
import pytest_asyncio
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client
from tests.integration.test_exact_lookup_db import OneDirectionEmbedder, _record

from gdelt_intel.auth.context import Role
from gdelt_intel.auth.tokens import ensure_keypair, mint_token
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.loaders import upsert_documents_and_chunks
from gdelt_intel.mcp_server.app import create_mcp_app
from gdelt_intel.mcp_server.policy import TOOL_REQUIRED_SCOPES

pytestmark = pytest.mark.integration
URL = "http://mcp.test/mcp"


@pytest_asyncio.fixture
async def connect(tmp_path: Path) -> AsyncIterator[Any]:
    """Start the server on 30 records and return a way to connect to it as somebody."""
    cfg = Settings(
        auth_private_key_path=tmp_path / "key.pem",
        auth_jwks_path=tmp_path / "jwks.json",
        harness_max_tool_bytes=3000,
    )
    ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)
    records = [_record(8000 + n, "acme_corp", "public") for n in range(30)]
    async with await psycopg.AsyncConnection.connect(
        cfg.database_url_writer.get_secret_value()
    ) as conn:
        await upsert_documents_and_chunks(
            conn,
            records=records,
            embeddings_by_chunk=[[1.0] + [0.0] * 383 for _ in records],
            embed_model="test",
            embed_version="v1",
        )
    app = create_mcp_app(settings=cfg, embedder=OneDirectionEmbedder())

    def client(
        tenant: str = "acme_corp", role: Role = "public", user: str = "ann", mode: str = "auto"
    ) -> Client:
        token = mint_token(
            tenant_id=tenant,
            role=role,
            user_id=user,
            audience=cfg.auth_audience_mcp,
            issuer=cfg.auth_issuer,
            private_key_path=cfg.auth_private_key_path,
            jwks_path=cfg.auth_jwks_path,
            ttl_sec=cfg.mcp_token_ttl_sec,
            scopes=[*TOOL_REQUIRED_SCOPES.values(), "resources:read"],
        )
        http = httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), headers={"Authorization": f"Bearer {token}"}
        )
        return Client(streamable_http_client(URL, http_client=http), mode=mode)

    try:
        async with app.router.lifespan_context(app):
            yield client
    finally:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as conn:
            await conn.execute(
                "DELETE FROM documents WHERE doc_id = ANY(%s)", ([r.doc_id for r in records],)
            )


async def test_it_connects_and_reads_what_the_server_offers(connect: Any) -> None:
    async with connect() as client:
        assert client.protocol_version == "2026-07-28"
        assert "cite source_id" in client.instructions
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert set(tools) == {"hybrid_search", "query_event_metrics", "list_limits"}
        assert all(t.annotations.read_only_hint for t in tools.values())
        files = (await client.list_resources()).resources
        assert [str(f.uri) for f in files] == ["skill://gdelt-event-research/SKILL.md"]
        text = (await client.read_resource(str(files[0].uri))).contents[0].text
        assert "hybrid_search" in text


async def test_results_match_the_schema_the_server_published(connect: Any) -> None:
    async with connect() as client:
        found = await client.call_tool("hybrid_search", {"query": "record TST-8007", "top_k": 1})
        assert not found.is_error
        item = found.structured_content["items"][0]
        assert item["title"] == "Reserve ceiling (TST-8007)" and item["exact_match"] is True
        assert json.loads(found.content[0].text) == found.structured_content
        counted = await client.call_tool(
            "query_event_metrics", {"date_from": "2031-01-01", "date_to": "2031-01-02"}
        )
        assert counted.structured_content["total_events"] == 0
        # these thirty test records set no limit in the words of a company file
        limits = await client.call_tool("list_limits", {"place": "Quillhaven", "above": 800})
        assert not limits.is_error
        assert limits.structured_content["returned_count"] == 0


async def test_a_large_result_is_shortened_and_linked_for_its_owner_only(connect: Any) -> None:
    async with connect() as client:
        result = await client.call_tool("hybrid_search", {"query": "reserve ceiling", "top_k": 20})
        short = result.structured_content
        assert short["more_items"] is True and 0 < short["returned_count"] < 20
        link = result.content[1]
        assert link.type == "resource_link"
        full = json.loads((await client.read_resource(str(link.uri))).contents[0].text)
        assert full["returned_count"] == 20
    async with connect(user="bob") as colleague:
        with pytest.raises(MCPError, match="not found or access is denied"):
            await colleague.read_resource(str(link.uri))


async def test_a_program_of_the_older_version_finds_the_same(connect: Any) -> None:
    """Most installed programs still begin with the handshake of 2025-11-25."""
    async with connect(mode="legacy") as client:
        assert client.protocol_version == "2025-11-25"
        assert "cite source_id" in client.instructions
        assert {t.name for t in (await client.list_tools()).tools} == {
            "hybrid_search",
            "query_event_metrics",
            "list_limits",
        }
        found = await client.call_tool("hybrid_search", {"query": "record TST-8007", "top_k": 1})
        assert found.structured_content["items"][0]["title"] == "Reserve ceiling (TST-8007)"
        text = await client.read_resource("skill://gdelt-event-research/SKILL.md")
        assert "hybrid_search" in text.contents[0].text
        await client.send_ping()


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_wrong_arguments_come_back_where_the_model_reads_them(
    connect: Any, mode: str
) -> None:
    async with connect(mode=mode) as client:
        reply = await client.call_tool("hybrid_search", {"query": "ports", "top_k": 5000})
        assert reply.is_error
        assert "The arguments don't fit: top_k" in reply.content[0].text


async def test_the_older_version_has_no_more_rights(connect: Any) -> None:
    async with connect(tenant="beta_bank", mode="legacy") as stranger:
        found = await stranger.call_tool("hybrid_search", {"query": "record TST-8007"})
        assert "TST-80" not in json.dumps(found.structured_content["items"])


async def test_without_a_token_there_is_no_handshake_either(tmp_path: Path) -> None:
    cfg = Settings(auth_private_key_path=tmp_path / "k", auth_jwks_path=tmp_path / "j")
    ensure_keypair(cfg.auth_private_key_path, cfg.auth_jwks_path)
    app = create_mcp_app(settings=cfg, embedder=OneDirectionEmbedder())
    hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as nobody,
    ):
        reply = await nobody.post(URL, json=hello)
    assert reply.status_code == 401 and "protocolVersion" not in reply.text


async def test_a_country_on_the_way_doesnt_hide_a_companys_own_file(connect: Any) -> None:
    """The memo is filed under one country and tells of a container on its way through another. News
    stays with its country, and a file of somebody else stays out of reach."""
    about = "Which reserve ceiling holds for goods on their way through Singapore?"
    asked = {"query": about, "countries": ["SG"], "top_k": 12}  # the agent has 12 ranked
    own_files = asked | {"source_types": ["tenant_doc"]}  # what Claude makes of such a question

    async def titles(person: Any, asked: dict[str, Any]) -> str:
        result = await person.call_tool("hybrid_search", asked)
        links = [str(part.uri) for part in result.content if part.type == "resource_link"]
        whole = [(await person.read_resource(link)).contents[0].text for link in links]
        return whole[0] if whole else result.content[0].text

    async with connect() as client:
        assert "Reserve ceiling (TST-80" in await titles(client, asked)
        assert "Reserve ceiling (TST-80" in await titles(client, own_files)
    async with connect(tenant="beta_bank") as stranger:
        assert "TST-80" not in await titles(stranger, asked)
        assert "TST-80" not in await titles(stranger, own_files)

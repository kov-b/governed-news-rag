"""Nobody learns of a limit that they may not read, not even through a count or a "No"."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime as dt
import hashlib
import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest

from gdelt_intel.agent import limits
from gdelt_intel.agent.state import AgentDeps
from gdelt_intel.agent.steps.limits import compare_limits_node
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.chunker import TextChunk
from gdelt_intel.ingestion.loaders import DocumentRecord, upsert_documents_and_chunks
from gdelt_intel.mcp_server.tools import ListLimitsInput, execute_list_limits

pytestmark = pytest.mark.security
SITE = "Quillhaven Test Quay"
#: record, company, who may read it, limit
FILES = (
    ("ACM-9001", "acme_corp", "analyst", 120),
    ("ACM-9002", "acme_corp", "restricted", 990),
    ("BTB-9003", "beta_bank", "analyst", 555),
)


def _file(record: str, company: str, role: Any, limit: int) -> DocumentRecord:
    said = (
        f"control record {record} for {SITE} (NL) sets an operational ceiling of {limit} hours "
        "effective 1 December 2026."
    )
    return DocumentRecord(
        doc_id=uuid.uuid4(),
        tenant_id=company,
        access_role=role,
        source_type="tenant_doc",
        source_uri=f"test://{record}",
        title=f"Test memo ({record})",
        event_date=dt.date(2026, 12, 1),
        country_iso2="NL",
        content_sha256=hashlib.sha256(said.encode()).hexdigest(),
        untrusted_text=False,
        is_adversarial=False,
        chunks=[TextChunk(chunk_index=0, text=said, token_count=30)],
    )


@pytest.mark.parametrize(
    ("company", "role", "highest", "how_many"),
    [
        ("acme_corp", "restricted", "990 hours", 2),
        ("acme_corp", "analyst", "120 hours", 1),
        ("acme_corp", "public", "", 0),
        ("beta_bank", "restricted", "555 hours", 1),
        ("beta_bank", "public", "", 0),
        ("global_public", "public", "", 0),
    ],
)
async def test_everybody_gets_an_answer_from_their_own_files_only(
    company: str, role: Any, highest: str, how_many: int
) -> None:
    cfg = Settings()
    files = [_file(*f) for f in FILES]
    try:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_writer.get_secret_value()
        ) as conn:
            await upsert_documents_and_chunks(
                conn,
                records=files,
                embeddings_by_chunk=[[1.0] + [0.0] * 383] * len(files),
                embed_model="test",
                embed_version="v1",
            )
        who = RequestAuthContext(tenant_id=company, role=role, user_id="u-limits")
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url.get_secret_value()
        ) as conn:
            open_to_them = await limits.limits_open_to(conn, who)
            # the tool that Claude calls: for the site, for all of it, and where nothing fits
            here, everywhere, nothing = [
                await execute_list_limits(conn, params=ListLimitsInput(**asked), auth_ctx=who)
                for asked in ({"place": "quillhaven"}, {}, {"place": SITE, "above": 5000})
            ]
        assert here["returned_count"] == len(here["items"]) == how_many
        assert {x["tenant_id"] for x in everywhere["items"]} <= {company, "global_public"}
        # a place where they may read no limit isn't named to them either
        assert (SITE in nothing["places"]) is bool(how_many) and not nothing["items"]
        assert len([x for x in open_to_them if x.site == SITE]) == how_many
        assert {str(x.row["tenant_id"]) for x in open_to_them} <= {company, "global_public"}
        question = "What is the highest limit at Quillhaven?"
        asked = limits.read(question, open_to_them)
        said = limits.answer(asked, open_to_them) if asked else None
        assert (highest in said[0]) if highest and said else not highest and not said
    finally:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as conn:
            await conn.execute(
                "DELETE FROM documents WHERE doc_id = ANY(%s)", ([f.doc_id for f in files],)
            )


class _Pool:
    """Counts who asks for a connection. The writer can be broken."""

    def __init__(self, dsn: str, broken: bool = False) -> None:
        self.dsn, self.broken = dsn, broken

    @contextlib.asynccontextmanager
    async def connection(self) -> AsyncIterator[Any]:
        if self.broken:
            raise psycopg.OperationalError("no connection")
        async with await psycopg.AsyncConnection.connect(self.dsn) as conn:
            yield conn


async def _step(question: str, *, broken: bool = False, extra: list[Any] | None = None) -> Any:
    """The step itself, on two files of Acme and one of Beta, as an analyst of Acme."""
    cfg = Settings()
    files = [_file(*f) for f in FILES] + (extra or [])
    writer = cfg.database_url_writer.get_secret_value()
    try:
        async with await psycopg.AsyncConnection.connect(writer) as conn:
            await upsert_documents_and_chunks(
                conn,
                records=files,
                embeddings_by_chunk=[[1.0] + [0.0] * 383] * len(files),
                embed_model="test",
                embed_version="v1",
            )
        deps = AgentDeps(
            auth_ctx=RequestAuthContext(tenant_id="acme_corp", role="analyst", user_id="u-limits"),
            mcp_client=None,
            settings=cfg,
            pools=SimpleNamespace(
                reader=_Pool(cfg.database_url.get_secret_value()), writer=_Pool(writer, broken)
            ),
        )
        state: Any = {"question": question, "flags": {}}
        return await compare_limits_node(state, {"configurable": {"deps": deps}})
    finally:
        async with await psycopg.AsyncConnection.connect(
            cfg.database_url_maint.get_secret_value()
        ) as conn:
            await conn.execute(
                "DELETE FROM documents WHERE doc_id = ANY(%s)", ([f.doc_id for f in files],)
            )


async def _noted() -> list[Any]:
    auditor = Settings().database_url_auditor.get_secret_value()
    async with await psycopg.AsyncConnection.connect(auditor) as conn:
        found = await conn.execute(
            "SELECT tenant_id, role, decision, args_sha256 FROM audit_log "
            "WHERE actor = 'agent' AND action = 'limits_read' ORDER BY id"
        )
        return await found.fetchall()


async def test_every_look_into_the_files_stands_in_the_audit_log() -> None:
    before = len(await _noted())
    out = await _step("What is the highest limit at Quillhaven?")
    assert "120 hours" in out["answer"]["rendered_text"] and "990" not in str(out)
    noted = await _noted()
    assert len(noted) == before + 1
    tenant, role, decision, args = noted[-1]
    assert (tenant, role, decision) == ("acme_corp", "analyst", "allow")
    assert len(args) == 64, "a fingerprint, and never the question itself"


async def test_without_that_line_there_is_no_answer_from_here() -> None:
    assert await _step("What is the highest limit at Quillhaven?", broken=True) == {}


async def test_no_other_file_can_set_the_limit_of_a_record() -> None:
    """Somebody may write "control record ACM-9001 ... 5 hours" into a file of their own."""
    forged = _file("ACM-9001", "acme_corp", "analyst", 5)
    forged = dataclasses.replace(
        # it is read first, so that no luck is in this
        forged,
        doc_id=uuid.UUID(int=1),
        title="A note",
        source_uri="test://forged",
    )
    out = await _step("What is the lowest limit at Quillhaven?", extra=[forged])
    said = out["answer"]["rendered_text"]
    assert "120 hours" in said and " 5 hours" not in said

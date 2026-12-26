"""Search in the document that a visitor brought along (`own_document.py`).

Who may read it is decided where it is decided for every other passage: in the database, by the same
rule, inside the statement and before anything is ordered or cut off (S2). The only difference is
where the rows come from. They aren't in a table, they are given as parameters. So the row security
of the database, which watches over tables, has nothing to watch here (SECURITY.md, S18).

The database gets the company, the role and what the search model made of each piece. The words stay
in this process: no statement, and so no log of the database either, ever has them.
"""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, cast

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector_async

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.db.rls import tenant_tx
from gdelt_intel.ingestion.chunker import TokenChunker
from gdelt_intel.ingestion.embedder import EmbedderProtocol
from gdelt_intel.own_document import OwnDocument, OwnPiece, piece_id
from gdelt_intel.retrieval.access import MAY_READ, may_read

#: Smaller pieces than those of a company's files. The model that ranks reads about a thousand
#: characters of each, and the answer must not stand behind them.
_PIECE_TOKENS = 192
_OVERLAP_TOKENS = 32
#: An English text of the longest length allowed has five.
MOST_PIECES = 6
#: What the search model reads of a document at most. Of a longer one it reads the beginning of each
#: piece. Its time grows with every token: at 1000 of them, six people with long documents at once
#: took longer than a tool may. Little is lost: up to six pieces all go on to the better model that
#: ranks them, whatever their score. The score decides only among more, as in a script where each
#: character is a token, and to which part of a question a piece belongs.
_MOST_TOKENS = 400

_OWN_SQL = """
    SELECT c.piece, (1 - (c.embedding <=> %s::vector))::double precision AS score
    FROM unnest(%s::int[], %s::text[], %s::text[], %s::vector[])
         AS c(piece, tenant_id, access_role, embedding)
    WHERE __MAY_READ__
    ORDER BY score DESC, c.piece ASC
    LIMIT %s
""".replace("__MAY_READ__", MAY_READ)


@dataclass(frozen=True)
class _Piece:
    begin: int
    text: str
    tokens: int


@lru_cache(maxsize=2)
def _chunker(embedder: Any) -> TokenChunker:
    return TokenChunker(
        embedder.get_tokenizer(), max_tokens=_PIECE_TOKENS, overlap_tokens=_OVERLAP_TOKENS
    )


def cut(document: OwnDocument, embedder: EmbedderProtocol) -> list[_Piece]:
    """The pieces, each with the place where it begins in the text."""
    pieces: list[_Piece] = []
    begin = 0
    for chunk in _chunker(cast(Any, embedder)).chunk_document(document.text):
        begin = document.text.index(chunk.text, begin)
        pieces.append(_Piece(begin, chunk.text, chunk.token_count))
    return pieces


def to_embed(document: OwnDocument, pieces: list[_Piece]) -> list[str]:
    """What the search model reads of each piece. The first has the title, as in company files."""
    share = min(1.0, _MOST_TOKENS / max(1, sum(piece.tokens for piece in pieces)))
    texts = [piece.text[: math.ceil(len(piece.text) * share)] for piece in pieces]
    return [f"{document.title}\n\n{texts[0]}", *texts[1:]]


async def search_own_document(
    conn: psycopg.AsyncConnection[Any],
    *,
    document: OwnDocument,
    query: str,
    auth_ctx: RequestAuthContext,
    embedder: EmbedderProtocol,
    query_prefix: str = "",
) -> list[OwnPiece]:
    """The pieces that this person may read, closest to the question first.

    The day and the place that a question names play no part here: nobody wrote down any for this
    document, so as filters they could only hide it.
    """
    pieces = await asyncio.to_thread(cut, document, embedder)
    # Not in one go: the short question would be filled up to the length of a piece and cost that.
    asked = (await embedder.embed_texts([f"{query_prefix}{query}"]))[0]
    vectors = await embedder.embed_texts(to_embed(document, pieces))
    await register_vector_async(conn)
    async with tenant_tx(conn, auth_ctx):
        rows = await conn.execute(
            _OWN_SQL,
            (
                asked,
                list(range(len(pieces))),
                [document.company] * len(pieces),
                [document.role] * len(pieces),
                [Vector(vector) for vector in vectors],
                *may_read(auth_ctx),
                MOST_PIECES,
            ),
        )
        allowed = await rows.fetchall()
    return [
        OwnPiece(
            id=piece_id(index, pieces[index].text),
            index=index,
            start=pieces[index].begin,
            end=pieces[index].begin + len(pieces[index].text),
            score=round(float(score), 6),
        )
        for index, score in allowed
    ]

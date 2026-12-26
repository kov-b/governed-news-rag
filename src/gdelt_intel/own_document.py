"""A document that a visitor brings along with a question.

It is never stored. It travels with the question, from the page to the app and from there to the
tool server, and is forgotten when the answer is there. The tool server cuts it into pieces and lets
the database decide who may read them (`retrieval/own.py`). What comes back are references without a
word of it. The app has the text already, and looks up what a reference means here.
"""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from gdelt_intel.auth.context import Role

#: `source_type` of its pieces, next to `gdelt_event` and `tenant_doc`.
OWN_DOCUMENT = "own_document"
#: How it is called wherever a source is named.
TITLE = "Your document: {}"

_OURS = uuid.uuid5(uuid.NAMESPACE_URL, "governed-news/own-document")
#: There is only ever one, so all of its pieces belong to the same.
DOC_ID = uuid.uuid5(_OURS, "document")


class OwnDocument(BaseModel):
    """The text, and whom it belongs to.

    `company` and `role` say who may read it. Who is asking they never say: that comes from the
    signed token alone, as everywhere (rule S1). No error may quote the text, and neither may a line
    in the log that happens to have this object in it.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    title: str = Field(min_length=1, max_length=80, repr=False)
    text: str = Field(min_length=20, max_length=3000, repr=False)
    company: Literal["acme_corp", "beta_bank"]
    role: Role

    def text_of(self, piece: OwnPiece) -> str | None:
        """What a reference means. Nothing, unless its ID really is that of the text there."""
        text = self.text[piece.start : piece.end]
        return text if piece.id == piece_id(piece.index, text) else None


class OwnPiece(BaseModel):
    """A reference to a part of the document, and how close it is to the question. Never a word."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: uuid.UUID
    index: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    score: float


def piece_id(index: int, text: str) -> uuid.UUID:
    """Made from the words themselves, so an ID can't stand for any others."""
    return uuid.uuid5(_OURS, f"{index}\n{text}")

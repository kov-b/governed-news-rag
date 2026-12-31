"""What goes into the app and what comes out, as types."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from gdelt_intel.auth.context import Role
from gdelt_intel.own_document import OwnDocument
from gdelt_intel.retrieval.exact import written_out


class HealthResponse(BaseModel):
    """Dependency health response with zero secret or DSN leakage."""

    status: str
    dependencies: dict[str, str]


class WhoAmIResponse(BaseModel):
    """Verified identity claims returned by /whoami."""

    tenant_id: str
    role: Role
    user_id: str


class VersionResponse(BaseModel):
    """Public build and canonical config parity metadata returned by GET /version."""

    version: str
    git_sha: str
    config_hash: str
    config_summary: dict[str, Any]


class StatusResponse(BaseModel):
    """Operational uptime, spend kill-switch state, and user notices returned by GET /status."""

    status: str
    version: str
    config_hash: str
    dependencies: dict[str, str]
    demo_identities_only: bool
    spend_kill_switch: dict[str, Any]
    notices: dict[str, str]


class QueryRequest(BaseModel):
    """Request body accepted by `/query` and `/stream`."""

    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, AfterValidator(written_out)] = Field(min_length=1, max_length=1000)
    conversation_id: str = Field(default="default", min_length=1, max_length=128)
    thread_id: str | None = Field(default=None, max_length=256)
    session_tag: str | None = Field(default=None, max_length=64)
    #: What the same person asked just before, oldest first. For a server that keeps nothing, such
    #: as the public demo: there the page has to remember. Questions only, never answers (S5).
    earlier_questions: list[
        Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(written_out)]
    ] = Field(default_factory=list, max_length=3)
    #: What this person was told in reply to each of them, for the lane in which Claude searches
    #: itself ("what got stolen?"). The fixed steps never see it. It comes from the page, so a
    #: visitor could write anything here, and would mislead nobody but themselves.
    earlier_replies: list[Annotated[str, Field(max_length=4000)]] = Field(
        default_factory=list, max_length=3
    )
    #: One short document of the visitor's, for this question only. It says whose it is and who may
    #: read it, never who is asking: that is in the token (S1). Needs `OWN_DOCUMENT_ENABLED`.
    own_document: OwnDocument | None = None


class Sentence(BaseModel):
    text: str
    #: the numbers in "sources" that carry it
    source_ids: list[str] = Field(default_factory=list)


class DatedSentence(Sentence):
    date: str


class Source(BaseModel):
    """A passage that was really found for this person, and that the answer rests on."""

    model_config = ConfigDict(extra="allow")

    chunk_id: str = ""


class Answer(BaseModel):
    """What the page shows: the text, and beside it the same in pieces, each with its sources."""

    model_config = ConfigDict(extra="allow")

    rendered_text: str = ""
    sentences: list[Sentence] = Field(default_factory=list)
    timeline_entries: list[DatedSentence] = Field(default_factory=list)
    citations: list[Source] = Field(default_factory=list)
    stale_warning: bool = False
    stale_reason: str | None = None


class Totals(BaseModel):
    """What the question used, and what it might have used."""

    model_config = ConfigDict(extra="allow")

    tokens_used: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0


class QueryResponse(BaseModel):
    """The reply of `/query`. "Abstained" means that the app says it can't answer, and why."""

    run_id: str
    thread_id: str
    answer: Answer
    abstained: bool
    abstain_reason: str
    abstain_reason_type: str = ""
    data_as_of: str
    stale_warning: bool = False
    stale_reason: str | None = None
    budgets: Totals
    retrieved: list[dict[str, Any]]
    artifact_handles: list[str] = Field(default_factory=list)
    flags: dict[str, Any]

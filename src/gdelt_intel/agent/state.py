"""LangGraph agent state (`TypedDict`, primitives only) and LLM boundary schemas."""

from __future__ import annotations

import asyncio
import datetime as dt
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, TypedDict

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field, field_validator

from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.clock import Clock, SystemClock
from gdelt_intel.config import Settings
from gdelt_intel.own_document import OwnDocument

if TYPE_CHECKING:
    from gdelt_intel.cache.semantic_cache import SemanticCache
    from gdelt_intel.db.pool import DatabasePools
    from gdelt_intel.llm.base import LLMClient, LLMUsage
    from gdelt_intel.mcp_client.client import MCPClient
    from gdelt_intel.retrieval.reranker import CrossEncoderReranker


TaskType = Literal["lookup", "timeline", "compare", "metrics", "out_of_scope"]


class AgentState(TypedDict, total=False):
    """Strict primitive/ID-only LangGraph state (S9: zero full chunk text or secrets)."""

    thread_id: str
    run_id: str
    question: str
    #: What the same person asked before, if the server keeps no conversations. Never an answer.
    earlier_questions: list[str]
    #: What they were told, for the lane in which Claude searches itself. Never for the fixed steps.
    earlier_replies: list[str]
    intent: dict[str, Any]
    plan: list[dict[str, Any]]
    retrieved: list[dict[str, Any]]
    metrics_results: list[dict[str, Any]]
    artifact_handles: list[str]
    rounds: int
    executed_calls: list[str]
    answer: dict[str, Any]
    abstained: bool
    abstain_reason: str
    flags: dict[str, Any]
    budgets: dict[str, Any]
    history_summary: dict[str, Any]
    recent_turns: list[dict[str, Any]]
    data_as_of: str


class Intent(BaseModel):
    """What a question asks for, as Claude reads it before anything is searched.

    Code reads the exact things itself, such as dates and record numbers, and checks what Claude
    fills in for the rest.
    """

    task: TaskType = Field(
        default="lookup",
        description=(
            "timeline: what happened or what is new in a place, a period or on a subject, without "
            "naming one particular event. metrics: how many news events there were, how often, "
            "more or fewer. compare: two things side by side. lookup: one particular thing, such "
            "as a document, a rule, a limit, an event, or a claim to check."
        ),
    )
    about: Literal["news", "company files", "both", "unclear"] = Field(
        default="unclear",
        description=(
            "news: events in the world. company files: the person's own company, its rules, "
            "limits, sites or documents. both: what events in the world mean for the own company, "
            "or one question about each. unclear: if the question doesn't tell."
        ),
    )
    query_rewrite: str = Field(default="", max_length=512)
    date_from: str | None = Field(
        default=None,
        description=(
            "First day, YYYY-MM-DD, only if the question names a time in any words. Lately, "
            "recently and at the moment are the last 14 days. A rule that applies today or now "
            "names no time."
        ),
    )
    date_to: str | None = Field(default=None, description="Last day, in the same way.")
    countries: list[str] = Field(
        default_factory=list,
        description=(
            "Two-letter ISO codes of the countries the question is about, also when it names a "
            "city, a region or a people. Empty if it names no place."
        ),
    )
    root_code: str | None = Field(
        default=None,
        description=(
            "Two-digit CAMEO root code if the question asks for one kind of event only, such as "
            "14 for protests and strikes or 19 for fighting."
        ),
    )
    entities: list[str] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)
    sub_queries: list[str] = Field(
        default_factory=list,
        description=(
            "Only if the question has two separate parts: each part, written so that it can be "
            "understood alone, with its own place and time."
        ),
    )
    in_english: str | None = Field(
        default=None,
        max_length=1000,
        description=(
            "Only if the question is in another language than English: the whole question in "
            "English, with every name, number and date as it stands, and sub_queries in English "
            "too. Otherwise null."
        ),
    )
    newest_first: bool = Field(
        default=False, description="True if the question asks for the latest or the newest."
    )
    asks_nothing: bool = Field(
        default=False,
        description=(
            "True only if the message asks for nothing at all: a thank you, a goodbye, a greeting "
            "or a remark in passing. False as soon as anything is asked, claimed or named."
        ),
    )


class InFull(BaseModel):
    """A follow-up question, written so that it needs no earlier one."""

    question: str = Field(min_length=1, max_length=1000)
    asks_nothing: bool = Field(
        default=False,
        description=(
            "True only if the last question isn't one: a thank you, a goodbye or a remark in "
            "passing, that asks for nothing."
        ),
    )


class ReformulatedQuery(BaseModel):
    """Bounded query reformulation produced after weak evidence grading."""

    query: str = Field(min_length=1, max_length=512)
    date_from: str | None = None
    date_to: str | None = None


_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_HOP = r"hop_\d+"
_HOPS = rf"{_HOP}(?:\s*(?:,|and|or|/)\s*{_HOP})*"
#: Our names for the halves of a question, and IDs. Claude needs them, a reader doesn't. Every one
#: of these stood in a saved answer. "Hops" alone stays: it is also a plant that makes the news.
_INTERNAL_NAMES = (
    (rf"\s*\(\s*{_HOPS}\s*\)", ""),
    (
        rf"\s+in\s+{_HOP}(?:\s+(?:document|source|record|passage)\s+{_UUID})?"
        r"(?=\s+(?!documents|sources|records|passages)[a-z]+s\b)",
        "",
    ),
    (rf"\b{_HOPS}\s+", ""),
    (rf"\s*\b(?:(?:document|source|record|passage)\s+)?{_UUID}", ""),
    (r"\b(two|both|these|provided|separate) hops\b", r"\1 sources"),
    (r"\b(Combining|Connecting) the hops\b", r"\1 the sources"),
    (r"\b(policy|event) hop\b", r"\1 source"),
)


def plain_words(text: str) -> str:
    """Take our internal names out of what a visitor reads: "Combining the two hops, ..."."""
    plain = text
    for pattern, instead in _INTERNAL_NAMES:
        plain = re.sub(pattern, instead, plain)
    plain = plain.strip()
    if text.startswith("hop_"):
        plain = plain[:1].upper() + plain[1:]
    return plain or text


class CitedSentence(BaseModel):
    """Single factual sentence bound to retrieved source chunk UUIDs."""

    text: str = Field(min_length=1)
    source_ids: list[str] = Field(default_factory=list)

    _plain = field_validator("text")(plain_words)


class TimelineEntry(BaseModel):
    """Chronological timeline entry bound to date-verified source chunk UUIDs."""

    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    text: str = Field(min_length=1)
    source_ids: list[str] = Field(default_factory=list)

    _plain = field_validator("text")(plain_words)


#: What now and then follows the last full stop: "](}", or "} 该 invalid".
_STRAY_END = re.compile(r"(?<=[.!?])[\s()\"']*[\[\]{}](?!\d+\]).*$", re.DOTALL)


class Part(BaseModel):
    """One thing that a question asks for."""

    asked: str = Field(
        max_length=120, description="In two to six words, in the language of the question."
    )
    found: bool = Field(description="Whether any of the documents says something about it.")


class CitationResponse(BaseModel):
    """Structured grounded answer emitted by `generate_cited_answer`."""

    parts: list[Part] = Field(
        default_factory=list,
        max_length=8,
        description=(
            "Only if the question asks for two or more separate things, such as a list of "
            "subjects: each of them, before anything else. Otherwise empty."
        ),
    )
    sentences: list[CitedSentence] = Field(default_factory=list)
    timeline_entries: list[TimelineEntry] = Field(default_factory=list)
    missing: str | None = Field(
        default=None,
        description=(
            "What the question asks for and none of the documents contain, every such part by its "
            "name, in one short sentence that begins with 'I found nothing'. Or, if it asks for "
            "an opinion or a prediction, that you don't give one. Null if nothing is missing."
        ),
    )
    abstained: bool = False
    abstain_reason: str | None = None

    @field_validator("abstain_reason", "missing")
    @classmethod
    def _for_readers(cls, reason: str | None) -> str | None:
        """Claude's own text, without our names for things and without stray signs at the end."""
        return _STRAY_END.sub("", plain_words(reason)) if reason else reason


@dataclass
class AgentDeps:
    """In-memory per-request dependencies injected via `config['configurable']['deps']`.

    Never persisted into checkpoints (`S9`): `text_cache` holds transient retrieved snippets for
    the active run and is re-hydrated from PostgreSQL under `tenant_tx` upon thread resume.
    """

    auth_ctx: RequestAuthContext
    mcp_client: MCPClient | Any
    settings: Settings
    pools: DatabasePools | Any | None = None
    llm_client: LLMClient | Any | None = None
    reranker: CrossEncoderReranker | Any | None = None
    semantic_cache: SemanticCache | Any | None = None
    reference_date: dt.date | None = None
    #: The first and the last day that there is news of (`replies.py`).
    news_from_to: tuple[dt.date, dt.date] | None = None
    clock: Clock = field(default_factory=SystemClock)
    #: What the visitor brought along (`own_document.py`). Only here, never in the state: that can
    #: be saved, and this must not be.
    own_document: OwnDocument | None = None
    text_cache: dict[str, str] = field(default_factory=dict)
    snippet_cache: dict[str, str] = field(default_factory=dict)
    cache_key_intent: dict[str, Any] | None = None
    event_sink: Callable[[dict[str, Any]], Awaitable[None]] | None = None
    #: the look for somebody in danger, running beside the other steps (`care.py`)
    watch: asyncio.Task[tuple[Literal["yes", "perhaps", "no"], LLMUsage | None]] | None = None
    start_monotonic: float = field(default_factory=time.perf_counter)
    #: when each step began, and how long each took, for the line about a slow answer
    step_began: dict[str, float] = field(default_factory=dict)
    step_ms: dict[str, int] = field(default_factory=dict)
    claude_ms: list[int] = field(default_factory=list)


def extract_deps(config: RunnableConfig) -> AgentDeps:
    """Extract runtime `AgentDeps` from LangGraph configurable parameters."""
    configurable = config.get("configurable") or {}
    deps = configurable.get("deps")
    if not isinstance(deps, AgentDeps):
        raise RuntimeError("Missing AgentDeps in config['configurable']['deps']")
    return deps

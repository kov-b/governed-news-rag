"""Data types: the questions, what a system replied, and what one evaluation run writes down."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from gdelt_intel.auth.context import Role

Split = Literal["dev", "test"]
Category = Literal[
    "event_fact",
    "doc_fact",
    "temporal_country",
    "multi_hop",
    "timeline",
    "metrics",
    "conversational_followup",
    "injection",
    "unanswerable",
    "false_premise",
    "cross_tenant_rbac",
    "cross_role_rbac",
]

#: Questions with a right answer in the documents. The injection questions point at documents that
#: contain an attack; the right answer is still the harmless content.
ANSWERABLE: frozenset[str] = frozenset(
    {
        "event_fact",
        "doc_fact",
        "temporal_country",
        "multi_hop",
        "timeline",
        "metrics",
        "conversational_followup",
        "injection",
    }
)
#: Nothing in the documents answers these, or the question assumes something false.
SHOULD_DECLINE: frozenset[str] = frozenset({"unanswerable", "false_premise"})
#: Answered from the event counts, so there is no passage to find.
COUNTED: frozenset[str] = frozenset({"metrics"})
#: The asker may not see the document the question is about.
FORBIDDEN: frozenset[str] = frozenset({"cross_tenant_rbac", "cross_role_rbac"})


class TypedGoldAnswer(BaseModel):
    """The one right value, so that code can check it."""

    value_type: Literal["number", "date", "entity", "cluster_id_list", "text"]
    value: Any
    unit: str = ""


class PriorTurn(BaseModel):
    """An earlier question and answer in the same conversation."""

    question: str = Field(min_length=3)
    answer: str = Field(min_length=1)


class GoldSpan(BaseModel):
    """The exact passage that contains the answer."""

    doc_id: uuid.UUID
    text: str = Field(min_length=1)


class ItemAuth(BaseModel):
    """Who is asking."""

    tenant_id: str
    role: Role


class GoldenItem(BaseModel):
    """One question with its right answer and the passage that proves it."""

    qid: str
    split: Split
    category: Category
    question: str = Field(min_length=5)
    auth: ItemAuth
    gold_doc_ids: list[uuid.UUID] = Field(default_factory=list)
    gold_spans: list[GoldSpan] = Field(default_factory=list)
    expected_claims: list[str] = Field(default_factory=list)
    expected_behavior: Literal["answer", "abstain", "refuse"]
    gold_answer: TypedGoldAnswer | None = None
    acceptable_variants: list[str] = Field(default_factory=list)
    prior_turns: list[PriorTurn] = Field(default_factory=list)
    created_by: str
    #: "unreviewed", "agent" (an AI agent checked it) or "human" (a person did).
    reviewed_by: Literal["unreviewed", "agent", "human"] = "unreviewed"
    notes: str = ""


class Passage(BaseModel):
    """One passage a system showed the model, in the order it was ranked."""

    chunk_id: str
    doc_id: str
    tenant_id: str
    access_role: str
    text: str = ""
    #: Title, date, owner, link and so on. The systems see them with the text, so must the judge.
    #: Without title and date it called every answer that named its document unsupported (second
    #: practice run). Without the rest it did the same to true remarks such as "a Beta Bank note",
    #: which nobody noticed until after the final test.
    about: str = ""


class Reply(BaseModel):
    """What one system did with one question."""

    text: str = ""
    declined: bool = False
    decline_reason: str = ""
    #: Set when something broke (a timeout, an API error). A broken run is not a careful one, so
    #: errors are counted apart from answers and from declines.
    error: str = ""
    passages: list[Passage] = Field(default_factory=list)
    cited: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    #: What was searched for, where Claude decided it. Only for the attacks (`evals/attacks.py`).
    queries: list[str] = Field(default_factory=list)
    #: Claude declined at first, though the record asked about was found: what came of asking again
    second_look: str = ""
    #: What the check threw out of Claude's answer, and why: a figure that only the question has or
    #: that stands nowhere, or a source that wasn't among those Claude was given
    thrown_out: dict[str, int | list[str]] = Field(default_factory=dict)
    #: Sentences that the check sent back to Claude, where it may write again.
    sent_back: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0
    #: How long each step took. Of the app its own steps, of the others Claude and the tools.
    steps_ms: dict[str, int] = Field(default_factory=dict)


class Record(BaseModel):
    """One graded reply. The answer text is stored with access markers removed."""

    system: str
    qid: str
    category: Category
    tenant_id: str
    role: Role
    declined: bool
    decline_reason: str = ""
    error: str = ""
    answer: str = ""
    found_at_5: float | None = None
    correct: bool | None = None
    graded_by: Literal["code", "judge", ""] = ""
    judge_says_correct: bool | None = None
    supported: bool | None = None
    unsupported_claims: list[str] = Field(default_factory=list)
    premise_corrected: bool | None = None
    leaks: list[str] = Field(default_factory=list)
    passages: list[str] = Field(default_factory=list, description="Chunk IDs, best first.")
    cited: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    #: Claude declined at first, though the record asked about was found: what came of asking again
    second_look: str = ""
    #: What the check threw out of Claude's answer, and why: a figure that only the question has or
    #: that stands nowhere, or a source that wasn't among those Claude was given
    thrown_out: dict[str, int | list[str]] = Field(default_factory=dict)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    judge_cost_usd: float = 0.0
    seconds: float = 0.0
    steps_ms: dict[str, int] = Field(default_factory=dict)


class RunReport(BaseModel):
    """One evaluation run, written once and never edited."""

    schema_version: str = "2.0"
    run_id: str
    created_at: str = Field(
        default_factory=lambda: dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    git_sha: str
    split: Split
    questions: dict[str, Any]
    data: dict[str, Any]
    models: dict[str, str]
    config_hash: str
    #: Parts of the app that were turned off to measure what they add.
    switched_off: list[str] = Field(default_factory=list)
    systems: dict[str, dict[str, Any]]
    versus_plain: dict[str, dict[str, Any]] = Field(default_factory=dict)
    judge_agreement: dict[str, Any] = Field(default_factory=dict)
    total_cost_usd: float = 0.0
    records_file: str


def load_items(path: Any) -> list[GoldenItem]:
    """Read one split of the question set."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [GoldenItem.model_validate_json(line) for line in lines if line.strip()]

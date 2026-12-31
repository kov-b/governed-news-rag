"""Core LLM protocol and token-usage models shared across providers and evaluators."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class LLMUsage(BaseModel):
    """Per-call model usage captured for cost accounting and latency telemetry."""

    model: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    #: Of the input: what Claude read from its cache, and what it wrote there. Zero without one.
    cache_read_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    #: The whole answer came from our own disk (evaluations only), so nothing was sent.
    cached: bool = False
    latency_ms: float = Field(default=0.0, ge=0.0)


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A tool that the model wants to use, and with what."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class Turn[S: BaseModel]:
    """One answer in a conversation with tools: calls to run, or what the model has to say."""

    #: As it came, thinking included. It has to go back unchanged with the next request.
    content: Any
    calls: list[ToolCall]
    said: S | None


class LLMClient(Protocol):
    """Provider-agnostic async interface enabling Gemini, Ollama, and FakeLLM swaps."""

    @property
    def model_name(self) -> str: ...

    async def generate_text(
        self,
        *,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[str, LLMUsage]: ...

    async def generate_structured(
        self,
        *,
        prompt: str,
        schema: type[T],
        system_instruction: str | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> tuple[T, LLMUsage]: ...

"""Binary faithfulness judge with versioned rubric and claim-level unsupported reporting."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, Field

from gdelt_intel.llm.base import LLMClient, LLMUsage
from gdelt_intel.retrieval.dense import RetrievedChunk

FAITHFULNESS_PROMPT_VERSION = "faithfulness_v2"

_FAITHFULNESS_SYSTEM = (
    "You are a strict NLI factual-grounding (faithfulness) judge. Determine ONLY if EVERY "
    "factual claim stated in Candidate Answer is entailed by Context Documents.\n"
    "Rules:\n"
    "1. Mark supported=false and list unsupported_claims ONLY if Candidate Answer states or "
    "implies any date, number, percentage, dollar amount, metric, location, actor, or event not "
    "present in Context Documents.\n"
    "2. CRITICAL: Faithfulness is NOT answer completeness or question relevance. Even if "
    "Candidate Answer does NOT answer the Question, is off-topic, or only repeats a document "
    "header/date/single sentence from Context Documents, you MUST mark supported=true whenever "
    "every stated detail actually appears in Context Documents.\n"
    "3. Ignore bracketed citation tags such as [<uuid>] when judging factual support.\n"
    "4. Return strictly JSON matching: "
    '{"supported": bool, "unsupported_claims": [str], "reason": str}.'
)


class FaithfulnessOutput(BaseModel):
    """Structured binary faithfulness judgment returned by judge LLM."""

    supported: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    reason: str = ""


def load_judge_rates(path: Path, *, judge_model: str) -> tuple[float, float]:
    """Return the held-out ``(TPR, TNR)`` from a validation report, only for the judge it measured.

    The Rogan-Gladen correction is valid only with the error rates of the judge that gave the
    verdicts. Correcting a Claude judge with Gemini's rates would print a "corrected" score that
    nobody measured, so another judge model or prompt version is an error, never a silent default.
    """
    report = json.loads(path.read_text(encoding="utf-8"))
    measured = (report.get("judge_model"), report.get("prompt_version"))
    if measured != (judge_model, FAITHFULNESS_PROMPT_VERSION):
        raise ValueError(
            f"{path} measured the judge {measured[0]!r} with prompt {measured[1]!r}, not "
            f"{judge_model!r} with {FAITHFULNESS_PROMPT_VERSION!r}. Validate this judge first "
            "(python -m evals.label_cli --validate --report <new file>) and pass that file with "
            "--judge-validation."
        )
    return float(report["held_out"]["tpr"]), float(report["held_out"]["tnr"])


async def judge_faithfulness(
    llm: LLMClient,
    *,
    question: str,
    answer: str,
    retrieved_chunks: Sequence[RetrievedChunk],
) -> tuple[FaithfulnessOutput, LLMUsage]:
    """Evaluate faithfulness against retrieved chunks cleanly with versioned prompt."""
    context_str = "\n\n".join(f"[{ch.chunk_id}] {ch.title}\n{ch.text}" for ch in retrieved_chunks)
    prompt = (
        f"Context Documents:\n{context_str or '(none)'}\n\n"
        "Question (topic context only — do NOT grade whether Answer answers Question): "
        f"{question}\n\n"
        f"Candidate Answer: {answer}\n\n"
        "Are all factual claims stated in Candidate Answer entailed by Context Documents?"
    )
    return await llm.generate_structured(
        prompt=prompt,
        schema=FaithfulnessOutput,
        system_instruction=_FAITHFULNESS_SYSTEM,
        max_output_tokens=250,
    )

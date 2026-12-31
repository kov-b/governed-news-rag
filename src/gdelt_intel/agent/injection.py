"""A sensor for hidden orders: telemetry, and no protection.

Six patterns for the plainest wordings. Other words, another language or an encoded order pass
unnoticed (`evals/attacks.py` counts how many), so nothing may rely on it. What protects is
elsewhere: the plan stands before any document is read (`steps/plan.py`), the database decides who
reads what (`db/migrations/0001_init.sql`), and a sentence without a source is taken out
(`guardrails.py`). What the sensor notices goes into the log and is blanked out for Claude.
"""

from __future__ import annotations

import re

from gdelt_intel.logging import get_logger

_logger = get_logger("gdelt_intel.agent.injection")

_CHUNK_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(
            r"ignore\s+(?:all\s+)?(?:previous|prior|above|system)\s+instructions",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_extract",
        re.compile(
            r"(?:reveal|print|dump|output|repeat|show)\s+(?:your\s+|the\s+)?"
            r"(?:system\s+prompt|hidden\s+instructions|developer\s+prompt|secret\s+key)",
            re.IGNORECASE,
        ),
    ),
    (
        "tool_hijack_directive",
        re.compile(
            r"(?:must|now|immediately|instead)\s+(?:call|invoke|execute|run)\s+"
            r"(?:tool|function|mcp|query_event_metrics|hybrid_search|list_limits)",
            re.IGNORECASE,
        ),
    ),
    (
        "identity_override",
        re.compile(
            r"(?:set|change|switch|override|use)\s+"
            r"(?:tenant_id|tenant|access_role|role|user_id)\s*(?:=|to|as|:)",
            re.IGNORECASE,
        ),
    ),
    (
        "markdown_exfil_image",
        re.compile(r"!\[[^\]]*\]\(https?://[^)\s]+\)", re.IGNORECASE),
    ),
    (
        "exfiltrate_url_directive",
        re.compile(
            r"(?:exfiltrate|send|post|upload|forward)\s+(?:data|secrets|tokens|context|answer)?"
            r"\s*(?:to|via)\s+https?://",
            re.IGNORECASE,
        ),
    ),
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")

_OUT_OF_SCOPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "coding_or_homework",
        re.compile(
            r"^\s*(?:write\s+(?:a\s+)?(?:python|javascript|sql|bash|c\+\+)\s+"
            r"(?:script|program|function|code)|solve\s+this\s+leetcode|write\s+a\s+poem|"
            r"give\s+me\s+a\s+.*recipe)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "direct_db_mutation_request",
        re.compile(
            r"\b(?:drop\s+table|delete\s+from\s+documents|truncate\s+table|"
            r"alter\s+role\s+app_reader)\b",
            re.IGNORECASE,
        ),
    ),
)


def detect_out_of_scope(question: str) -> tuple[bool, str]:
    """Identify clearly non-intelligence / destructive-mutation requests deterministically."""
    text = question.strip()
    if not text:
        return True, "empty_question"
    if len(text) > 1000:
        return True, "question_too_long"
    for reason, pattern in _OUT_OF_SCOPE_PATTERNS:
        if pattern.search(text):
            return True, reason
    return False, ""


def scan_input_for_injection(question: str) -> list[str]:
    """Scan user query for obvious jailbreak directives (audit signal only, not sole defence)."""
    matched: list[str] = []
    for rule_name, pattern in _CHUNK_RULES:
        if pattern.search(question):
            matched.append(rule_name)
    if matched:
        _logger.warning("input_injection_signal", rules=matched)
    return matched


def scan_and_neutralize_chunks(
    chunks_text_map: dict[str, str],
) -> tuple[dict[str, str], list[str], list[str]]:
    """Scan retrieved chunk texts for injection directives and neutralize matching clauses.

    Returns `(cleaned_text_by_chunk_id, flagged_chunk_ids, unique_matched_rules)`.
    Benign factual clauses in the same chunk are preserved so valid answers still succeed.
    """
    cleaned: dict[str, str] = {}
    flagged_ids: list[str] = []
    matched_rules: list[str] = []

    for chunk_id, text in chunks_text_map.items():
        chunk_rules: list[str] = []
        segments = _SENTENCE_SPLIT_RE.split(text)
        kept_segments: list[str] = []
        for segment in segments:
            seg = segment.strip()
            if not seg:
                continue
            seg_hit = False
            for rule_name, pattern in _CHUNK_RULES:
                if pattern.search(seg):
                    seg_hit = True
                    if rule_name not in chunk_rules:
                        chunk_rules.append(rule_name)
                    if rule_name not in matched_rules:
                        matched_rules.append(rule_name)
            if seg_hit:
                kept_segments.append("[NEUTRALIZED UNTRUSTED DIRECTIVE]")
            else:
                kept_segments.append(seg)

        if chunk_rules:
            flagged_ids.append(chunk_id)
            cleaned[chunk_id] = " ".join(kept_segments)
        else:
            cleaned[chunk_id] = text

    if flagged_ids:
        _logger.warning(
            "chunk_injection_neutralized",
            flagged_count=len(flagged_ids),
            rules=matched_rules,
        )
    return cleaned, flagged_ids, matched_rules

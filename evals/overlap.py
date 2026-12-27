"""Do practice and test ask the same? And how many questions give the answer away by a number?

    uv run python -m evals.overlap

A test says little if its questions were there to practise with. Three ways it can happen: the same
question word for word, the same sentence with another record or date in it, or nearly the same
words. The last two are found by code here for every set, the ones that people write too.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from evals.people import read
from evals.run import QUESTIONS, share
from evals.saving import save_result
from evals.schemas import load_items

NUMBERED = re.compile(r"\b[A-Z]{3}-\d{4}\b|\bcls_[0-9a-f]+\b")
_MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
#: Two questions with this share of words in common are nearly the same.
NEARLY = 0.8


def pattern(question: str) -> str:
    """A question without what changes from one to the next: numbers, dates and names."""
    text = NUMBERED.sub("#", question)
    text = re.sub(r"(?<=[a-z,] )(?:[A-Z][\w'-]*\s?)+", "@ ", text)
    text = re.sub(rf"\b(?:{_MONTHS})\b", "#", text.lower())
    return " ".join(re.sub(r"[\d][\d,.:-]*", "#", text).split())


def _words(question: str) -> frozenset[str]:
    return frozenset(re.findall(r"[^\W_]+", question.lower()))


def nearly_the_same(a: str, b: str) -> bool:
    one, other = _words(a), _words(b)
    return len(one & other) >= NEARLY * len(one | other) if one and other else False


def across(practice: Sequence[str], test: Sequence[str]) -> dict[str, Any]:
    """How much of a test was there to practise with."""
    known, patterns = set(practice), {pattern(q) for q in practice}
    by_word: dict[str, list[str]] = defaultdict(list)
    for q in practice:
        for word in _words(q):
            by_word[word].append(q)
    near = []
    for q in test:
        candidates = {c for word in _words(q) for c in by_word.get(word, [])}
        near.append(any(nearly_the_same(q, c) for c in candidates))
    return {
        "practice": len(practice),
        "test": len(test),
        "word_for_word": share([q in known for q in test]),
        "same_sentence_other_names": share([pattern(q) in patterns for q in test]),
        "nearly_the_same_words": share(near),
        "test_questions_with_a_record_number": share([bool(NUMBERED.search(q)) for q in test]),
    }


def flagged(lines: Sequence[tuple[str, str]]) -> list[str]:
    """What is wrong with a set that is meant to be in people's own words: (use, question)."""
    out = [f"has a record number: {q}" for _, q in lines if NUMBERED.search(q)]
    practice = [q for use, q in lines if use == "practice"]
    test = [q for use, q in lines if use == "test"]
    out += [
        f"nearly the same in practice and test: {q} / {p}"
        for q in test
        for p in practice
        if q == p or nearly_the_same(q, p) or pattern(q) == pattern(p)
    ]
    return out


def main() -> int:
    def of(folder: Path, split: str) -> list[str]:
        return [i.question for i in load_items(folder / f"{split}.jsonl")]

    people = [(line.use, line.question) for line in read()]
    wrong = flagged(people)
    save_result(
        "overlap",
        {
            "made_by_code": across(of(QUESTIONS, "dev"), of(QUESTIONS, "test")),
            "written_by_people": {"questions": len(people), "flagged": wrong},
        },
    )
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())

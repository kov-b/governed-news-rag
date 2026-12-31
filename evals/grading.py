"""Grade answers in code wherever a question has one right value.

Most practice and test questions ask for a number, a date, a name or a list of events. Code can
check those exactly, for free, and it gives the same verdict every time. Another model is asked only
when code can't tell, for example when an answer is a free-text summary. `None` means just that:
this grader isn't sure, so a judge should decide.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence

from evals.schemas import GoldenItem, TypedGoldAnswer

_UUID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
_CITATION_RE = re.compile(rf"\[?(?:{_UUID}|metrics:\d+)\]?")
#: The app shows sources as [1][2]. Those are not numbers the answer gives.
_FOOTNOTE_RE = re.compile(r"\[\d{1,2}\]")
_CLUSTER_RE = re.compile(r"\bcls_[0-9a-f]{16}\b")
_RECORD_RE = re.compile(r"\b[A-Z]{2,6}-\d{3,8}\b")
_EVENT_CODE_RE = re.compile(
    r"\b(?:CAMEO|root code|event code)\s*(?:code\s*)?\d{2,4}\b", re.IGNORECASE
)
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}\b)")
_NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w]|\.\d)")
_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_COMPOUND_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s+(\w+)(?:\s*;\s*(\d+(?:\.\d+)?)\s+(\w+))+\s*$")

_MONTHS = "January February March April May June July August September October November December"
_MONTH_NO = {name[:3].lower(): i for i, name in enumerate(_MONTHS.split(), start=1)}
_MONTH = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
_MDY_RE = re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.IGNORECASE)
_DMY_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MONTH},?\s+(\d{{4}})\b", re.IGNORECASE)

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty"
).split()
_SMALL_RE = re.compile(rf"\b({'|'.join(_SMALL)})\b", re.IGNORECASE)


def grade_exactly(
    item: GoldenItem, answer: str, *, cited_passages: Sequence[str] = ()
) -> bool | None:
    """Return whether `answer` is right, or `None` if code can't decide."""
    verdict = _compare(item, answer, cited_passages)
    return None if verdict and _in_doubt(item, answer) else verdict


def _compare(item: GoldenItem, answer: str, cited_passages: Sequence[str]) -> bool | None:
    gold = item.gold_answer
    if gold is None:
        return None
    spelled = [v.lower() for v in item.acceptable_variants if not any(c.isdigit() for c in v)]
    if gold.value_type == "number":
        return _says_number(answer, float(gold.value), gold.unit, spelled)
    if gold.value_type == "date":
        return _says_date(answer, str(gold.value), item.question)
    if gold.value_type == "entity":
        return _says_name(answer, gold)
    if gold.value_type == "cluster_id_list":
        return listed_clusters(answer, cited_passages) == [str(c) for c in gold.value]
    if _COMPOUND_RE.match(str(gold.value)):
        parts = [p.split(maxsplit=1) for p in str(gold.value).split(";")]
        verdicts = [_says_number(answer, float(n), unit, []) for n, unit in parts]
        if False in verdicts:
            return False
        return None if None in verdicts else True
    return None


_SENTENCE_RE = re.compile(r"(?<=[^\d])\.\s+|\.\s+(?=[\[A-Z])|\n")
_DENIES_RE = re.compile(r"\b(?:not|no|never|cannot|neither|nor)\b|n't\b", re.IGNORECASE)


def _in_doubt(item: GoldenItem, answer: str) -> bool:
    """The value stands there, but does the answer say it of what was asked?

    "Record X does not set 596.1" has the right figure in it, and so has "record Y sets 596.1". Code
    can't read, so it only looks for one plain sentence with the value: nothing denied, no other
    record alone, no date from elsewhere. Without one the judge decides (evals/audit/REPORT.md).
    """
    gold = item.gold_answer
    if gold is None or gold.value_type == "cluster_id_list":
        return False
    asked = " ".join([item.question, *(t.question for t in item.prior_turns)])
    records = _names(asked)
    window = sorted(find_dates(asked))
    told = [asked, str(gold.value), *item.expected_claims, *(g.text for g in item.gold_spans)]
    known = find_dates(" ".join(told))

    def plain(sentence: str) -> bool:
        named = _names(sentence)
        return (
            not _DENIES_RE.search(sentence.replace("not specified below", ""))  # a CAMEO name
            and (not named or bool(named & records))
            and all(
                not known  # the question has no date to hold it against
                or d in known
                or (len(window) > 1 and window[0] <= d <= window[-1])
                for d in find_dates(sentence)
            )
        )

    sentences = _SENTENCE_RE.split(answer)
    parts = str(gold.value).split(";") if gold.value_type == "text" else [str(gold.value)]
    return not all(any(plain(s) and _has(s, part, item) for s in sentences) for part in parts)


def _names(text: str) -> set[str]:
    return set(_RECORD_RE.findall(text)) | set(_CLUSTER_RE.findall(text))


def _has(sentence: str, value: str, item: GoldenItem) -> bool:
    if gold_dates := find_dates(value):
        return gold_dates <= find_dates(sentence)
    said = sentence.lower()
    text = _SMALL_RE.sub(lambda m: str(_SMALL.index(m.group(1).lower())), said)
    number = re.match(r"\s*(\d+(?:\.\d+)?)", value)
    if number is None:
        return " ".join(value.lower().split()) in " ".join(text.split())
    if any(v.lower() in said for v in item.acceptable_variants if not v[:1].isdigit()):
        return True
    figures = _NUMBER_RE.findall(_THOUSANDS_RE.sub("", text).replace("_", " ").replace("%", " "))
    return float(number[1]) in {float(f) for f in figures}


def listed_clusters(answer: str, cited_passages: Sequence[str]) -> list[str]:
    """Event clusters an answer lists: named in its text, else those of the passages it cites."""
    named = _CLUSTER_RE.findall(answer)
    if not named:
        named = [c for passage in cited_passages for c in _CLUSTER_RE.findall(passage)[:1]]
    return list(dict.fromkeys(named))


def find_dates(text: str) -> set[str]:
    """Return every full date in the text as YYYY-MM-DD, however it is written."""
    parts = [(int(y), int(m), int(d)) for y, m, d in _ISO_RE.findall(text)]
    parts += [(int(y), _MONTH_NO[m.lower()], int(d)) for m, d, y in _MDY_RE.findall(text)]
    parts += [(int(y), _MONTH_NO[m.lower()], int(d)) for d, m, y in _DMY_RE.findall(text)]
    found = set()
    for year, month, day in parts:
        try:
            found.add(dt.date(year, month, day).isoformat())
        except ValueError:
            continue
    return found


def _says_date(answer: str, gold: str, question: str) -> bool | None:
    dates = find_dates(answer)
    if gold not in dates:
        return False
    # A date copied from the question is not a second answer.
    return None if dates - {gold} - find_dates(question) else True


def _says_name(answer: str, gold: TypedGoldAnswer) -> bool | None:
    text = " ".join(_CLUSTER_RE.sub(" ", _CITATION_RE.sub(" ", answer)).lower().split())
    value = " ".join(str(gold.value).lower().split())
    if value.isdigit():
        return re.search(rf"(?<!\d){value}(?!\d)", _ISO_RE.sub(" ", text)) is not None
    return True if value in text else None


def _says_number(answer: str, value: float, unit: str, spelled: Sequence[str]) -> bool | None:
    """Compare the number the answer gives *for this unit*: "6 mentions across 2 sources" is not 2
    mentions."""
    text = answer
    for noise in (_CITATION_RE, _FOOTNOTE_RE, _CLUSTER_RE, _RECORD_RE, _EVENT_CODE_RE):
        text = noise.sub(" ", text)
    for date in (_ISO_RE, _MDY_RE, _DMY_RE):
        text = date.sub(" ", text)
    for words in spelled:
        text = re.sub(re.escape(words), f"{value:g}", text, flags=re.IGNORECASE)
    text = _THOUSANDS_RE.sub("", text).replace("%", " percent").replace("_", " ")
    text = _SMALL_RE.sub(lambda m: str(_SMALL.index(m.group(1).lower())), text)

    names = "|".join(re.escape(w.rstrip("s")) for w in unit.lower().replace("_", " ").split())
    unit_re = re.compile(rf"\b(?:{names})s?\b", re.IGNORECASE) if names else None
    hits = list(_NUMBER_RE.finditer(text))
    after, before = set(), set()
    for i, hit in enumerate(hits):
        start = hits[i - 1].end() if i else 0
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        if unit_re is None:
            continue
        if unit_re.search(_same_sentence(text[hit.end() : end])):
            after.add(float(hit.group()))
        elif unit_re.search(_same_sentence(text[start : hit.start()], last=True)):
            before.add(float(hit.group()))

    given = after or before
    if given:
        if given == {value}:
            return True
        # Another number stands next to the unit: "615. This is the sum of the 20 days, ...events".
        # A large number doesn't turn up by accident, so whether it is the answer is for the judge.
        written = {float(h.group()) for h in hits}
        return None if value in given or (value >= 100 and value in written) else False
    if value not in {float(h.group()) for h in hits}:
        return False
    return True if value >= 100 else None


def _same_sentence(text: str, *, last: bool = False) -> str:
    pieces = re.split(r"(?<=[^\d])\.\s|\n", text)
    return pieces[-1] if last else pieces[0]

"""Does a sentence give a limit to the place and the record that it belongs to?

A limit from `list_limits` needs no quoted words, because its row is the proof. So the figure alone
isn't enough: "Rotterdam may hold 970 tonnes" stood on the row of Busan, and so did a list with two
places changed round. A sentence that code can't read, for instance because the place stands there
in Japanese, needs the record number beside the figure, or words quoted from the file.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from gdelt_intel.agent.limits import town_of
from gdelt_intel.retrieval.limits import folded

#: Japanese and Chinese have no blanks: for \b and \w the letter before "960" would belong to it
_RECORD = re.compile(r"\b[a-z]{3}-\d{4}\b", re.ASCII)
Place = tuple[int, str]


def figure_in(text: str, figure: float) -> list[int]:
    """Where a sentence has this figure: 960 or 960.0, 1,050 or 1.050, 895.1 or 895,1."""
    plain = re.escape(f"{figure:.10g}").replace(r"\.", "[.,]")
    whole = f"{int(figure):,}".replace(",", "[., ]?") if figure == int(figure) else plain
    found = re.finditer(rf"(?<![A-Za-z0-9.,-])(?:{plain}|{whole})(?:[.,]0+)?(?![\d]|[.,]\d)", text)
    return [m.start() for m in found]


def are_in_their_place(
    sentence: str,
    asked: str,
    cited: Sequence[Mapping[str, Any]],
    known: Iterable[Mapping[str, Any]],
) -> bool:
    """``cited``: the rows that this sentence rests on. ``known``: every row that was read, so that
    the name of another place is recognized. ``asked``: what the person wrote. An answer about the
    only place they named needn't name it again."""
    text, question = folded(sentence), folded(asked)
    figures: dict[int, list[Mapping[str, Any]]] = {}
    for row in cited:
        for at in figure_in(text, float(row["limit"])):
            figures.setdefault(at, []).append(row)
    towns = {town_of(str(row["place"])) for row in [*cited, *known]}
    in_text = [(m.start(), m.group()) for m in _RECORD.finditer(text)]
    places = sorted(
        (m.start(), town)
        for town in towns
        for m in re.finditer(rf"\b{re.escape(town)}", text, re.ASCII)
    )
    if not in_text and not places:
        return all(
            any(town_of(str(r["place"])) in question or _record(r) in question for r in rows)
            for rows in figures.values()
        )
    return _fit(figures, in_text, _record) and _fit(
        figures, places, lambda row: town_of(str(row["place"]))
    )


def _record(row: Mapping[str, Any]) -> str:
    return str(row["record"]).lower()


def _fit(
    figures: Mapping[int, Sequence[Mapping[str, Any]]],
    names: Sequence[Place],
    of: Callable[[Mapping[str, Any]], str],
) -> bool:
    """Whether some way to read the sentence gives each figure to its own name. People write "Busan
    with 970", "970 in Busan", or first the names and then the figures, but they don't mix these."""
    if not names:
        return True
    if len(figures) == 1:  # "Antwerp can wait longer than Jurong, 882 hours": code can't tell more
        return any(
            of(row) == name for rows in figures.values() for row in rows for _, name in names
        )
    order = sorted(figures)
    before = [([n for at, n in names if at < f] or [names[0][1]])[-1] for f in order]
    after = [([n for at, n in names if at > f] or [names[-1][1]])[0] for f in order]
    ways = [before, after]
    if len(names) == len(order):
        ways.append([name for _, name in names])
    return any(
        all(any(of(row) == name for row in figures[f]) for f, name in zip(order, way, strict=True))
        for way in ways
    )

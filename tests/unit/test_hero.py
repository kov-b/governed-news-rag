"""The picture at the top of the README has four numbers. A picture carries no source mark, so they
are held here against the files they come from."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

RESULTS = Path("evals/results")


def saved(name: str) -> dict[str, Any]:
    return dict(json.loads((RESULTS / f"{name}.json").read_text()))


@pytest.mark.parametrize("picture", ["hero", "hero-phone"])
def test_the_numbers_of_the_picture_are_those_of_the_results(picture: str) -> None:
    drawn = Path(f"docs/pictures/{picture}.svg").read_text()
    big = re.findall(r'font-size="3[78]"[^>]*>([^<]+)</text>', drawn)
    leaks, twins = saved("access__2026-12-26"), saved("twins__2026-12-31T06-41-51Z")["asked"]
    app = saved("test__2026-12-22T23-26-14Z")["systems"]["agent"]
    assert big == [
        f"{leaks['leaks']} of {leaks['probes']:,}",
        f"{twins['outsiders']['answers_that_differ']} of {twins['outsiders']['questions']:,}",
        f"{app['correct']['count']} of {app['correct']['of']}",
        f"US${app['cost_usd_per_1000']:.2f}",
    ]
    alt = re.search(
        r'src="docs/pictures/hero.svg"[^>]*alt="([^"]+)"', Path("README.md").read_text()
    )
    assert alt and all(number in alt[1] for number in big)

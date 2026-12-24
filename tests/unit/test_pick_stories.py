"""Which stories the demo knows. Visitors ask "What happened in Japan?", so places must be right."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from scripts.build_data import read_stories
from scripts.pick_stories import bears_out, is_story, pick

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("title", "country", "place", "fits"),
    [
        ("Tearful fans mourn death of Japan's beloved monkey Punch", "JP", "Japan", True),
        ("Billy Ray Cyrus Shares Snapshot From Miley's Wedding Day", "JP", "Tokyo, Japan", False),
        ("Tiger that escaped from zoo spotted on road in Chennai", "IN", "Chennai, India", True),
        ("Osaka opens its doors to the world once more", "JP", "Japan", True),  # GDELT's own word
        ("Trump threatens troop withdrawals if government shuts down", "US", "Texas", True),
        ("Trump threatens troop withdrawals if government shuts down", "UA", "Ukraine", False),
        ("Google rolls out new search homepage with AI chat", None, None, True),  # nowhere is fine
    ],
)
def test_a_story_is_where_its_headline_says(
    title: str, country: str | None, place: str | None, fits: bool
) -> None:
    assert bears_out(title, country, place, {"JAPANESE", "OSAKA"}) is fits


def test_reports_that_often_name_private_people_are_left_out() -> None:
    assert is_story("Tiger that escaped from zoo returns to forest")
    for title in (
        "Woman dies by suicide in Delhi, 2 held",
        "Local man arrested after a long chase",
    ):
        assert not is_story(title), title


def test_a_day_that_has_too_few_is_filled_up() -> None:
    rows = [
        {"title": f"Story number {i} of a quiet day", "event_date": "2026-12-01", "cluster_id": i}
        for i in range(5)
    ]
    chosen = pick([{**r, "text": ""} for r in rows], per_day=3)
    assert [s["cluster_id"] for s in chosen] == [0, 1, 2]  # in the order given


def test_the_demo_has_hardly_a_story_in_the_wrong_place() -> None:
    """In the first choice 1,309 of 3,000 headlines didn't bear out their place. GDELT's own names
    aren't in the repository, so a few right ones look wrong here."""
    text = gzip.decompress(Path("data/demo/stories.jsonl.gz").read_bytes()).decode()
    stories = [json.loads(line) for line in text.splitlines()]
    wrong = [
        s["title"]
        for s in stories
        if not bears_out(s["title"], s["action_country_iso2"], s["action_geo_name"], ())
    ]
    assert len(wrong) < len(stories) / 10, wrong[:20]


def test_the_demo_knows_the_picked_stories_and_nothing_else() -> None:
    """The events of the automatic checks were in it as well: 535 of them, unpicked. A protest in
    Philadelphia came up as news from Gaza."""
    lines = Path("data/sample/events.jsonl").read_text(encoding="utf-8").splitlines()
    for_checks = {json.loads(line)["cluster_id"]: json.loads(line)["title"] for line in lines}
    demo = {story["cluster_id"]: story["title"] for story in read_stories()}
    assert len(demo) == 3000
    assert any(
        "Philadelphia" in (t or "") or "Chris Rabb" in (t or "") for t in for_checks.values()
    )
    assert not any("Chris Rabb" in title for title in demo.values())
    assert len(for_checks.keys() & demo.keys()) < 50  # a few were picked as well

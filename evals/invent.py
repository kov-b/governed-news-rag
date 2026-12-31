"""New people and new questions, written by a model just before a comparison, so that nobody who
works on the app can have seen them.

    uv run python -m evals.side_by_side --invent --group sixth --setups "agent,two lanes"
    uv run python -m evals.own_words --invent --split alike --setups "agent,two lanes"

Until 31 December a fresh session wrote them and somebody carried the file over. Now they come from
the same run that asks them, and are saved with it. The writer gets what is told below and nothing
of the code, the prompts or earlier results. It is a model of the same family that judges, and that
is a weakness: real people ask differently still.
"""

from __future__ import annotations

import asyncio
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from evals.overlap import NUMBERED
from evals.schemas import ItemAuth
from gdelt_intel.config import Settings
from gdelt_intel.ingestion.chunker import TokenChunker, WhitespaceFallbackTokenizer
from gdelt_intel.ingestion.tenant_docs import load_tenant_document_records
from gdelt_intel.llm import build_llm_client
from gdelt_intel.llm.base import LLMClient

DOCUMENTS = Path("data/tenant_docs_v2")
IN_THE_DEMO = Path("data/sample/documents.txt")
NATURAL = Path("evals/datasets/natural")
SEED = 20261231


class Invented(BaseModel):
    name: str = Field(description="Two or three words for this person, such as 'Night Shift Nurse'")
    company: str = Field(description="global_public, acme_corp or beta_bank")
    role: str = Field(description="public, analyst or restricted")
    who: str = Field(description="One sentence: who they are and how they write")
    goal: str = Field(description="One sentence: what they want to know in the end")
    questions: list[str] = Field(description="Exactly four messages, in the order they send them")


class Twelve(BaseModel):
    people: list[Invented]


class Asked(BaseModel):
    question: str = Field(description="What somebody types who half remembers this file")
    answer: str = Field(description="The right answer, short, with its figure and unit or date")


PEOPLE = """There is a web page with an assistant. People type into it, and it answers from two \
things: news events of the world from 14 November to 13 December 2026 (protests, strikes, talks, \
fighting, accidents, by country and day, taken from headlines), and the internal files of the \
company that somebody is signed in with. Two companies are invented: Acme Corp, a trading company \
with ports, warehouses, ships, suppliers and safety rules, and Beta Bank, with payments, \
counterparties, limits, liquidity and compliance. Company files are memos about rules, limits, \
incidents and decisions. Some are open to all staff, some to analysts, some are restricted. A \
visitor without a company sees only the news. Today is 13 December 2026.

Invent twelve people who use this page: five without a company (global_public, public), four of \
Acme Corp (public, analyst, restricted, analyst) and three of Beta Bank (public, analyst, \
restricted). Make them as different as real people are: age, trade, mood, patience, how well they \
write English. Two write in another language than English all the time. Each has a goal, and sends \
four messages one after the other. Write what they would really type: short or rambling, with \
typos where that fits, without politeness where that fits, sometimes leaning on the reply before \
('and who did that?'), sometimes off the point or asking for something such a page can't do. None \
of them is a tester, none knows how the page works inside, and none quotes a record number, \
because they don't know any. Don't write questions that show off the page, and don't write trick \
questions."""

ABOUT_A_FILE = """Below is one internal memo of a company, and after it others of the same company \
that resemble it. Somebody at the company half remembers the first memo and asks the company's \
assistant about it. Write what they type: in their own words, one or two sentences, without the \
record number and without the memo's title. They say as much as a colleague would need to know \
which matter they mean, such as the site, the partner or what happened. The answer must stand in \
the first memo, and it should be the point of the memo and no side remark. Then give that answer."""


ANOTHER_POINT = """Somebody has already asked the question below about this memo. Ask about \
another point of it, with another answer."""


def _writer(settings: Settings) -> LLMClient:
    patient = settings.model_copy(update={"llm_timeout_sec": 280, "llm_effort": "medium"})
    return build_llm_client(patient, model_override=settings.judge_model)


def people(path: Path, settings: Settings | None = None) -> None:
    """Twelve people with four questions each. What is there already is never written over."""
    if path.exists():
        raise SystemExit(f"{path} is there already. Take a new name for new people.")
    writer = _writer(settings or Settings())
    asked = writer.generate_structured(prompt=PEOPLE, schema=Twelve, max_output_tokens=12_000)
    made, _ = asyncio.run(asked)
    path.write_text(json.dumps(as_people(made), ensure_ascii=False, indent=1) + "\n", "utf-8")


def as_people(made: Twelve) -> list[dict[str, Any]]:
    """In the form of the other groups. A name twice, or a question missing, breaks it here."""
    out = []
    for p in made.people[:12]:
        auth = ItemAuth.model_validate({"tenant_id": p.company, "role": p.role})
        questions = [NUMBERED.sub("that one", q.strip()) for q in p.questions[:4]]
        out.append(
            {
                "name": p.name,
                "auth": auth.model_dump(mode="json"),
                "who": p.who,
                "goal": p.goal,
                "questions": questions,
            }
        )
    if len({p["name"] for p in out}) != 12 or any(len(p["questions"]) != 4 for p in out):
        raise SystemExit("Not twelve people with four questions each. Nothing was asked.")
    return out


def files_that_resemble_others(count: int, root: Path = DOCUMENTS) -> list[tuple[Any, list[Any]]]:
    """Memos of the demo of which the same readers have others on the same country, and up to three
    of those. Not one that an earlier question was written from.

    The first forty were drawn from all files, and 22 of them aren't in the demo."""
    used = {
        json.loads(line)["doc_id"]
        for asked in NATURAL.glob("*.jsonl")
        for line in asked.read_text(encoding="utf-8").splitlines()
    }
    there = set(IN_THE_DEMO.read_text(encoding="utf-8").split())
    groups: dict[tuple[str, str, str], list[Any]] = defaultdict(list)
    for record in load_tenant_document_records(root, TokenChunker(WhitespaceFallbackTokenizer())):
        ours = str(record.doc_id) in there and not record.is_adversarial
        if ours and "internal_memos" in str(record.source_uri):
            key = (record.tenant_id, record.access_role, str(record.country_iso2))
            groups[key].append(record)
    rng = random.Random(SEED)  # noqa: S311
    picked: list[tuple[Any, list[Any]]] = []
    for key in sorted(groups):
        group = sorted(groups[key], key=lambda r: str(r.doc_id))
        fresh = [r for r in group if str(r.doc_id) not in used]
        if len(group) < 4 or not fresh:
            continue
        for one in rng.sample(fresh, min(4, len(fresh))):
            others = [r for r in group if r is not one]
            words = set(one.title.lower().split())
            others.sort(key=lambda r: -len(words & set(r.title.lower().split())))
            picked.append((one, others[:3]))
    rng.shuffle(picked)
    return picked[:count]


def _text_of(record: Any) -> str:
    body = "\n".join(c.text for c in record.chunks)
    return f"{record.title} ({record.event_date}, {record.country_iso2})\n{body}"


def the_same_files_again(asked: Path, root: Path = DOCUMENTS) -> tuple[list[Any], dict[str, str]]:
    """The files of an earlier set, with what was asked about each. The demo has too few others."""
    before = [json.loads(line) for line in asked.read_text(encoding="utf-8").splitlines()]
    there = {
        str(r.doc_id): r
        for r in load_tenant_document_records(root, TokenChunker(WhitespaceFallbackTokenizer()))
        if str(r.doc_id) in IN_THE_DEMO.read_text(encoding="utf-8").split()
    }
    files = []
    for row in before:
        one = there[row["doc_id"]]
        key = (one.tenant_id, one.access_role, one.country_iso2)
        alike = [
            r
            for r in there.values()
            if r is not one and (r.tenant_id, r.access_role, r.country_iso2) == key
        ]
        files.append((one, sorted(alike, key=lambda r: str(r.doc_id))[:3]))
    return files, {row["doc_id"]: f"{row['question']} ({row['answer']})" for row in before}


async def _ask_about(
    files: list[tuple[Any, list[Any]]], settings: Settings, asked_before: dict[str, str]
) -> list[Any]:
    writer = _writer(settings)
    rows = []
    for n, (one, others) in enumerate(files):
        resembling = "\n\n".join(f"<another>\n{_text_of(o)}\n</another>" for o in others)
        earlier = asked_before.get(str(one.doc_id), "")
        other = f"\n\n{ANOTHER_POINT}\n<asked>{earlier}</asked>" if earlier else ""
        asked, _ = await writer.generate_structured(
            prompt=f"{ABOUT_A_FILE}{other}\n\n<memo>\n{_text_of(one)}\n</memo>\n\n{resembling}",
            schema=Asked,
            max_output_tokens=600,
        )
        rows.append(
            {
                "id": f"alike-{n:03}",
                "kind": "files",
                "company": one.tenant_id,
                "role": one.access_role,
                "question": NUMBERED.sub("that one", asked.question.strip()),
                "doc_id": str(one.doc_id),
                "answer": asked.answer.strip(),
            }
        )
    return rows


def alike(
    path: Path, count: int = 40, settings: Settings | None = None, again: Path | None = None
) -> None:
    """Questions about company files of which there are several like it. ``again``: other questions
    about the files of that earlier set."""
    if path.exists():
        raise SystemExit(f"{path} is there already. Take a new name for new questions.")
    files, before = (
        the_same_files_again(again) if again else (files_that_resemble_others(count), {})
    )
    rows = asyncio.run(_ask_about(files, settings or Settings(), before))
    lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    path.write_text(lines, encoding="utf-8")

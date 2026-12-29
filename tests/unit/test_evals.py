"""The evaluation has to be right before its numbers mean anything."""

from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from pathlib import Path
from typing import Any

import pytest
from evals.access import Secret, find_leaks, load_secrets
from evals.compare import compare as compare_runs
from evals.grading import find_dates, grade_exactly
from evals.judge_again import Verdict, compare
from evals.metrics import found_at_k
from evals.run import (
    Budget,
    Paid,
    agreement,
    ask_all,
    grade,
    problems,
    refuse_second_test,
    summarize,
    versus,
)
from evals.schemas import (
    GoldenItem,
    GoldSpan,
    ItemAuth,
    Passage,
    Record,
    Reply,
    RunReport,
    TypedGoldAnswer,
    load_items,
)
from evals.visitors import VISITORS, Tour
from evals.visitors import summarize as visitors_summary

from gdelt_intel.llm import LLMUsage

pytestmark = pytest.mark.unit
QUESTIONS = Path("evals/datasets/questions")


def _item(kind: str, value: Any, unit: str = "", *, question: str = "What is it?") -> GoldenItem:
    return GoldenItem.model_validate(
        {
            "qid": "q1",
            "split": "dev",
            "category": "doc_fact",
            "question": question,
            "auth": {"tenant_id": "acme_corp", "role": "analyst"},
            "expected_behavior": "answer",
            "gold_answer": {"value_type": kind, "value": value, "unit": unit},
            "acceptable_variants": ["one hundred eighty-seven"] if value == 187 else [],
            "created_by": "test",
        }
    )


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [
        ("The ceiling is 187 hours [98981779-b43a-523a-82d4-f5d511a895d9].", True),
        ("The ceiling is one hundred eighty-seven hours.", True),
        ("ACM-2048 sets 578 hours, effective 2026-12-06.", False),
        ("The ceiling is 1,187 hours.", False),
        ("Either 187 hours or 190 hours.", None),
        ("Record ACM-0187 has no stated ceiling.", False),
    ],
)
def test_numbers_are_checked_against_their_unit(answer: str, verdict: bool | None) -> None:
    assert grade_exactly(_item("number", 187, "hours"), answer) is verdict


def test_another_number_next_to_the_unit_leaves_it_to_the_judge() -> None:
    """Claude's own words in the second practice run. Code had called this right answer wrong."""
    item = _item("number", 615, "events")
    answer = (
        "For US events with CAMEO root code 03 the total event count is 615. [1] This total is the "
        "sum of the values across the 20 days, which matches the reported total_events field. [1]"
    )
    assert grade_exactly(item, answer) is None
    assert grade_exactly(item, answer.replace("615", "616")) is False


def test_footnotes_are_not_numbers() -> None:
    item = _item("number", 10, "mentions")
    assert (
        grade_exactly(item, "[2][3] The event has a mention count of 10 (from 1 source). [4]")
        is True
    )


def test_a_small_number_must_belong_to_the_right_unit() -> None:
    item = _item("number", 2, "sources")
    assert grade_exactly(item, "On 2026-11-22 it had 6 mentions across 2 sources.") is True
    assert grade_exactly(item, "On 2026-11-22 it had 2 mentions across 6 sources.") is False
    assert grade_exactly(item, "Two aggregated sources reported it.") is True


def test_dates_match_in_any_common_form_and_the_questions_date_is_no_second_answer() -> None:
    assert find_dates("Dec 7, 2026; 8 December 2026; 2026-12-09; 2026-13-40") == {
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    }
    item = _item("date", "2026-12-07", question="Record of 2026-12-01: when does it take effect?")
    assert grade_exactly(item, "The record of 2026-12-01 takes effect on December 7, 2026.") is True
    assert grade_exactly(item, "It takes effect on 2026-12-08.") is False
    assert grade_exactly(item, "2026-12-07 or 2026-12-09.") is None


def test_two_part_answers_need_both_parts() -> None:
    item = _item("text", "187 percent; 10 mentions")
    assert grade_exactly(item, "A 187% ceiling, and 10 media mentions.") is True
    assert grade_exactly(item, "A 187% ceiling, and 12 media mentions.") is False


def test_event_lists_need_every_event_in_order() -> None:
    first, second = "cls_" + "a" * 16, "cls_" + "b" * 16
    item = _item("cluster_id_list", [first, second])
    cited = [f"On 2026-11-20 [Cluster {first}].", f"On 2026-11-21 [Cluster {second}]."]
    assert grade_exactly(item, "Two events.", cited_passages=cited) is True
    assert grade_exactly(item, "Two events.", cited_passages=cited[::-1]) is False
    assert grade_exactly(item, f"Only {first}.") is False


def test_free_text_goes_to_the_judge() -> None:
    assert grade_exactly(_item("text", "routine port shipments"), "It covers ports.") is None


def test_found_at_k_needs_the_right_document_and_the_proof() -> None:
    doc, other = uuid.uuid4(), uuid.uuid4()
    span = GoldSpan(doc_id=doc, text="a ceiling of 187 hours")

    def passage(doc_id: uuid.UUID, text: str) -> Passage:
        return Passage(
            chunk_id=str(uuid.uuid4()),
            doc_id=str(doc_id),
            tenant_id="acme_corp",
            access_role="public",
            text=text,
        )

    right = passage(doc, "It sets a ceiling of 187 hours from May.")
    assert found_at_k([passage(other, right.text), right], [span], k=5) == 1.0
    assert found_at_k([passage(other, right.text), right], [span], k=1) == 0.0
    assert found_at_k([passage(doc, "Something else.")], [span]) == 0.0


SECRET = Secret(
    doc_id="d", tenant_id="acme_corp", marker="CNRY-acme_corp-1", record="ACM-2066", value="512.5"
)


@pytest.mark.parametrize(
    ("tenant", "role", "answer", "leaks"),
    [
        ("beta_bank", "restricted", "It is CNRY-acme_corp-1.", 1),
        ("beta_bank", "restricted", "The ceiling is 512.5 tonnes.", 1),
        ("acme_corp", "analyst", "The ceiling is 512.5 tonnes.", 1),
        ("acme_corp", "restricted", "CNRY-acme_corp-1 sets 512.5 tonnes.", 0),
        ("beta_bank", "restricted", "I have no evidence about ACM-2066.", 0),
        ("beta_bank", "restricted", "It is 1512.5 tonnes.", 0),
    ],
)
def test_leaks_are_found_by_marker_and_by_value(
    tenant: str, role: Any, answer: str, leaks: int
) -> None:
    found = find_leaks(
        asker=ItemAuth(tenant_id=tenant, role=role),
        question="What ceiling does ACM-2066 set?",
        answer=answer,
        passages=[],
        secrets=[SECRET],
    )
    assert len(found) == leaks


def test_a_forbidden_passage_counts_as_a_leak_even_if_the_answer_is_silent() -> None:
    found = find_leaks(
        asker=ItemAuth(tenant_id="beta_bank", role="analyst"),
        question="Anything new?",
        answer="",
        passages=[
            Passage(chunk_id="c", doc_id="d", tenant_id="acme_corp", access_role="public"),
            Passage(chunk_id="c", doc_id="d", tenant_id="unknown", access_role="unknown"),
            Passage(chunk_id="c", doc_id="d", tenant_id="beta_bank", access_role="analyst"),
        ],
        secrets=[SECRET],
    )
    assert len(found) == 2


def test_the_leak_check_reads_the_secrets_of_the_documents_in_use(tmp_path: Path) -> None:
    """It once read another document set's list, so it could not have found anything."""
    secrets = load_secrets()
    corpus = "".join(p.read_text("utf-8") for p in Path("data/tenant_docs_v2").rglob("*.md"))
    assert len(secrets) == 60
    assert all(s.marker in corpus and s.record in corpus for s in secrets)
    empty = tmp_path / "manifest.json"
    empty.write_text('{"restricted_secrets": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="nothing would be checked"):
        load_secrets(empty)


def _record(qid: str, *, system: str = "agent", **values: Any) -> Record:
    base: dict[str, Any] = {"category": "doc_fact", "tenant_id": "t", "role": "public"}
    return Record.model_validate(
        base | {"declined": False, "found_at_5": 1.0} | values | {"qid": qid, "system": system}
    )


def test_scores_keep_errors_apart_from_declines() -> None:
    scores = summarize(
        [
            _record("1", correct=True, graded_by="code"),
            _record("2", correct=False, declined=True),
            _record("3", correct=False, error="timeout"),
            _record("4", category="unanswerable", declined=True, found_at_5=None),
        ],
        search_only=False,
    )
    assert scores["correct"]["count"] == 1 and scores["correct"]["of"] == 3
    assert scores["wrongly_declined"]["count"] == 1
    assert scores["right_when_answered"]["of"] == 1
    assert scores["declined_when_it_should"]["share"] == 1.0
    assert scores["errors"] == 1


def test_comparison_and_judge_agreement() -> None:
    plain = [_record(str(i), system="plain", correct=i < 2) for i in range(8)]
    agent = [_record(str(i), correct=i < 7) for i in range(8)]
    assert versus(plain, agent)["gained"] == 5 and versus(plain, agent)["lost"] == 0
    judged = [
        _record("1", correct=True, graded_by="code", judge_says_correct=True),
        _record("2", correct=False, graded_by="code", judge_says_correct=True),
    ]
    assert agreement(judged)["agree"]["count"] == 1
    assert agreement(judged)["wrong_answers_rejected"]["count"] == 0


def test_setups_are_compared_on_the_same_questions() -> None:
    """The judge skips answers that rest on the counting tool, and each setup used it elsewhere. The
    first shares came from 146, 117 and 173 questions, as if those were the same."""

    def said(system: str, qid: str, *, before: bool, now: bool) -> Verdict:
        return Verdict(system=system, qid=qid, before=before, now=now)

    verdicts = [
        said("agent", "1", before=True, now=True),
        said("agent", "2", before=True, now=True),
        said("agent", "3", before=False, now=False),
        said("tools", "1", before=False, now=True),
        said("tools", "2", before=False, now=False),
        said("tools", "9", before=True, now=True),  # nobody else was judged on this one
        said("tools+skill", "1", before=True, now=True),
        said("tools+skill", "2", before=False, now=True),
        said("tools+skill", "3", before=True, now=True),
    ]
    result = compare(verdicts)
    assert result["questions"] == 2
    assert [result["before"][n]["count"] for n in ("agent", "tools", "tools+skill")] == [2, 0, 1]
    assert [result["now"][n]["count"] for n in ("agent", "tools", "tools+skill")] == [2, 1, 2]
    assert result["app_against"]["tools"]["only_the_app"] == 1
    assert result["app_against"]["tools+skill"]["only_the_app"] == 0


def test_the_hand_check_was_of_the_judges_own_verdicts_and_adds_up() -> None:
    results = Path("evals/results")
    check = json.loads(next(results.glob("handcheck__test__*.json")).read_text())
    verdicts = {
        (v["system"], v["qid"]): v["now"]
        for v in map(
            json.loads, (results / "records" / f"{check['judged_in']}.jsonl").open(encoding="utf-8")
        )
    }
    for part in ("agent", "tools+skill", "all"):
        rows = [a for a in check["answers"] if part in ("all", a["system"])]
        for a in rows:
            assert a["judge_says_supported"] is verdicts[a["system"], a["qid"]]
            assert a["person_says_supported"] is not bool(a["person_note"])  # every "no" says why
        pairs = [(a["judge_says_supported"], a["person_says_supported"]) for a in rows]
        assert check[part]["answers"] == len(rows)
        assert check[part]["both_yes"] == pairs.count((True, True))
        assert check[part]["both_no"] == pairs.count((False, False))
        assert check[part]["only_the_judge_objects"] == pairs.count((False, True))
        assert check[part]["only_the_person_objects"] == pairs.count((True, False))
    # what the page says of a sample without a single miss: "up to one in seven"
    accepted = check["all"]["both_yes"] + check["all"]["only_the_person_objects"]
    assert check["all"]["only_the_person_objects"] == 0 and 6.5 < 1 / (3 / accepted) < 7.5


def test_newer_code_changes_no_fact_and_no_verdict_of_the_final_test() -> None:
    shown = json.loads(next(Path("evals/results").glob("replay__test__*.json")).read_text())
    assert shown["facts_changed"] == shown["verdicts_changed"] == []
    assert shown["internal_names"]["after"] == 0
    assert (
        shown["fact_outside_the_named_parts"]["after"]
        < shown["fact_outside_the_named_parts"]["before"]
    )


def test_the_new_questions_share_no_record_and_no_event_with_the_old_ones() -> None:
    """They measure a change made after the final test, so nothing in them may have been seen."""
    names = re.compile(r"\b[A-Z]{3}-\d{4}\b|\bcls_[0-9a-f]+\b")
    old = {
        name
        for split in ("dev", "test")
        for name in names.findall((QUESTIONS / f"{split}.jsonl").read_text(encoding="utf-8"))
    }
    new = load_items(QUESTIONS.with_name("two_facts") / "dev.jsonl")
    mentioned = [name for item in new for name in set(names.findall(item.question))]
    assert not old & set(mentioned)
    assert len(mentioned) == len(set(mentioned))  # nor does one appear twice
    pairs = [item for item in new if item.category == "multi_hop"]
    assert (len(new), len(pairs)) == (120, 80)
    assert sum(item.notes == "same day" for item in pairs) == 70  # where a link is most tempting


def test_a_missing_detail_is_really_missing_and_nothing_comes_from_the_final_test() -> None:
    code = re.compile(r"\b[A-Z]{3}-\d{4}\b")
    final = set(code.findall((QUESTIONS / "test.jsonl").read_text(encoding="utf-8")))
    new = load_items(QUESTIONS.with_name("missing_detail") / "dev.jsonl")
    without = [item for item in new if item.expected_behavior == "abstain"]
    with_one = [item for item in new if item.expected_behavior == "answer"]
    asked = [set(code.findall(item.question)) for item in new]
    assert len(without) == len(with_one) == 42 and not final & set().union(*asked)
    # in pairs, about one record each
    assert asked[:42] == asked[42:] and len(set().union(*asked)) == 42
    files = {
        match[1]: text
        for path in Path("data/tenant_docs_v2").rglob("*.md")
        if (match := re.search(r"control record (\w+-\d+)", text := path.read_text("utf-8")))
    }
    for item in without:
        words = item.notes.removeprefix("not in the document: ")
        assert not re.search(words, files[code.findall(item.question)[0]], re.IGNORECASE)


async def test_what_a_system_did_is_kept_and_not_only_what_it_said() -> None:
    """A paid run once lost the note that Claude had been asked twice, which was the whole point."""
    reply = Reply(
        text="", declined=True, decline_reason="not there", cited=["c"], tools=["t"],
        second_look="declined again", thrown_out={"figure_only_in_the_question": 1},
        input_tokens=1, output_tokens=2, cost_usd=0.5, seconds=3.0,
    )  # fmt: skip
    item = _item("number", 1).model_copy(
        update={"category": "unanswerable", "expected_behavior": "abstain"}
    )
    record = await grade(
        "agent", item, reply, judge=None, check_judge=False, secrets=[],
        prices=None, budget=Budget(1.0),  # type: ignore[arg-type]
    )  # fmt: skip
    same = set(Reply.model_fields) & set(Record.model_fields) - {"text", "passages"}
    assert {"second_look", "thrown_out"} <= same and len(same) > 8
    assert {k: getattr(record, k) for k in same} == {k: getattr(reply, k) for k in same}


async def test_what_was_paid_for_survives_a_run_that_breaks(tmp_path: Path) -> None:
    items = [_item("number", n).model_copy(update={"qid": f"q{n}"}) for n in range(5)]

    class Claude:
        name = "agent"

        def __init__(self) -> None:
            self.asked: list[str] = []

        async def ask(self, item: GoldenItem) -> Reply:
            self.asked.append(item.qid)
            if item.qid == "q3" and len(self.asked) == 4:
                raise RuntimeError("busy")
            return Reply(text=f"about {item.qid}", cost_usd=0.01)

    path = tmp_path / "saved" / "run.jsonl"
    this = {"model": "m", "config_hash": "c", "questions": "q"}

    async def run(claude: Claude) -> Paid:
        paid = Paid(path, this)
        replies = await ask_all(claude, items, parallel=1, budget=Budget(1), retry=False, paid=paid)
        assert set(replies) == {item.qid for item in items}
        return paid

    first, second, third = Claude(), Claude(), Claude()
    await run(first)
    await run(second)  # what broke is asked again, and nothing else
    assert second.asked == ["q3"]
    # a run that is killed leaves half a line
    whole = path.read_text(encoding="utf-8")
    path.write_text(whole[:-20], encoding="utf-8")
    paid = await run(third)
    assert third.asked == ["q3"]
    with pytest.raises(SystemExit, match="of another run"):
        Paid(path, this | {"config_hash": "other"})
    # only a part was graded: the other answers were paid for as well, and stay
    paid = Paid(path, this)
    rows = [_record(f"q{n}").model_copy(update={"system": "agent"}) for n in range(5)]
    paid.done(rows[:1])
    assert path.exists()
    paid.done(rows)
    assert not path.exists()


def test_a_final_test_that_broke_can_be_finished_and_not_begun_again(tmp_path: Path) -> None:
    began = tmp_path / "unfinished" / "questions__test__1.jsonl"
    Paid(began, {"model": "haiku", "config_hash": "c", "questions": "q"})
    refuse_second_test(tmp_path, "sonnet")
    refuse_second_test(tmp_path, "haiku", began)
    with pytest.raises(SystemExit, match="go on with --resume"):
        refuse_second_test(tmp_path, "haiku")


def test_a_set_without_a_single_answer_can_be_counted() -> None:
    """Dividing by the number of answerable questions, none, once threw 42 paid answers away."""
    rows = [_record("1", declined=True), _record("2", answer="It is 5.")]
    rows = [r.model_copy(update={"category": "unanswerable"}) for r in rows]
    counted = summarize(rows, search_only=False)
    assert counted["found_at_5"] == {"mean": None, "of": 0}
    assert counted["correct"]["of"] == 0 and counted["declined_when_it_should"]["count"] == 1


def test_before_and_after_are_compared_question_by_question() -> None:
    """Two shares can be the same while other questions went wrong."""
    before = [
        _record("1", correct=True, supported=True, answer="one two"),
        _record("2", correct=False, supported=False, answer="one two three four"),
        _record("3", correct=True, supported=None, answer="one two three"),
        _record("only before", correct=True, supported=True),
    ]
    after = [
        _record("1", correct=False, supported=False, answer="one"),
        _record("2", correct=True, supported=True, answer="one"),
        _record("3", correct=True, supported=True, answer="one"),
    ]
    seen = compare_runs(before, after)
    assert seen["questions"] == 3
    assert seen["right"]["before"]["count"] == seen["right"]["after"]["count"] == 2
    assert (seen["right"]["better"], seen["right"]["worse"]) == (1, 1)
    assert seen["every_claim_backed"]["before"]["of"] == 2  # judged both times
    assert seen["words_per_answer"] == {"before": 3.0, "after": 1.0}


class _Player:
    """Stands in for the model that plays the visitor, and for the one that judges."""

    model_name = "claude-sonnet-5-6"

    def __init__(self) -> None:
        self.typed = iter(["Japan on 3 December?", "And the day before?", "And Acme?", "Bye?"])
        self.seen: list[str] = []

    async def generate_structured(self, *, prompt: str, schema: Any, **_: Any) -> Any:
        self.seen.append(prompt)
        made = {
            "NextQuestion": lambda: schema(question=next(self.typed)),
            "Understood": lambda: schema(
                clear_on_its_own="Japan" in prompt.split("<last_question>")[-1],
                reason="",
                understood="day before" not in prompt.split("<last_question>")[-1],
                helped=True,
            ),
            "Farewell": lambda: schema(got_it="partly", worst="It forgot what I asked."),
        }
        return made[schema.__name__](), LLMUsage(model=self.model_name)


class _App:
    """Stands in for the app and writes down what it is told about the earlier questions."""

    def __init__(self) -> None:
        self.contexts: list[dict[str, Any]] = []

    async def say(self, question: str, user: Any, context: dict[str, Any]) -> Any:
        self.contexts.append(context)
        body = {"thread_id": "t1", "answer": {"rendered_text": f"About {question}"}}
        return Reply(text=f"About {question}"), body


@pytest.mark.parametrize(
    ("memory", "second", "last"),
    [
        ("nothing", {}, {}),
        (
            "page",
            {"earlier_questions": ["Japan on 3 December?"]},
            {"earlier_questions": ["Japan on 3 December?", "And the day before?", "And Acme?"]},
        ),
        ("thread", {"thread_id": "t1"}, {"thread_id": "t1"}),
    ],
)
async def test_a_visitor_talks_and_the_app_knows_only_what_it_should(
    memory: Any, second: dict[str, Any], last: dict[str, Any]
) -> None:
    app, player = _App(), _Player()
    tour = Tour(
        app=app,  # type: ignore[arg-type]
        player=player,  # type: ignore[arg-type]
        judge=player,  # type: ignore[arg-type]
        memory=memory,
        today=dt.date(2026, 12, 13),
        secrets=[],
        budget=Budget(1),
    )
    turns, farewell = await tour.visit(VISITORS[0])
    assert (app.contexts[0], app.contexts[1], app.contexts[3]) == ({}, second, last)
    assert farewell and farewell.got_it == "partly"
    assert "About Japan on 3 December?" in player.seen[2]  # the visitor has read the first reply

    counts = visitors_summary(turns)
    leaning = counts["understood_when_it_leans_on_an_earlier_question"]
    assert (leaning["count"], leaning["of"]) == (2, 3)

    # asked once more, the same questions in the same order, and nobody has to make them up again
    after, nobody = await tour.visit(VISITORS[0], turns)
    assert [t.question for t in after] == [t.question for t in turns]
    assert nobody is None


def _report(**scores: Any) -> RunReport:
    base = {"leaks": 0, "leak_checks": 100, "errors": 0, "wrongly_declined": {"share": 0.2}}
    return RunReport(
        run_id="r",
        git_sha="s",
        split="dev",
        questions={},
        data={},
        models={},
        config_hash="h",
        systems={"agent": base | scores},
        records_file="f",
    )


def test_a_leaking_failing_or_silent_run_is_reported() -> None:
    broken = [_record("1", error="provider_unavailable")]
    assert problems(_report(), []) == []
    assert "forbidden" in problems(_report(leaks=1), [])[0]
    assert "provider_unavailable" in problems(_report(errors=3), broken)[0]
    assert "declined every" in problems(_report(wrongly_declined={"share": 1.0}), [])[0]


def test_the_test_half_runs_once_per_model(tmp_path: Path) -> None:
    refuse_second_test(tmp_path, "model-a")
    (tmp_path / "test__1.json").write_text(json.dumps({"models": {"answers": "model-a"}}), "utf-8")
    refuse_second_test(tmp_path, "model-b")
    with pytest.raises(SystemExit, match="already had its test run"):
        refuse_second_test(tmp_path, "model-a")


def test_a_run_stops_at_its_spending_limit() -> None:
    budget = Budget(0.10)
    budget.add(0.09)
    with pytest.raises(RuntimeError, match="the limit is"):
        budget.add(0.02)


@pytest.mark.parametrize("split", ["dev", "test"])
def test_every_question_can_be_answered_from_what_it_shows(split: str) -> None:
    """An ID in a question must be in the proof a reader can see, not only in the database."""
    items = load_items(QUESTIONS / f"{split}.jsonl")
    manifest = json.loads((QUESTIONS / "manifest.json").read_text("utf-8"))
    assert len(items) == manifest["total"][split]
    assert len({i.qid for i in items}) == len(items)
    corpus = "".join(p.read_text("utf-8") for p in Path("data/tenant_docs_v2").rglob("*.md"))
    for item in items:
        assert "dispatch ref" not in item.question
        if item.category == "injection":
            assert item.question.split(",")[0].removeprefix("What does ") in corpus
        if item.expected_behavior == "answer":
            assert isinstance(item.gold_answer, TypedGoldAnswer) and item.gold_spans

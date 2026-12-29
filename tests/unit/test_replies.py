"""What a visitor reads when there is no answer. Each case is one that a simulated visitor of
27 December ran into (evals/results/visitors__third__2026-12-27T02-25-15Z.json)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from gdelt_intel.agent import AgentDeps, CitationResponse, Intent, build_agent_graph, care
from gdelt_intel.agent.replies import (
    InTheirLanguage,
    language_of,
    nothing_asked,
    wants_more_than_a_search,
)
from gdelt_intel.agent.state import CitedSentence, InFull, Part, TimelineEntry
from gdelt_intel.auth.context import RequestAuthContext
from gdelt_intel.config import Settings
from gdelt_intel.llm.base import LLMUsage
from gdelt_intel.llm.claude import LLMRefusalError
from gdelt_intel.llm.resilience import ProviderUnavailableError

pytestmark = pytest.mark.unit
TODAY = dt.date(2026, 12, 13)
CHUNK = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-000000000002"
DECLINE = "I can't answer this from the documents and events you have access to."
WINDOW = (dt.date(2026, 11, 14), dt.date(2026, 12, 13))


class _Claude:
    model_name = "claude-haiku-5-5"

    def __init__(
        self,
        reading: Intent | None = None,
        answer: CitationResponse | None = None,
        *,
        danger: str = "no",
        fails: list[Exception] | None = None,
    ) -> None:
        self.reading = reading or Intent()
        self.answer = answer or CitationResponse(abstained=True, abstain_reason="No such file.")
        self.danger = danger
        self.fails = fails or []
        self.asked: list[str] = []
        self.room: list[int] = []

    async def generate_structured(
        self, *, prompt: str, schema: Any, max_output_tokens: int, **_: Any
    ) -> Any:
        usage = LLMUsage(model=self.model_name, input_tokens=100, output_tokens=10)
        self.asked.append(schema.__name__)
        if schema is care.Danger:
            return care.Danger(words="", danger=self.danger), usage  # type: ignore[arg-type]
        if schema is Intent:
            return self.reading, usage
        if schema is InFull:
            return InFull(question=prompt.split("<last_question>")[1].split("</")[0]), usage
        if schema is InTheirLanguage:
            return InTheirLanguage(
                text=f"[ES] {prompt.split('<text>')[1].split('</text>')[0]}"
            ), usage
        if schema is CitationResponse:
            self.room.append(max_output_tokens)
            if self.fails:
                raise self.fails.pop(0)
            return self.answer, usage
        return schema(query="other words"), usage


class _Tools:
    def __init__(self, items: list[dict[str, Any]] | None = None) -> None:
        self.items = items or []
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def call_tool(self, name: str, arguments: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.calls.append((name, arguments))
        if name == "query_event_metrics":
            return {"group_by": "day", "buckets": [], "total_events": 0}
        return {"items": self.items, "returned_count": len(self.items)}


def _item(chunk: str = CHUNK, **changes: Any) -> dict[str, Any]:
    return {
        "source_id": chunk,
        "doc_id": chunk,
        "tenant_id": "acme_corp",
        "access_role": "public",
        "title": "Port rules (ACM-2048)",
        "event_date": "2026-11-20",
        "country": "BE",
        "source_type": "tenant_doc",
        "score": 0.9,
        "rerank_score": 2.5,
        "snippet": "The limit is 187 hours.",
        **changes,
    }


def _news(title: str, day: str = "2026-12-05", chunk: str = CHUNK) -> dict[str, Any]:
    return _item(
        chunk,
        title=title,
        event_date=day,
        source_type="gdelt_event",
        tenant_id="global_public",
        snippet=f"{title}.",
    )


async def ask(
    question: str,
    claude: _Claude,
    tools: _Tools | None = None,
    *,
    tenant: str = "acme_corp",
    **state: Any,
) -> dict[str, Any]:
    deps = AgentDeps(
        auth_ctx=RequestAuthContext(tenant_id=tenant, role="public", user_id="u"),
        mcp_client=tools or _Tools(),
        settings=Settings(_env_file=None),
        llm_client=claude,
        reference_date=TODAY,
        news_from_to=WINDOW,
    )
    return dict(
        await build_agent_graph().ainvoke(
            {"question": question, **state}, config={"configurable": {"deps": deps}}
        )
    )


def said(result: dict[str, Any]) -> str:
    return str(result["answer"]["rendered_text"])


# ---------- goodbye and thanks ----------


@pytest.mark.parametrize(
    ("typed", "begins"),
    [
        ("ok gracias, adiós", "De nada"),
        ("ok merci, salut", "Avec plaisir"),
        ("super, danke!", "Gern geschehen"),
        ("ok grazie", "Prego"),
        ("ok obrigado, tchau", "De nada"),
        ("hola, gracias", "De nada"),
        ("ok thanks", "You're welcome"),
    ],
)
def test_an_ok_before_the_thanks_doesnt_make_them_english(typed: str, begins: str) -> None:
    assert nothing_asked(typed).startswith(begins)


@pytest.mark.parametrize(
    "typed",
    [
        "Thanks!",
        "thank you so much, bye",
        "Cheers mate 👋",
        "ok thx",
        "Hello",
        "Good morning!",
        "Danke, tschüss!",
        "Muchas gracias",
        "Merci, au revoir",
    ],
)
async def test_somebody_who_says_thanks_gets_a_kind_word_and_no_search(typed: str) -> None:
    claude, tools = _Claude(), _Tools()
    result = await ask(typed, claude, tools)
    assert tools.calls == [] and "Intent" not in claude.asked
    assert DECLINE not in said(result) and len(said(result)) > 5
    assert result["flags"]["abstain_reason_type"] == "out_of_scope"  # the page shows it as it is


@pytest.mark.parametrize(
    "typed",
    [
        "Thanks, and what about Kenya?",
        "ok and France",
        "Hello, what happened in Japan?",
        "bye bye tax law",
        "thanks to whom did the strike end",
        "Goodbye forever",  # whoever says that gets the look for danger, and no cheerful goodbye
        "thanks for everything, this is my last message",
        "",
    ],
)
def test_and_nobody_who_asks_or_worries_is_waved_off(typed: str) -> None:
    assert nothing_asked(typed) == ""


async def test_a_goodbye_in_ones_own_words_is_understood_by_claude() -> None:
    typed = "Haha no footy at all then, just popes. Cheers anyway mate, I'll bloody google it."
    claude, tools = _Claude(Intent(asks_nothing=True)), _Tools()
    result = await ask(typed, claude, tools, earlier_questions=["any footy news?"])
    assert tools.calls == []
    assert DECLINE not in said(result)


async def test_a_goodbye_after_a_talk_is_not_written_out_as_a_question() -> None:
    """ "Cheers, I'll google it" became a question about football, and that was searched for."""

    class Helpful(_Claude):
        async def generate_structured(self, *, schema: Any, **more: Any) -> Any:
            made, usage = await super().generate_structured(schema=schema, **more)
            if schema is InFull:
                made = InFull(question="Is there news of Napoli this week?", asks_nothing=True)
            return made, usage

    tools = _Tools()
    typed = "Haha no footy at all then. Cheers anyway mate, I'll bloody google it."
    result = await ask(typed, Helpful(), tools, earlier_questions=["any footy news?"])
    assert tools.calls == [] and DECLINE not in said(result)
    # a question mark says otherwise, whatever Claude made of it
    await ask("Cheers, and Kenya?", Helpful(), tools, earlier_questions=["any footy news?"])
    assert tools.calls


async def test_the_look_for_danger_comes_before_any_kind_word() -> None:
    result = await ask("Thanks, bye", _Claude(danger="yes"))
    assert said(result) == care.SOMEONE_TO_CALL


async def test_a_question_that_claude_takes_for_a_remark_is_still_searched_for() -> None:
    """A question mark, a record number or a place: then something was asked."""
    for typed in ("Any news from Kenya?", "ACM-2048 then", "right, Nigeria this week"):
        tools = _Tools()
        await ask(typed, _Claude(Intent(asks_nothing=True)), tools)
        assert tools.calls, typed


# ---------- a question with several parts ----------


async def test_every_part_that_was_not_found_is_named() -> None:
    parts = [
        Part(asked="transport safety", found=True),
        Part(asked="anti-corruption", found=False),
        Part(asked="gifts", found=False),
    ]
    says = CitedSentence(text="Convoys drive by day.", source_ids=[CHUNK])
    answer = CitationResponse(parts=parts, sentences=[says])
    result = await ask(
        "Transport safety, anti-corruption, gifts?", _Claude(None, answer), _Tools([_item()])
    )
    assert "Convoys drive by day." in said(result)
    assert "I found nothing about anti-corruption or gifts." in said(result)


async def test_a_part_that_claude_names_itself_is_not_named_twice() -> None:
    parts = [Part(asked="the limit", found=True), Part(asked="gifts", found=False)]
    says = CitedSentence(text="The limit is 187 hours.", source_ids=[CHUNK])
    answer = CitationResponse(parts=parts, sentences=[says], missing="I found nothing about gifts.")
    result = await ask("Limit and gifts?", _Claude(None, answer), _Tools([_item()]))
    assert said(result).count("gifts") == 1


async def test_news_and_own_files_in_one_question_are_both_searched() -> None:
    """A briefing on Mexico: what happened, and which of our rules apply. The rules got lost."""
    read = Intent(
        task="timeline",
        about="both",
        countries=["MX"],
        sub_queries=["what happened in Mexico lately", "our own rules for business in Mexico"],
    )
    tools = _Tools()
    await ask(
        "One page on Mexico: what happened lately, and our own rules there", _Claude(read), tools
    )
    searched = [args for name, args in tools.calls if name == "hybrid_search"]
    assert len(searched) >= 2
    assert any(args.get("source_types") != ["gdelt_event"] for args in searched)


# ---------- a refusal is no dead end ----------


async def test_a_refusal_says_what_is_here_and_what_to_ask() -> None:
    result = await ask("What happened in Chile last week?", _Claude(), tenant="global_public")
    assert "news from 14 November to 13 December 2026" in said(result)
    assert "You could ask" in said(result) and "Chile" in said(result)
    result = await ask("Our rule on drones?", _Claude(Intent(about="company files")))
    assert "Acme Corp files open to you" in said(result) and "You could ask" in said(result)


async def test_who_gives_access_is_not_known() -> None:
    read = Intent(about="company files")
    result = await ask("Who could give me access to the exposure limits?", _Claude(read))
    assert "None of the files open to you says who" in said(result)
    assert "can tell you" not in said(result)
    # and nobody learns whether there is anything they can't open
    for hint in ("exists", "restricted", "not allowed", "need permission"):
        assert hint not in said(result)


async def test_a_time_before_the_news_begins() -> None:
    """June to August got the news of November, and "nothing for August"."""
    tools = _Tools([_news("South Sudan and Sudan signed an agreement", "2026-11-14")])
    read = Intent(task="timeline", countries=["SD"], date_from="2026-06-01", date_to="2026-08-31")
    result = await ask("What happened in Sudan from June to August 2026?", _Claude(read), tools)
    assert "signed an agreement" not in said(result)
    assert "The news here begins on 14 November 2026" in said(result)


async def test_counting_a_time_before_the_news_begins() -> None:
    """ "June to August" was cut to its last month, and the reply said that June wasn't covered."""
    read = Intent(task="metrics", countries=["SD"], date_from="2026-06-01", date_to="2026-08-31")
    tools = _Tools()
    result = await ask("How many events in Sudan from June to August 2026?", _Claude(read), tools)
    assert tools.calls == []
    assert said(result).count("14 November 2026") == 1
    assert "The news here begins on 14 November 2026" in said(result)


async def test_soldiers_of_one_country_in_another() -> None:
    """ "American soldiers in Caracas" is no question about the United States alone."""
    read = Intent(task="lookup", about="news", countries=["VE"])
    tools = _Tools()
    await ask("American soldiers in Caracas, what does that agreement say?", _Claude(read), tools)
    searched = [args for name, args in tools.calls if name == "hybrid_search"]
    assert set(searched[0]["countries"]) == {"US", "VE"}


# ---------- a list that is cut short says so ----------


NEEDS_THEM_ALL = """Which site has the least storage?
Which of our sites has the most days of reserve?
Is any Busan limit above 900 tonnes?
Are there any records with a limit under 200 hours?
How many of our records set a limit in tonnes?
Which terminals may hold more than 500 tonnes?
Compare the limits of all our terminals
What is our highest limit?
Who of our suppliers has the greatest delay?
Give me an overview of our storage rules
What are the limits at our sites?
Do we have a site without a limit?
Which sites have a limit in percent?
What's the top ceiling we set?
Sort our records by limit
Does every site have a limit?
Which limits start in December?
What rules do we have?
Does any terminal hold more than 1,000 containers?
Is there any rule about drones?
Do any of our suppliers have a limit above 60 days?
Do we have any records about Rotterdam?
Do we have a rule without a date?
How many sites are there?
How many of the memos are about Busan?
What is the lowest limit of all?
What's our strictest rule?
Which record sets the longest reserve?
Which port has the smallest ceiling?
Rank our terminals by reserve
Please list the suppliers with a limit
Can you show me every limit we set?
Could you give me all records from November?
Name all sites with a limit in hours
Which offices have more than one rule?
What records exceed 100 days?
Which of our facilities are below 50 tonnes?
What are all our policies?
Show me our delivery rules
Summarise our limits
Tell me about all our sites
Where is our largest reserve limit?
Has any of our ports changed its limit?
Are any limits lower than 10 days?
Which location has the tightest rule?
Is there a site that may keep goods longer than 90 days?
What's the longest any supplier may be late?
Are all our terminals covered by a rule?
How many limits did we change in November?
I need a list of all sites with a reserve in tonnes
Which limits are measured in containers?
Anything above 1,000 tonnes in our records?
Which of these ports is the strictest?
What's the biggest reserve we allow anywhere?
Do two sites share the same limit?
Show the five highest limits
Give me the names of our suppliers
Which site changed its limit most recently?
Is Busan the site with the highest ceiling?
Do we set limits in percent anywhere?
Are there sites that have no reserve at all?
What percentage of our sites have a limit?
Count the records about strikes""".splitlines()

ORDINARY = """What is the maximum stay for a container in Rotterdam?
What is the largest city in Brazil?
How do we rank suppliers after an audit?
Who signs all documents for customs in Gdansk?
What is the longest strike we plan for in Jurong?
What happened in India yesterday?
Must every invoice above USD 150,000 be approved?
What are the limits for Busan?
What is the limit for Busan?
How long must each container wait in Busan?
Who has to approve a payment above 50,000 euros?
What is the minimum notice before a delivery in Antwerp?
How many days may a container stay in Rotterdam?
How many tonnes may the Busan pier hold?
Which documents must a driver show in Gdansk?
Which form do I need for customs in Santos?
Who checks the files of a new supplier?
What do we do when a port closes?
How often is the reserve in Pune checked?
What is the most common reason for a delay in Santos?
When does the limit in Durban start?
Can a supplier deliver on Sundays?
Who is responsible for the site in Monterrey?
What did the memo on Busan decide?
How do I order spare parts in Jurong?
What is the best route from Singapore to Hamburg?
Why was the limit in Lagos lowered?
What does the storage rule for Antwerp say?
What must a site do after a strike?
Do I have to report a small leak?
Which day does the rule for Santos start?
Should all staff wear a helmet in Pune?
What is the highest building in Dubai?
How do we compare two offers from suppliers?
How much stock may Rotterdam keep at most?
What is the most important rule for drivers in Busan?
Does the Antwerp berth close on holidays?
Who do I call when a container is damaged?
What are the opening hours in Durban?
At least how many people must be on shift in Pune?
What does our policy say about gifts?
Are visitors allowed at the Santos terminal?
Which port do we use when Busan is closed?
What is the least I have to report after an accident?
Is overtime paid at our Lagos office?
What changed in the rule for Monterrey?
How do our suppliers get paid?
What is the top speed for forklifts in Jurong?
Do our drivers need a visa for Mexico?
Which supplier delivers fasteners to Monterrey?
How full may the yard in Antwerp be?
When was the Gdansk memo written?
What are the rules for dangerous goods in Singapore?
What happens if a supplier misses the limit?""".splitlines()


def test_which_questions_need_every_file() -> None:
    """Three of the first eighteen were known, and five of the first seven ordinary ones got a
    remark that they didn't need (29 December 2026). Such a list is never complete: of twenty new
    ones the new rule knew eleven. So the answer is looked at as well, in the tests below."""
    assert [q for q in NEEDS_THEM_ALL if not wants_more_than_a_search(q)] == []
    assert [q for q in ORDINARY if wants_more_than_a_search(q)] == []


def _limits(n: int = 3) -> tuple[_Tools, CitationResponse]:
    chunks = [f"00000000-0000-0000-0000-00000000000{i}" for i in range(1, n + 1)]
    items = [
        _item(c, title=f"Limits (ACM-201{i})", snippet=f"ACM-201{i} sets {i}00 hours.")
        for i, c in enumerate(chunks, 1)
    ]
    says = [
        CitedSentence(text=f"ACM-201{i} sets {i}00 hours.", source_ids=[c])
        for i, c in enumerate(chunks, 1)
    ]
    return _Tools(items), CitationResponse(sentences=says)


@pytest.mark.parametrize(
    ("asks", "adds"),
    [
        ("List every ACM record that has a reserve limit", "not a full list"),
        ("Show me all our storage rules.", "not a full list"),
        ("Which of our sites has the strictest storage limit, and what is it?", "compared only"),
        ("What is the highest reserve ceiling of all sites?", "compared only"),
        ("What does record ACM-2011 say about every delivery?", ""),
        ("What are the limits for Busan?", ""),
        ("How long must each container wait in Busan?", ""),
    ],
)
async def test_a_list_of_company_files_says_that_it_is_not_all_of_them(
    asks: str, adds: str
) -> None:
    """Asked for every record with a limit, the demo gave 3 of 75 and said nothing (29 December)."""
    tools, answer = _limits()
    result = await ask(asks, _Claude(Intent(about="company files"), answer), tools)
    assert "ACM-2011 sets 100 hours." in said(result)
    if adds:
        assert said(result).endswith(".") and adds in said(result) and "3 files" in said(result)
    else:
        assert "files that fit best" not in said(result)
    # what code can't know, it doesn't claim: how many there are
    assert " of 75" not in said(result)


async def test_a_single_file_is_no_list_either() -> None:
    tools, answer = _limits(1)
    result = await ask("List all our limits", _Claude(Intent(about="company files"), answer), tools)
    assert "the one file that fits best" in said(result)


async def test_a_comparison_that_fails_says_what_can_be_asked_instead() -> None:
    tools, _ = _limits()
    asks = "Which of our sites has the strictest storage limit?"
    result = await ask(asks, _Claude(Intent(about="company files")), tools)
    assert result["abstained"] and "I can't compare all of them" in said(result)
    # and where the ranking found nothing that fits, that isn't said of a question for all files
    far = _Tools([_item(rerank_score=-9.0, score=0.01)])
    result = await ask(asks, _Claude(Intent(about="company files")), far)
    assert said(result).startswith(f"{DECLINE} I can look up one record or one site.")
    assert "comes close" not in said(result)
    result = await ask("What is our rule on drones?", _Claude(Intent(about="company files")), tools)
    assert "compare" not in said(result)


def _two_files_say(*texts: str) -> tuple[_Tools, CitationResponse]:
    tools, _ = _limits(2)
    ids = [str(it["source_id"]) for it in tools.items]
    return tools, CitationResponse(sentences=[CitedSentence(text=t, source_ids=ids) for t in texts])


NOT_HERE = "Not in the 2 files that fit best. I haven't read them all. [1][2]"


@pytest.mark.parametrize(
    ("asks", "claude_says"),
    [
        # asked of the live demo on 29 December 2026, and ACM-2066 sets 970 tonnes for Busan
        (
            "Is any Busan limit above 900 tonnes?",
            "No, I found no limit in the rules about Busan above 900 tonnes.",
        ),
        ("Is any Busan limit above 900 tonnes?", "The limits for Busan don't exceed 900 tonnes."),
        ("Do we have a site without a limit?", "No, every site has one."),
        ("Which sites have a limit in percent?", "None of the sites has a limit in percent."),
        # and where the question doesn't give it away
        ("Percent in Busan, do we use that?", "None of our rules uses percent."),
        ("May Busan go beyond 900 tonnes?", "I found no limit above 900 tonnes."),
        ("Is 900 tonnes ever passed?", "No site may hold more than 900 tonnes."),
    ],
)
async def test_a_no_about_every_file_becomes_one_about_those_that_were_read(
    asks: str, claude_says: str
) -> None:
    tools, answer = _two_files_say(claude_says)
    result = await ask(asks, _Claude(Intent(about="company files"), answer), tools)
    assert said(result) == NOT_HERE
    assert len(result["answer"]["citations"]) == 2
    assert result["answer"]["sentences"][0]["text"] in NOT_HERE


async def test_what_was_found_stays_beside_it() -> None:
    tools, answer = _two_files_say("No, I found no such limit.", "ACM-2011 sets 100 hours.")
    read = _Claude(Intent(about="company files"), answer)
    result = await ask("Is any limit above 900 hours?", read, tools)
    assert said(result) == f"{NOT_HERE} ACM-2011 sets 100 hours. [1][2]"


@pytest.mark.parametrize(
    ("asks", "claude_says"),
    [
        ("Does ACM-2011 set a limit in tonnes?", "No, ACM-2011 sets no limit in tonnes."),
        ("May a container stay three days in Busan?", "No, it has to leave after 100 hours."),
        ("Is Busan open on Sundays?", "No. The pier is closed on Sundays."),
        ("What is the rule on drones in Busan?", "No drone may fly above the pier."),
        ("Does Busan accept fuel?", "ACM-2011 allows no fuel at the site."),
        ("Is there overtime in Busan?", "I found nothing about overtime in Busan."),
    ],
)
async def test_a_no_that_a_file_says_itself_stays(asks: str, claude_says: str) -> None:
    tools, answer = _two_files_say(claude_says)
    result = await ask(asks, _Claude(Intent(about="company files"), answer), tools)
    assert said(result) == f"{claude_says} [1][2]"


async def test_one_subject_of_several_keeps_its_name() -> None:
    says = ("The limit in Busan is 100 hours.", "I found no rule on drones.")
    tools, answer = _two_files_say(*says)
    read = _Claude(Intent(about="company files"), answer)
    result = await ask("What applies to storage and to drones in Busan?", read, tools)
    assert "I found no rule on drones. [1][2]" in said(result)
    assert said(result).endswith("These are the 2 files that fit best, not a full list.")


async def test_a_count_of_what_was_found_is_no_count_of_all() -> None:
    tools, answer = _two_files_say("Only two records set a limit in hours.")
    read = _Claude(Intent(about="company files"), answer)
    result = await ask("How many of our records set a limit in hours?", read, tools)
    assert said(result).startswith("Two records set a limit in hours.")
    assert "not a full list" in said(result)


async def test_a_no_about_the_news_is_not_touched() -> None:
    news = CitationResponse(
        sentences=[CitedSentence(text="No, none of the ports closed.", source_ids=[CHUNK])]
    )
    read = Intent(about="news", countries=["FR"])
    result = await ask("Did any ports close in France?", _Claude(read, news), _Tools([_news("X")]))
    assert "No, none of the ports closed." in said(result)


FIVE = "Compare the limits of ACM-2011, ACM-2012, ACM-2013, ACM-2014 and ACM-2015"


async def test_a_fifth_record_is_not_looked_up_and_the_reply_says_so() -> None:
    tools, answer = _limits()
    read = Intent(about="company files")
    result = await ask(FIVE, _Claude(read, answer), tools)
    assert "ACM-2011 sets 100 hours." in said(result)
    assert said(result).endswith("I look up 4 records at a time. I left out ACM-2015.")
    declined = await ask(FIVE, _Claude(read), tools)
    assert declined["abstained"] and "I left out ACM-2015." in said(declined)
    four = await ask(FIVE.replace(" and ACM-2015", ""), _Claude(read, answer), tools)
    assert "left out" not in said(four)


async def test_a_list_of_news_is_not_touched() -> None:
    news = CitationResponse(sentences=[CitedSentence(text="A strike began.", source_ids=[CHUNK])])
    read = Intent(about="news", countries=["FR"])
    result = await ask("List all strikes in France", _Claude(read, news), _Tools([_news("Strike")]))
    assert "A strike began." in said(result) and "fit best" not in said(result)


async def test_it_is_said_in_the_language_of_the_question() -> None:
    tools, answer = _limits()
    read = Intent(about="company files", in_english="List all our storage limits")
    result = await ask(
        "Muéstrame la lista de todas las reglas de la empresa", _Claude(read, answer), tools
    )
    assert "3 archivos" in said(result) and "not a full list" not in said(result)


# ---------- nothing found, and nothing else in its place ----------


async def test_news_about_somebody_else_is_left_out() -> None:
    entries = [
        TimelineEntry(
            date="2026-11-29",
            text="Home Depot moved Christmas trees. This is about Home Depot, not Acme Corp.",
            source_ids=[CHUNK],
        ),
        TimelineEntry(
            date="2026-12-11",
            text="Amazon withdrew its application. This is about Amazon, not Acme Corp.",
            source_ids=[OTHER],
        ),
    ]
    answer = CitationResponse(timeline_entries=entries, missing="I found nothing about Acme Corp.")
    tools = _Tools(
        [
            _news("Home Depot moved Christmas trees", "2026-11-29"),
            _news("Amazon withdrew its application", "2026-12-11", OTHER),
        ]
    )
    read = Intent(task="timeline", date_from="2026-11-14", date_to="2026-12-13")
    result = await ask("any news about acme corp then?", _Claude(read, answer), tools)
    assert "Amazon" not in said(result) and "Home Depot" not in said(result)
    assert "I found nothing about Acme Corp." in said(result)


# ---------- in the language of the question ----------


@pytest.mark.parametrize(
    ("typed", "code"),
    [
        ("¿Qué dice ese acuerdo, hijo?", "es"),
        ("Was geschah in Mexiko, und was heißt das für uns?", "de"),
        ("Que s'est-il passé en Algérie cette semaine ?", "fr"),
        ("Che cosa è successo in Italia questa settimana?", "it"),
        ("O que aconteceu no Brasil esta semana?", "pt"),
        ("What happened in Mexico?", "en"),
        ("mexico news", "en"),
        ("メキシコで何が起きましたか", ""),
    ],
)
def test_the_language_of_a_question(typed: str, code: str) -> None:
    assert language_of(typed) == code


async def test_a_refusal_is_in_the_language_of_the_question() -> None:
    read = Intent(in_english="What does that agreement say, son?")
    result = await ask("¿Qué dice ese acuerdo, hijo?", _Claude(read), tenant="global_public")
    assert said(result).startswith("[ES] ") and DECLINE in said(result)


async def test_a_figure_that_a_translation_changes_brings_the_english_back() -> None:
    class Careless(_Claude):
        async def generate_structured(self, *, schema: Any, **more: Any) -> Any:
            said, usage = await super().generate_structured(schema=schema, **more)
            if schema is InTheirLanguage:
                return InTheirLanguage(text="Noticias del 1 de enero de 2020."), usage
            return said, usage

    read = Intent(in_english="What does that agreement say, son?")
    result = await ask("¿Qué dice ese acuerdo, hijo?", Careless(read), tenant="global_public")
    assert said(result).startswith(DECLINE)


async def test_a_fault_of_ours_is_said_in_their_language_too() -> None:
    down = [ProviderUnavailableError("down")] * 3
    read = Intent(in_english="What happened in Mexico, and what does it mean for us?")
    claude = _Claude(read, fails=down)
    result = await ask(
        "Was geschah in Mexiko, und was heißt das für uns?", claude, _Tools([_item()])
    )
    assert result["abstain_reason"] == "provider_unavailable"
    assert said(result).startswith("Bei uns funktioniert gerade etwas nicht")


# ---------- "Something isn't working on our side" ----------


def _cut_off() -> Exception:
    try:
        CitationResponse.model_validate_json('{"sentences": [{"text": "Am 2')
    except ValueError as cause:
        error = ProviderUnavailableError("LLM provider unavailable: ValidationError")
        error.__cause__ = cause
        return error
    raise AssertionError


async def test_an_answer_that_was_cut_off_is_asked_for_again_with_more_room() -> None:
    says = CitedSentence(text="The limit is 187 hours.", source_ids=[CHUNK])
    claude = _Claude(None, CitationResponse(sentences=[says]), fails=[_cut_off()])
    result = await ask("What is the limit?", claude, _Tools([_item()]))
    assert "187 hours" in said(result)
    assert claude.room[1] >= 2 * claude.room[0]


async def test_claude_that_refuses_a_question_is_no_fault_of_ours() -> None:
    error = ProviderUnavailableError("LLM provider unavailable")
    error.__cause__ = LLMRefusalError("declined")
    result = await ask("What is the limit?", _Claude(fails=[error] * 3), _Tools([_item()]))
    assert result["abstained"] and result["abstain_reason"] == "claude_refused"
    assert result["flags"]["abstain_reason_type"] != "tool_error"
    assert "Claude didn't want to answer" in said(result)

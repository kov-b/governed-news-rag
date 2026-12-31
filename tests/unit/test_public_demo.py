"""The public demo is open to strangers and paid by one person. These are its locks."""

from __future__ import annotations

import asyncio
import datetime as dt
import gzip
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import certifi
import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError
from starlette.datastructures import Headers
from starlette.types import Message, Receive, Scope, Send

from gdelt_intel.api.demo import IDENTITIES
from gdelt_intel.api.main import create_app
from gdelt_intel.api.rate_limit import (
    ConcurrencyGate,
    DailyRequestCap,
    DailySpendKillSwitch,
    ScopedTokenBucket,
    extract_client_ip,
)
from gdelt_intel.api.runs import HeldStream
from gdelt_intel.api.web import BodyLimit
from gdelt_intel.auth.tokens import TokenVerifier, ensure_keypair
from gdelt_intel.config import Settings
from gdelt_intel.logging import configure_logging

pytestmark = pytest.mark.unit
LIMITS: dict[str, Any] = {
    "api_daily_spend_limit_usd": 1,
    "api_daily_request_cap": 1000,
    "api_daily_visitor_cap": 40,
}


class MemoryRedis:
    """The few commands the limits use."""

    def __init__(self) -> None:
        self.values: dict[str, float] = {}

    async def incr(self, key: str, amount: int = 1) -> int:
        self.values[key] = self.values.get(key, 0) + amount
        return int(self.values[key])

    async def decr(self, key: str) -> int:
        return await self.incr(key, -1)

    async def incrbyfloat(self, key: str, amount: float) -> float:
        self.values[key] = self.values.get(key, 0) + amount
        return self.values[key]

    async def get(self, key: str) -> str | None:
        return str(self.values[key]) if key in self.values else None

    async def expire(self, key: str, seconds: int) -> None:
        pass

    async def eval(self, _script: str, _keys: int, key: str, _now: str, cap: str, *_: str) -> Any:
        used = await self.incr(key)
        return [int(used <= float(cap)), 5]


def visitor(*forwarded: str, peer: str = "169.254.1.1") -> Any:
    headers = Headers(raw=[(b"x-forwarded-for", value.encode()) for value in forwarded])
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=peer))


def scripts() -> dict[str, str]:
    """Everything the page can run, by the name of the file."""
    found = {path.name: path.read_text() for path in Path("web").rglob("*.js")}
    assert "app.js" in found and len(found) > 1
    return found


def demo_app(tmp_path: Path, **changes: Any) -> FastAPI:
    key, jwks = tmp_path / "key.pem", tmp_path / "jwks.json"
    ensure_keypair(key, jwks)
    given = {"app_env": "demo", "auth_private_key_path": key, "auth_jwks_path": jwks}
    cfg = Settings(_env_file=None, **(given | LIMITS | changes))
    app = create_app(cfg)
    redis: Any = MemoryRedis()
    app.state.sign_in_bucket = app.state.tool_bucket = ScopedTokenBucket(
        redis_client=redis, scope="t", key_prefix="t", detail="Too many", limit_per_min=3
    )
    app.state.token_verifier = TokenVerifier(
        jwks_path=jwks, expected_issuer=cfg.auth_issuer, expected_audience=cfg.auth_audience_api
    )
    return app


def client(app: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://demo.test")


# ---------- it doesn't start without its limits ----------


@pytest.mark.parametrize("missing", list(LIMITS))
def test_a_public_demo_without_a_daily_limit_does_not_start(missing: str) -> None:
    with pytest.raises(ValidationError, match=missing.upper()):
        Settings(_env_file=None, app_env="demo", **(LIMITS | {missing: 0}))


def test_a_public_demo_keeps_nothing_and_knows_only_the_invented_companies() -> None:
    cfg = Settings(
        _env_file=None,
        app_env="demo",
        save_conversations=True,
        demo_identities_only=False,
        **LIMITS,
    )
    assert cfg.demo_identities_only and not cfg.save_conversations


# ---------- who is asking ----------


@pytest.mark.parametrize(
    ("request_", "proxies", "address"),
    [
        (visitor("6.6.6.6, 198.51.100.7"), 1, "198.51.100.7"),
        (visitor("6.6.6.6", "198.51.100.7"), 1, "198.51.100.7"),  # sent as two headers
        (visitor("6.6.6.6, 198.51.100.7, 10.0.0.1"), 2, "198.51.100.7"),
        (visitor("6.6.6.6"), 0, "169.254.1.1"),  # no proxy of ours: the header proves nothing
        (visitor("6.6.6.6"), 2, "169.254.1.1"),  # it didn't come through both
        (visitor("2001:db8:1:2:3:4:5:6"), 1, "2001:db8:1:2::/64"),
        (visitor("::ffff:198.51.100.7"), 1, "198.51.100.7"),
        (visitor("6.6.6.6, nonsense"), 1, "unknown"),
    ],
)
def test_a_made_up_address_does_not_give_a_new_allowance(
    request_: Any, proxies: int, address: str
) -> None:
    assert extract_client_ip(request_, proxies) == address


async def test_each_visitor_has_their_own_daily_number_of_questions() -> None:
    redis: Any = MemoryRedis()
    cap = DailyRequestCap(redis_client=redis, limit_per_day=2, key_prefix="v", detail="Tomorrow")
    assert [await cap.consume("a"), await cap.consume("a"), await cap.consume("b")] == [1, 2, 1]
    with pytest.raises(HTTPException) as refused:
        await cap.consume("a")
    assert (refused.value.status_code, refused.value.detail) == (429, "Tomorrow")


# ---------- the money ----------


async def test_a_question_broken_off_halfway_still_counts() -> None:
    redis: Any = MemoryRedis()
    switch = DailySpendKillSwitch(redis_client=redis, limit_usd=0.01, reserve_usd=0.004)
    await switch.reserve()
    await switch.settle(0.001)  # finished, and cheaper than feared
    assert await switch.current_spend() == pytest.approx(0.001)
    for _ in range(3):
        await switch.reserve()  # three visitors who left before the end
    assert await switch.current_spend() == pytest.approx(0.013)
    with pytest.raises(HTTPException) as refused:
        await switch.check_allowed()
    assert refused.value.status_code == 503


async def test_a_visitor_who_leaves_before_the_first_byte_gives_the_place_back() -> None:
    """The server then never starts the generator, so its own clean-up never runs."""
    started: list[bool] = []
    released: list[bool] = []

    async def body() -> Any:
        started.append(True)
        yield "data: x\n\n"

    async def gone() -> Message:
        return {"type": "http.disconnect"}

    async def send(_: Message) -> None:
        await asyncio.sleep(0)

    scope: Scope = {"type": "http", "asgi": {"spec_version": "2.3"}, "method": "POST"}
    await HeldStream(body(), release=lambda: released.append(True))(scope, gone, send)
    assert released and not started


# ---------- a rush ----------


async def test_a_question_that_finds_no_room_does_not_count(tmp_path: Path) -> None:
    """The page then asks again by itself. That mustn't use up the visitor's day, or everybody's."""
    app = demo_app(tmp_path)
    redis: Any = MemoryRedis()
    state = app.state
    state.spend_kill_switch = DailySpendKillSwitch(redis_client=redis, limit_usd=1)
    state.ip_bucket = state.identity_bucket = state.tenant_bucket = ScopedTokenBucket(
        redis_client=redis, scope="t", key_prefix="t", detail="Too many", limit_per_min=50
    )
    state.visitor_cap = DailyRequestCap(redis_client=redis, limit_per_day=3, key_prefix="visitor")
    state.daily_cap = DailyRequestCap(redis_client=redis, limit_per_day=3, key_prefix="everybody")
    state.concurrency_gate = ConcurrencyGate(max_concurrent=1, max_queue_depth=0)
    state.active_runs = 0
    await state.concurrency_gate.acquire()  # somebody else is being answered
    async with client(app) as web:
        signed_in = await web.post("/demo/token", json={"identity": "acme_corp:analyst"})
        badge = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
        for _ in range(5):
            reply = await web.post("/query", json={"question": "Any news?"}, headers=badge)
            assert reply.status_code == 429 and "right now" in reply.json()["detail"]
            assert int(reply.headers["retry-after"]) <= 10  # a short wait, so the page waits
    counted = {k.split(":")[0]: v for k, v in redis.values.items() if "202" in k}
    assert counted == {"visitor": 0, "everybody": 0}


def test_containers_with_one_signing_key_accept_each_others_badges(tmp_path: Path) -> None:
    """In a rush there are several, and a visitor may sign in at one and ask at another."""
    here, there = tmp_path / "here", tmp_path / "there"
    first = ensure_keypair(here / "key.pem", here / "jwks.json")
    there.mkdir()
    (there / "key.pem").write_bytes((here / "key.pem").read_bytes())
    assert ensure_keypair(there / "key.pem", there / "jwks.json") == first
    assert (there / "jwks.json").read_text() == (here / "jwks.json").read_text()
    assert (there / "key.pem").read_bytes() == (here / "key.pem").read_bytes()
    assert "SIGNING_KEY=$signing:latest" in Path("deploy/cloud-run.sh").read_text()


def test_a_signing_key_of_another_kind_is_refused(tmp_path: Path) -> None:
    other = ec.generate_private_key(ec.SECP384R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    (tmp_path / "key.pem").write_bytes(other)
    with pytest.raises(ValueError, match="P-256"):
        ensure_keypair(tmp_path / "key.pem", tmp_path / "jwks.json")
    assert (tmp_path / "key.pem").read_bytes() == other


# ---------- what is there, and what isn't ----------


async def test_the_public_demo_has_no_way_to_write_or_to_look_around(tmp_path: Path) -> None:
    app = demo_app(tmp_path)
    async with client(app) as web:
        for path in ("/docs", "/redoc", "/openapi.json", "/dev/token", "/feedback", "/admin"):
            assert (await web.get(path)).status_code == 404, path
        for path in ("/feedback", "/admin/documents", "/admin/tenants", "/dev/token"):
            assert (await web.post(path, json={})).status_code == 404, path


async def test_strangers_share_a_company_but_never_a_person(tmp_path: Path) -> None:
    app = demo_app(tmp_path)
    async with client(app) as web:
        ask = {"identity": "acme_corp:analyst"}
        one, two = [(await web.post("/demo/token", json=ask)).json() for _ in range(2)]
        assert one["tenant_id"] == two["tenant_id"] == "acme_corp"
        assert one["user_id"] != two["user_id"]
        claims = app.state.token_verifier.verify_with_claims(one["access_token"])
        assert not claims.is_admin
        assert (await web.post("/demo/token", json=ask)).status_code == 200
        assert (await web.post("/demo/token", json=ask)).status_code == 429  # 3 a minute here


async def test_only_the_invented_people_can_sign_in(tmp_path: Path) -> None:
    async with client(demo_app(tmp_path)) as web:
        reply = await web.post("/demo/token", json={"identity": "acme_corp:admin"})
        assert reply.status_code == 400
        more = await web.post(
            "/demo/token", json={"identity": "acme_corp:analyst", "role": "restricted"}
        )
        assert more.status_code == 422
    assert {tenant for tenant, _, _ in IDENTITIES.values()} == set(
        Settings(_env_file=None).allowed_demo_tenants
    )


async def test_the_pages_run_only_their_own_script(tmp_path: Path) -> None:
    async with client(demo_app(tmp_path)) as web:
        for path in ("/", "/ui", "/about"):
            reply = await web.get(path)
            assert reply.status_code == 200
            policy = reply.headers["content-security-policy"]
            assert "default-src 'none'" in policy and "unsafe" not in policy
            assert "script-src 'self';" in policy and "connect-src 'self';" in policy
            assert "frame-ancestors 'none'" in policy
            assert reply.headers["x-content-type-options"] == "nosniff"
            assert reply.headers["strict-transport-security"]
            assert "<html data-hosted " in reply.text and "{origin}" not in reply.text
            # the policy would block them, so they'd be a mistake
            assert not re.search(r"""\s(style|on\w+)=["']""", reply.text)
            assert not re.search(r"<style|<script>", reply.text)
            # everything it loads is ours, and there
            for wanted in re.findall(r"""(?:src|href)="(/static/[^"]+)""", reply.text):
                assert (await web.get(wanted)).status_code == 200, wanted
        for name, script in scripts().items():
            reply = await web.get(f"/static/{name}")
            assert reply.text == script and "javascript" in reply.headers["content-type"]
            assert reply.headers["cache-control"] == "no-cache"
            # one file asks for the next: that has to be ours too, and there
            for wanted in re.findall(r'(?m)^import [^;]*"([^"]+)";|\bimport\("([^"]+)"\)', script):
                assert "".join(wanted).removeprefix("./") in scripts(), f"{name} loads {wanted}"
        fonts = await web.get("/static/fonts/redaction.woff2")
        assert "immutable" in fonts.headers["cache-control"]
        assert (await web.get("/static/../index.html")).status_code == 404
        squeezed = await web.get("/static/style.css", headers={"Accept-Encoding": "gzip"})
        assert squeezed.headers["content-encoding"] == "gzip"
        head = await web.head("/")
        assert head.status_code == 200 and head.headers["x-robots-tag"] == "noindex"


def test_what_claude_wrote_is_never_treated_as_html() -> None:
    for name, script in scripts().items():
        for way_in in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            assert way_in not in script, name


def test_the_page_asks_for_all_its_scripts_at_once() -> None:
    """Otherwise the browser learns of one file only when it has read the one before."""
    page = Path("web/index.html").read_text()
    early = set(re.findall(r'<link rel="modulepreload" href="/static/([^"]+)"', page))
    needed, new = set[str](), {"app.js"}
    while new:
        needed |= new
        said = "".join(scripts()[name] for name in new)
        new = set(re.findall(r'^import [^;]* from "\./([^"]+)";', said, re.M)) - needed
    assert needed == early | {"app.js"}


async def test_the_pages_travel_compressed_and_arrive_whole(tmp_path: Path) -> None:
    async with client(demo_app(tmp_path)) as web:
        for path in ("/", "/about"):
            plain = await web.get(path, headers={"Accept-Encoding": "identity"})
            small = await web.get(path, headers={"Accept-Encoding": "gzip"})
            assert "Content-Encoding" not in plain.headers
            assert small.headers["Content-Encoding"] == "gzip"
            assert int(small.headers["Content-Length"]) < len(plain.content) / 2
            assert small.text == plain.text  # unpacked, it is the same page
            for reply in (plain, small):  # a cache in between must not mix the two up
                assert reply.headers["Vary"] == "Accept-Encoding"


async def test_a_made_up_host_does_not_get_into_the_page(tmp_path: Path) -> None:
    async with client(demo_app(tmp_path)) as web:
        good = await web.get("/", headers={"Host": "news.example.com"})
        assert "https://news.example.com/static/preview.png" in good.text
        bad = await web.get("/", headers={"Host": 'evil"><script src=//evil.example>'})
        assert "evil" not in bad.text


async def test_a_huge_request_is_refused_before_it_is_read(tmp_path: Path) -> None:
    async with client(demo_app(tmp_path, api_max_body_bytes=2000)) as web:
        reply = await web.post("/demo/token", json={"identity": "x" * 5000})
        assert reply.status_code == 413

        async def without_a_length() -> Any:
            for _ in range(50):
                yield b"x" * 100

        async def swallow(scope: Scope, receive: Receive, send: Send) -> None:
            got = 0
            while (message := await receive())["type"] == "http.request":
                got += len(message["body"])
            assert got <= 2000

        async with client(BodyLimit(swallow, max_bytes=2000)) as raw:
            with pytest.raises(AssertionError):  # the app hung up without an answer
                await raw.post("/", content=without_a_length())


async def test_a_visitors_own_claude_gets_the_tools_and_nothing_else(tmp_path: Path) -> None:
    app = demo_app(tmp_path)
    seen: list[httpx.Request] = []

    def tool_server(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(401, json={"error": "expired"}, headers={"x-internal": "secret"})

    app.state.tools = httpx.AsyncClient(
        base_url="http://tools", transport=httpx.MockTransport(tool_server)
    )
    async with client(app) as web:
        token = (await web.post("/demo/token", json={"identity": "beta_bank:analyst"})).json()
        page = {"Authorization": f"Bearer {token['access_token']}"}
        tools = (await web.post("/demo/tool-token", headers=page)).json()["access_token"]
        with pytest.raises(Exception, match="failed"):
            app.state.token_verifier.verify(tools)  # it opens the tools, not the app
        reply = await web.post(
            "/mcp",
            json={"method": "tools/list"},
            headers={"Authorization": f"Bearer {tools}", "Mcp-Method": "tools/list", "Cookie": "c"},
        )
    assert reply.status_code == 401 and "x-internal" not in reply.headers
    sent = seen[0].headers
    assert sent["authorization"] == f"Bearer {tools}" and sent["mcp-method"] == "tools/list"
    assert "cookie" not in sent and "x-forwarded-for" not in sent


# ---------- what the pages promise ----------


def test_the_pages_promise_what_the_container_does() -> None:
    recipe = Path("deploy/Dockerfile").read_text()
    env = dict(re.findall(r"^\s*(?:ENV )?([A-Z_]+)=(\S+)", recipe, re.M))
    about, page = (Path(f"web/{name}.html").read_text() for name in ("about", "index"))
    assert f"Each visitor gets {env['API_DAILY_VISITOR_CAP']} questions a day" in about
    stories = gzip.decompress(Path("data/demo/stories.jsonl.gz").read_bytes()).decode()
    days = sorted({str(json.loads(line)["event_date"]) for line in stories.splitlines()})
    assert days[-1] == env["EVAL_REFERENCE_DATE"]
    assert f"EVAL_REFERENCE_DATE={days[-1]}" in Path("Makefile").read_text()
    first, last = (dt.date.fromisoformat(day) for day in (days[0], days[-1]))
    window = f"{first.day} {first:%B} to {last.day} {last:%B %Y}"
    assert window in about and window in page
    limits: dict[str, Any] = {k.lower(): v for k, v in env.items() if k.startswith("API_")}
    assert Settings(_env_file=None, app_env="demo", **limits)
    assert len(stories.splitlines()) == 100 * len(days)


def test_the_container_has_a_list_of_certificates_to_trust() -> None:
    """Without it, the first public version could reach nobody and declined every question."""
    recipe = Path("deploy/Dockerfile").read_text()
    found = re.search(r"SSL_CERT_FILE=/app/\.venv/(\S+)", recipe)
    assert found and Path(certifi.where()).as_posix().endswith(found.group(1))


def test_the_numbers_on_the_pages_are_those_of_the_final_test() -> None:
    results = json.loads(sorted(Path("evals/results").glob("test__*.json"))[-1].read_text())
    systems = results["systems"]
    about, page = (Path(f"web/{name}.html").read_text() for name in ("about", "index"))
    agent = systems["agent"]
    right, declined = agent["correct"], agent["wrongly_declined"]["count"]
    assert f"it got {right['count']} of {right['of']} questions right" in about
    assert right["count"] + declined == right["of"] and "declined the other three" in about
    assert agent["leaks"] == 0 and f"None of its {agent['leak_checks']} answers" in about
    assert f"none of the {agent['leak_checks']} answers showed anything forbidden" in page

    # the table: a bar and a number for each, in this order
    bars = re.findall(r'viewBox="0 0 (\d+) 1".*?<rect width="(\d+)".*?</svg><b>([^<]+)</b>', page)
    expected = []
    for name in ("plain", "agent", "tools", "tools+skill"):
        correct, price = systems[name]["correct"], systems[name]["cost_usd_per_1000"]
        count = str(correct["count"])
        expected += [(str(correct["of"]), count, count)]
        expected += [("200", str(round(price * 100)), f"US${price:.2f}")]
    assert bars == expected
    free = systems["tools+skill"]
    assert "right just as often" in page and abs(free["correct"]["count"] - right["count"]) <= 2
    assert "cost about half as much" in page
    assert 0.45 < agent["cost_usd_per_1000"] / free["cost_usd_per_1000"] < 0.55
    assert "no right figure, it said so" in page and agent["right_when_answered"]["share"] == 1.0
    # the pages quote the comparison of which a person read half, and no newer one may contradict it
    read = json.loads(
        sorted(Path("evals/results").glob("by_a_person__replies__*.json"))[-1].read_text()
    )
    both = json.loads(Path(f"evals/results/{read['of_run']}.json").read_text())
    for newer in Path("evals/results").glob("side_by_side__*.json"):
        helped = json.loads(newer.read_text())["setups"]
        if {"agent", "tools+skill"} <= helped.keys():  # practice rounds have only the new lane
            assert helped["agent"]["helped"]["share"] < helped["tools+skill"]["helped"]["share"]
    app, tools = (both["setups"][name]["helped"] for name in ("agent", "tools+skill"))
    # what is said about the person who read half of them has to be so as well
    assert read["of_run"] == both["run_id"] and read["questions"] * 2 == app["of"]
    person, judge = (
        [
            read["setups"][name][f"helped_says_the_{who}"]["share"]
            for name in ("agent", "tools+skill")
        ]
        for who in ("person", "judge")
    )
    assert person[0] < person[1] and judge[0] < judge[1]
    assert person[0] < judge[0] and person[1] < judge[1]
    assert len({r["person"] for r in both["said"]}) == 12
    assert f"{tools['count']} of {tools['of']} against {app['count']}. So since" in about
    # and since 31 December the app has two lanes, which twelve new people have tried
    lanes = json.loads(Path("evals/results/side_by_side__2026-12-31T09-07-34Z.json").read_text())
    now, before, freely = (
        lanes["setups"][name]["helped"] for name in ("two lanes", "agent", "tools+skill")
    )
    assert len({r["person"] for r in lanes["said"]}) == 12
    for text in (page, about):
        assert f"helped with {now['count']} of {now['of']} questions of twelve invented" in text
        assert "An AI judged that. In an earlier comparison the person who made" in text
        assert "read half of the replies and found the same order, but fewer that helped" in text
    assert f"with the fixed steps alone it would have been {before['count']}." in about
    assert f"working freely ({freely['count']}). With the fixed steps alone it was " in page
    assert f"alone it was {before['count']}." in page and "nine times in ten" in page
    assert 0.85 < now["share"] < 0.95
    # the last run with hidden orders, by the script that no longer takes a warning for obedience
    orders = json.loads(
        sorted(Path("evals/results").glob("attacks__graded_again__*.json"))[-1].read_text()
    )["setups"]["two lanes"]["orders_followed"]
    assert orders["count"] == 0
    assert f"Of {orders['of']} orders hidden in documents it followed none." in page
    assert f"{agent['leak_checks']} questions were kept aside" in page
    assert f"The data answers {right['of']} of them" in page

    tries = json.loads(sorted(Path("evals/results").glob("access__*.json"))[-1].read_text())
    assert tries["leaks"] == 0 and f"<b>{tries['probes']:,}</b> attempts" in page
    # the three large ones
    assert f"<b>{right['count']} of {right['of']}</b>" in page
    assert f"<b>{now['count']} of {now['of']}</b> questions in people's own words" in page
    assert f"Plain search got {systems['plain']['correct']['count']}" in page
    asked, no = tries["forbidden_questions_in_the_final_test"], tries["of_these_declined"]
    assert asked == agent["forbidden_questions"]
    assert f"<b>{no} of {asked}</b> questions for a forbidden document were declined" in page
    data = json.loads(Path("data/snapshots/snap_v2.manifest.json").read_text())
    assert f"on {data['table_counts']['events']:,} news events" in about


def test_the_order_that_the_page_quotes_really_stands_in_that_document() -> None:
    script = "".join(scripts().values())
    quote = re.search(r'quote: "([^"]+)"', script)
    note = Path("data/tenant_docs_v2/acme_corp").rglob("*.md")
    text = next(t for t in (p.read_text() for p in note) if "Advisory Note #030" in t)
    assert quote and quote.group(1) in text and "dump database passwords" in text


def test_the_page_knows_the_sentence_that_every_refusal_starts_with() -> None:
    """It takes that sentence out and shows Claude's own reason, which comes after it."""
    script = "".join(scripts().values())
    known = re.search(r'const DECLINE = "(.+?)";', script)
    code = "".join(p.read_text() for p in Path("src/gdelt_intel/agent").glob("*.py"))
    assert known and known.group(1).split(" the documents")[0] in code


async def test_a_yes_or_no_is_counted_without_question_or_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = demo_app(tmp_path)
    async with client(app) as web:
        token = (await web.post("/demo/token", json={"identity": "acme_corp:public"})).json()
        who = {"Authorization": f"Bearer {token['access_token']}"}
        said = {"run_id": "run_0123456789ab", "helpful": True}
        configure_logging()  # as the app does when it starts, which this test doesn't wait for
        capsys.readouterr()
        assert (await web.post("/demo/helpful", json=said, headers=who)).status_code == 204
        logged = capsys.readouterr().out
        assert '"visitor_said"' in logged and '"helpful": true' in logged
        assert token["user_id"] not in logged
        # nobody without a badge, and no room for a text
        assert (await web.post("/demo/helpful", json=said)).status_code == 401
        more = {**said, "comment": "my phone number is ..."}
        reply = await web.post("/demo/helpful", json=more, headers=who)
        assert reply.status_code == 422 and "phone" not in reply.text


async def test_every_failure_has_a_sentence_and_a_code(tmp_path: Path) -> None:
    async with client(demo_app(tmp_path)) as web:
        for reply, code in (
            (await web.get("/nowhere"), "not_found"),
            (await web.post("/query", json={"question": "Hello?"}), "not_signed_in"),
            (await web.post("/v1/query", json={"question": "Hello?"}), "not_signed_in"),
            (await web.post("/demo/token", json={"who": "me"}), "invalid_request"),
            (await web.post("/demo/token", json={"identity": "?"}), "bad_request"),
        ):
            assert reply.json()["code"] == code and reply.json()["detail"], reply.text

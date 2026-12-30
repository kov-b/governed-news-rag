"""Releases, the way back, the set-up around the service, and the log lines that the alerts read.

The real scripts run here, but `gcloud`, `docker` and the like are stand-ins. Each writes down what
it was told, so no test needs an account or reaches anybody.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest
from anthropic import AuthenticationError
from fastapi import HTTPException
from pydantic import BaseModel

from gdelt_intel.api.rate_limit import DailySpendKillSwitch
from gdelt_intel.config import Settings
from gdelt_intel.config_hash import build_canonical_config
from gdelt_intel.llm.resilience import ProviderUnavailableError, ResilientLLMClient
from gdelt_intel.logging import configure_logging
from gdelt_intel.mcp_server.calls import AuthFailures

pytestmark = pytest.mark.unit
SITE = "https://demo-abc.a.run.app"
OLD, NEWEST = "governed-news-rag-00041-old", "b" * 40
RUN = "governed-news-rag-bbbbbbb-7-1"

GCLOUD = f"""
case "$*" in
  "config get-value project"*) echo some-project ;;
  *"services describe"*json*) cat "$FAKES/service.json" ;;
  *"services describe"*) echo {SITE} ;;
  *"revisions describe"*) echo "$REPLACES" ;;
  *"billing projects describe"*) echo billingAccounts/000000-000000-000000 ;;
  *print-access-token*) echo a-token ;;
esac
"""
GIT = f"""
case "$*" in
  "rev-parse --short HEAD") echo bbbbbbb ;;
  "rev-parse HEAD") echo {NEWEST} ;;
  "ls-remote origin refs/heads/main") printf '%s\\trefs/heads/main\\n' "$MAIN" ;;
  "remote get-url origin") echo https://github.com/somebody/something.git ;;
esac
"""
DOCKER = """[ "$1" != inspect ] || echo store/demo@sha256:1234"""
# deploy/check.py would ask the service. Everything else that Python does here is real.
PYTHON = f"""[ "$1" != deploy/check.py ] || exit "$CHECK"
exec {sys.executable} "$@"
"""
# Answers /version, GitHub's list of repositories, and the download of Terraform.
CURL = """
case "$*" in
  */version*) echo '{"git_sha":"bbbbbbb"}' ;;
  *api.github.com*) echo '{"full_name":"Somebody/Something"}' ;;
  *releases.hashicorp.com*) cp "$FAKES/terraform.zip" "$3" ;;
esac
"""
# Google knows a new counter only after a while, so the first try fails.
TERRAFORM = """#!/usr/bin/env bash
echo "terraform $*" >>"$FAKES/said"
case "$2" in
  plan) echo "budget=$TF_VAR_monthly_budget site=$TF_VAR_other_site" >>"$FAKES/said"
        echo "payer=$TF_VAR_billing_account" >>"$FAKES/said"
        echo "repository=$TF_VAR_github_repository" >>"$FAKES/said"
        exit 2 ;;
  apply) [ ! -e "$FAKES/tried" ] || exit 0
         touch "$FAKES/tried"; echo "$PROBLEM"; exit 1 ;;
  output) echo "value-of-$4" ;;
esac
"""


def run(tmp_path: Path, script: str, *words: str, **settings: str) -> tuple[int, str, list[str]]:
    """Run a script of deploy/. Returns how it ended, what it showed, and what it told others."""
    tools = {"gcloud": GCLOUD, "git": GIT, "docker": DOCKER, "python3": PYTHON, "curl": CURL}
    tools["uname"] = "echo Linux x86_64"  # what Cloud Shell is
    said = settings.pop("typed", "")
    for name, body in tools.items():
        path = tmp_path / name
        path.write_text(f'#!/usr/bin/env bash\necho "{name} $*" >>"$FAKES/said"\n{body}')
        path.chmod(0o755)
    traffic = [{"revisionName": RUN, "tag": "candidate"}, {"revisionName": OLD, "percent": 100}]
    (tmp_path / "service.json").write_text(json.dumps({"status": {"traffic": traffic}}))
    env = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "TMPDIR": str(tmp_path),
        "FAKES": str(tmp_path),
        "PATIENCE": "0",
        "CHECK": "0",
        "MAIN": NEWEST,
        "REPLACES": "",
        "CLOUDSDK_CORE_PROJECT": "some-project",
        "GITHUB_RUN_NUMBER": "7",
        "GITHUB_RUN_ATTEMPT": "1",
        **settings,
    }
    done = subprocess.run(  # noqa: S603
        ["bash", f"deploy/{script}", *words],  # noqa: S607
        env=env,
        input=said,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    calls = (tmp_path / "said").read_text().splitlines()
    return done.returncode, done.stdout + done.stderr, calls


def moves(calls: list[str]) -> list[str]:
    """What was done with the visitors and with the new version's own address, in order."""
    found = (re.search(r"--(?:to|remove)-\S+", call) for call in calls if "update-traffic" in call)
    return [match.group() for match in found if match]


# ---------- a release ----------


def test_visitors_get_a_new_version_only_after_it_was_checked(tmp_path: Path) -> None:
    code, shown, calls = run(tmp_path, "release.sh")
    assert code == 0, shown
    deploy = next(call for call in calls if "gcloud run deploy" in call)
    assert "--no-traffic --tag=candidate" in deploy
    assert "--image=store/demo@sha256:1234" in deploy, "by its fingerprint, not by a tag"
    assert f"--update-labels=replaces={OLD}" in deploy, "the way back"
    check = calls.index("python3 deploy/check.py https://candidate---demo-abc.a.run.app")
    shift = next(i for i, call in enumerate(calls) if f"--to-revisions={RUN}=100" in call)
    assert calls.index(deploy) < check < shift


def test_a_version_that_fails_its_check_reaches_nobody(tmp_path: Path) -> None:
    code, shown, calls = run(tmp_path, "release.sh", CHECK="1")
    assert code == 1 and f"::error::bbbbbbb didn't pass. Visitors still get {OLD}" in shown
    # with its tag, Google would keep a container awake for it, day and night
    assert moves(calls) == ["--remove-tags=candidate"]


def test_an_older_change_never_replaces_a_newer_one(tmp_path: Path) -> None:
    code, shown, calls = run(tmp_path, "release.sh", MAIN="c" * 40)
    assert code == 0 and "isn't the newest" in shown
    assert not [call for call in calls if call.startswith(("gcloud", "docker"))]


# ---------- the way back ----------


def test_the_way_back_is_the_version_that_was_replaced(tmp_path: Path) -> None:
    code, shown, calls = run(tmp_path, "rollback.sh", REPLACES="governed-news-rag-00040-older")
    assert code == 0, shown
    assert any(f"revisions describe {OLD}" in call for call in calls)
    assert moves(calls) == ["--to-revisions=governed-news-rag-00040-older=100"]
    assert f"bash deploy/rollback.sh {OLD}" in shown, "and how to undo it"


def test_without_a_known_way_back_it_asks_and_changes_nothing(tmp_path: Path) -> None:
    code, shown, calls = run(tmp_path, "rollback.sh")
    assert code == 1 and "Choose from the list" in shown
    assert any("revisions list" in call for call in calls) and not moves(calls)


# ---------- the set-up ----------


@pytest.fixture
def with_terraform(tmp_path: Path) -> Path:
    with zipfile.ZipFile(tmp_path / "terraform.zip", "w") as packed:
        packed.writestr("terraform", TERRAFORM)
    return tmp_path


def trusting(tmp_path: Path) -> None:
    """The stand-in for Terraform doesn't have the real one's fingerprint."""
    (tmp_path / "sha256sum").write_text("#!/usr/bin/env bash\n")
    (tmp_path / "sha256sum").chmod(0o755)


def test_a_terraform_with_another_fingerprint_is_not_run(with_terraform: Path) -> None:
    code, shown, calls = run(with_terraform, "setup.sh")
    assert code == 1 and "isn't what it should be" in shown
    assert not [call for call in calls if call.startswith("terraform")]


def test_the_setup_changes_nothing_without_a_yes(with_terraform: Path) -> None:
    trusting(with_terraform)
    code, shown, calls = run(with_terraform, "setup.sh", typed="\n\n\n\nno\n")
    assert code == 1 and "Nothing was changed" in shown
    assert not [call for call in calls if " apply " in call]


def test_the_setup_waits_for_google_and_says_what_github_needs(with_terraform: Path) -> None:
    trusting(with_terraform)
    code, shown, calls = run(
        with_terraform,
        "setup.sh",
        typed="me@example.com\nsomebody/something\nnone\n50\nyes\n",
        PROBLEM="Cannot find metric that matches type. If a metric was created recently, wait",
    )
    assert code == 0, shown
    assert len([call for call in calls if " apply " in call]) == 2
    assert "budget=50 site=" in calls and "payer=000000-000000-000000" in calls
    assert "repository=Somebody/Something" in calls, "spelled as GitHub spells it"
    assert "value-of-github_variables" in shown
    assert not list(with_terraform.glob("tmp.*")), "the plan has an e-mail address in it"


def test_the_setup_stops_at_a_problem_that_waiting_wont_solve(with_terraform: Path) -> None:
    trusting(with_terraform)
    typed = "me@example.com\n\n\n\nyes\n"
    code, shown, calls = run(
        with_terraform, "setup.sh", typed=typed, PROBLEM="Error 403: permission denied"
    )
    assert code == 1 and "permission denied" in shown
    assert len([call for call in calls if " apply " in call]) == 1


def test_github_gets_the_variables_that_the_workflow_reads() -> None:
    workflow = Path(".github/workflows/deploy.yml").read_text()
    given = re.findall(r"^\s+(GOOGLE_\w+)\s*=", Path("infra/outputs.tf").read_text(), re.M)
    assert set(re.findall(r"vars\.(GOOGLE_\w+)", workflow)) == set(given)
    assert "deploy.yml@refs/heads/main" in Path("infra/release.tf").read_text()


def test_the_setup_and_the_tests_on_github_use_the_same_terraform() -> None:
    setup = re.search(r"^version=(\S+)", Path("deploy/setup.sh").read_text(), re.M)
    ci = re.search(r'terraform_version: "([^"]+)"', Path(".github/workflows/ci.yml").read_text())
    assert setup and ci and setup.group(1) == ci.group(1)


# ---------- what the alerts read ----------


def logged(capsys: pytest.CaptureFixture[str], event: str) -> list[dict[str, Any]]:
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    return [line for line in lines if line["event"] == event]


def test_every_event_that_an_alert_counts_is_really_logged() -> None:
    code = "\n".join(path.read_text() for path in Path("src").rglob("*.py"))
    counted = re.findall(r'jsonPayload\.event=\\"(\w+)\\"', Path("infra/alerts.tf").read_text())
    assert len(counted) >= 4
    for event in counted:
        assert f'"{event}"' in code, event


class _Form(BaseModel):
    number: int


class _Claude:
    model_name = "claude"

    def __init__(self, problem: Exception | None = None) -> None:
        self.problem = problem

    async def generate_structured(self, **_: Any) -> Any:
        if self.problem:
            raise self.problem
        return _Form.model_validate_json('{"number": "a secret from an answer"}')


async def test_the_log_says_why_claude_failed_and_never_what_it_wrote(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    refused = AuthenticationError("no", response=httpx.Response(401, request=request), body=None)
    for problem, status in ((refused, 401), (TimeoutError(), 0), (None, 0)):
        client = ResilientLLMClient(_Claude(problem), max_retries=0)
        with pytest.raises(ProviderUnavailableError) as caught:
            await client.generate_structured(prompt="a question", schema=_Form)
        # whoever catches this writes it into the log
        assert "secret" not in str(caught.value)
        shown = logged(capsys, "llm_failed")
        assert [line["status"] for line in shown] == [status]
        assert shown[0]["severity"] == "WARNING", "Google reads this one, not `level`"
        assert "secret" not in str(shown) and "question" not in str(shown)


class _Spent:
    async def get(self, _key: str) -> str:
        return "1.02"


async def test_the_log_says_which_limit_turned_somebody_away(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    redis: Any = _Spent()
    with pytest.raises(HTTPException):
        await DailySpendKillSwitch(redis_client=redis, limit_usd=1.0).check_allowed()
    (line,) = logged(capsys, "turned_away")
    assert line["scope"] == "api_daily_spend"
    assert set(line) == {
        "event",
        "scope",
        "component",
        "severity",
        "level",
        "timestamp",
        "trace_id",
    }


def test_failed_sign_ins_are_a_sample_and_never_fill_the_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [0.0]
    monkeypatch.setattr("gdelt_intel.mcp_server.calls.time.monotonic", lambda: now[0])
    monkeypatch.setattr(AuthFailures, "MOST_SOURCES", 3)
    seen = AuthFailures(max_writes_per_min=2)
    assert [seen.allow("a") for _ in range(3)] == [True, True, False]
    assert [seen.allow(who) for who in "bcd"] == [True, True, False]
    now[0] = 61.0
    assert seen.allow("d") and list(seen._events) == ["d"]


def test_the_live_version_shows_only_settings_that_are_sent() -> None:
    shown = build_canonical_config(Settings(_env_file=None, llm_provider="anthropic"))
    assert "llm_temperature" not in shown and shown["llm_provider"] == "anthropic"


async def test_an_answer_in_the_wrong_form_is_no_outage() -> None:
    """Three that were cut off closed the door for every other visitor for half a minute."""

    class Form(BaseModel):
        number: int

    class Sloppy:
        model_name = "fake"

        async def generate_structured(self, **_: object) -> tuple[Form, None]:
            return Form.model_validate({"number": "many"}), None

    client = ResilientLLMClient(Sloppy(), max_retries=0, failure_threshold=3)
    for _ in range(5):
        with pytest.raises(ProviderUnavailableError, match="ValidationError"):
            await client.generate_structured(prompt="x", schema=Form)
    assert not client.circuit_open


async def test_a_claude_that_does_not_answer_still_closes_the_door() -> None:
    class Gone:
        model_name = "fake"

        async def generate_text(self, **_: object) -> tuple[str, None]:
            raise TimeoutError

    client = ResilientLLMClient(Gone(), max_retries=0, failure_threshold=3)
    for _ in range(3):
        with pytest.raises(ProviderUnavailableError):
            await client.generate_text(prompt="x")
    assert client.circuit_open

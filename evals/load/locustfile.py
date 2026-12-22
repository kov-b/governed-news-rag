"""Locust load user driving `/query` with 30% repeat/paraphrase traffic (§P6.6)."""

from __future__ import annotations

import json
import os
import random
from pathlib import Path
from typing import Any

from locust import HttpUser, between, events, task

_WORKLOAD_PATH = Path(os.environ.get("GDELT_LOAD_WORKLOAD_FILE", ""))
_WAIT_MIN = float(os.environ.get("GDELT_LOAD_WAIT_MIN", "2.0"))
_WAIT_MAX = float(os.environ.get("GDELT_LOAD_WAIT_MAX", "4.0"))
_REPEAT_RATIO = float(os.environ.get("GDELT_LOAD_REPEAT_RATIO", "0.30"))

_TOKENS: dict[str, str] = {}
_COLD_ITEMS: list[dict[str, str]] = []
_REPEAT_ITEMS: list[dict[str, str]] = []


@events.init.add_listener
def _load_workload(environment: Any, **_kwargs: Any) -> None:
    del environment
    if not _WORKLOAD_PATH or not _WORKLOAD_PATH.is_file():
        return
    data = json.loads(_WORKLOAD_PATH.read_text(encoding="utf-8"))
    _TOKENS.clear()
    _TOKENS.update({str(k): str(v) for k, v in data.get("tokens", {}).items()})
    _COLD_ITEMS.clear()
    _COLD_ITEMS.extend(list(data.get("cold_items", [])))
    _REPEAT_ITEMS.clear()
    _REPEAT_ITEMS.extend(list(data.get("repeat_items", [])))


class AnalystQueryUser(HttpUser):
    """Simulated intelligence analyst firing /query with 30% repeat/paraphrase traffic."""

    wait_time = between(_WAIT_MIN, _WAIT_MAX)

    def on_start(self) -> None:
        self._rng = random.Random(id(self))  # noqa: S311

    @task
    def ask_query(self) -> None:
        if not _COLD_ITEMS:
            return

        if _REPEAT_ITEMS and self._rng.random() < _REPEAT_RATIO:
            item = self._rng.choice(_REPEAT_ITEMS)
            req_name = "/query [repeat_or_paraphrase]"
        else:
            item = self._rng.choice(_COLD_ITEMS)
            req_name = "/query [cold]"

        token = _TOKENS[item["identity"]]
        headers = {"Authorization": f"Bearer {token}"}
        payload = {"question": item["question"], "conversation_id": "load-test"}

        with self.client.post(
            "/query",
            json=payload,
            headers=headers,
            name=req_name,
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            elif resp.status_code == 429:
                resp.failure("HTTP 429 backpressure")
            else:
                resp.failure(f"HTTP {resp.status_code}")

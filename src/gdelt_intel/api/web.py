"""What a browser gets: the demo page, and the headers that keep it harmless."""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import HTMLResponse, JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_INLINE = re.compile(r"<(script|style)>(.*?)</\1>", re.DOTALL)


def page(path: Path, *, hosted: bool) -> HTMLResponse:
    """A page of ours, allowed to run exactly the script and style that stand in the file.

    Anything else, such as code that got into an answer, has a different hash and won't run.
    `hosted` marks the public demo, where the page hides what only works on your own computer.
    """
    text = path.read_text(encoding="utf-8")
    allowed: dict[str, list[str]] = {"script": [], "style": []}
    for kind, code in _INLINE.findall(text):
        digest = base64.b64encode(hashlib.sha256(code.encode("utf-8")).digest()).decode("ascii")
        allowed[kind].append(f"'sha256-{digest}'")
    policy = "; ".join(
        [
            "default-src 'none'",
            f"script-src {' '.join(allowed['script']) or "'none'"}",
            f"style-src {' '.join(allowed['style']) or "'none'"}",
            "connect-src 'self'",
            "img-src data:",
            "base-uri 'none'",
            "form-action 'none'",
            "frame-ancestors 'none'",
        ]
    )
    if hosted:
        text = text.replace("<html ", "<html data-hosted ", 1)
    return HTMLResponse(text, headers={"Content-Security-Policy": policy})


class SafeHeaders:
    """Adds to every reply what a browser should be strict about."""

    def __init__(self, app: ASGIApp, *, https_only: bool = False) -> None:
        self._app = app
        self._headers = {
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
            "Cache-Control": "no-store",
        }
        if https_only:
            self._headers["Strict-Transport-Security"] = "max-age=31536000"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self._headers.items():
                    headers.setdefault(name, value)
            await send(message)

        await self._app(scope, receive, send_with_headers if scope["type"] == "http" else send)


class BodyLimit:
    """Refuses a request that says, or turns out, to be larger than anything we need.

    The length limits of the fields come too late: by then the whole body is in memory.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        announced = Headers(scope=scope).get("content-length", "0")
        if not announced.isdigit() or int(announced) > self._max_bytes:
            reply = JSONResponse({"detail": "That request is too large."}, status_code=413)
            await reply(scope, receive, send)
            return
        got = 0

        async def receive_limited() -> Message:
            nonlocal got
            message = await receive()
            if message["type"] == "http.request":
                got += len(message.get("body", b""))
                if got > self._max_bytes:
                    # no length was announced; to the app this is a visitor who hung up
                    return {"type": "http.disconnect"}
            return message

        await self._app(scope, receive_limited, send)

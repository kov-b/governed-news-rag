"""What a browser gets: the demo page, and the headers that keep it harmless."""

from __future__ import annotations

import gzip
import re
from pathlib import Path
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

#: Everything the pages need comes from here. Code that got into an answer comes from elsewhere, so
#: the browser won't run it, and nothing can be sent to anybody else.
_POLICY = "; ".join(
    [
        "default-src 'none'",
        "script-src 'self'",
        "style-src 'self'",
        "font-src 'self'",
        "img-src 'self' data:",
        "connect-src 'self'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ]
)
_HOST = re.compile(r"[a-z0-9.-]+(:\d+)?")


def page(
    path: Path,
    *,
    hosted: bool,
    host: str = "",
    zipped: bool = False,
    own_document: bool = False,
) -> HTMLResponse:
    """A page of ours. `hosted` marks the public demo, which hides what only works at home.
    `own_document` says that a question may bring one along, so the page offers it.

    `host` is for the preview that chats show for a link. They want a full address.
    """
    text = path.read_text(encoding="utf-8")
    if hosted:
        text = text.replace("<html ", "<html data-hosted ", 1)
    if own_document:
        text = text.replace("<html ", "<html data-own-document ", 1)
    origin = f"https://{host}" if hosted and _HOST.fullmatch(host) else ""
    text = text.replace("{origin}", origin)
    headers = {"Content-Security-Policy": _POLICY, "Vary": "Accept-Encoding"}
    if not zipped:
        return HTMLResponse(text, headers=headers)
    # only the pages, which hold nothing of a visitor's. A reply with a secret in it never is
    body = gzip.compress(text.encode(), 6, mtime=0)
    return HTMLResponse(body, headers=headers | {"Content-Encoding": "gzip"})


class Assets(StaticFiles):
    """The pages' style, script and fonts. Fonts never change; the rest is asked for again."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        reply = super().file_response(*args, **kwargs)
        forever = str(args[0]).endswith(".woff2")
        reply.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if forever else "no-cache"
        )
        return reply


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
            # whoever has the link may come, but search engines needn't list it
            self._headers["X-Robots-Tag"] = "noindex"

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
            reply = JSONResponse(
                {"detail": "That request is too large.", "code": "too_large"}, status_code=413
            )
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

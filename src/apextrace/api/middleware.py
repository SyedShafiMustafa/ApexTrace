"""HTTP behaviours the read-only API needs but Starlette does not route.

Every API route declares ``GET``. A ``HEAD`` request must still return the same
status and headers a ``GET`` would, with no body, because uptime probes and
HTTP clients commonly probe with ``HEAD``. Rewriting the method for the
downstream stack keeps the routes free of duplicate handlers.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send


class HeadMethodMiddleware:
    """Serve ``HEAD`` from the matching ``GET`` route without sending a body."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "HEAD":
            await self.app(scope, receive, send)
            return

        # Copy the scope: middleware must not mutate state another middleware
        # may still inspect once the request unwinds.
        rewritten = dict(scope)
        rewritten["method"] = "GET"

        async def send_without_body(message: Message) -> None:
            if message["type"] == "http.response.body":
                message = {**message, "body": b""}
            await send(message)

        await self.app(rewritten, receive, send_without_body)

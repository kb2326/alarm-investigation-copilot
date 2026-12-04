"""Reads the Postman trace headers, binds them to logs and echoes them on every response."""

import time
import uuid

import structlog
from obs import bind_trace
from starlette.types import ASGIApp, Message, Receive, Scope, Send

TRACE_HEADERS = ("trace_id", "x-client-id", "x-metadata-tag")
log = structlog.get_logger("http")


class TraceMiddleware:
    """Pure ASGI middleware, so headers are added even to error and streamed responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        trace_id = incoming.get("trace_id") or uuid.uuid4().hex
        client_id = incoming.get("x-client-id")
        metadata_tag = incoming.get("x-metadata-tag")
        scope.setdefault("state", {})["trace_id"] = trace_id
        structlog.contextvars.clear_contextvars()
        bind_trace(trace_id, client_id, metadata_tag)

        echo = [(b"trace_id", trace_id.encode())]
        if client_id is not None:
            echo.append((b"x-client-id", client_id.encode()))
        if metadata_tag is not None:
            echo.append((b"x-metadata-tag", metadata_tag.encode()))

        status = 500
        start = time.perf_counter()

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + echo
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            log.info(
                "request",
                method=scope["method"],
                path=scope["path"],
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
            )

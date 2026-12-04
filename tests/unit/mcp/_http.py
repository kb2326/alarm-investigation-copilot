"""Scripted HTTP transport helpers for MCP server tests."""

from collections.abc import Iterable
from typing import Any

import httpx2

TRACE = {"trace_id": "t-1", "x-client-id": "backend", "x-metadata-tag": "c-1:list_alarms"}
Step = httpx2.Response | Exception


class Script:
    """A MockTransport handler that replays responses in order and records requests."""

    def __init__(self, steps: Iterable[Step]) -> None:
        self.steps = list(steps)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def ok(body: Any = None, **headers: str) -> httpx2.Response:
    return httpx2.Response(200, json=body if body is not None else {"ok": True}, headers=headers)


def err(status: int, message: str = "boom", details: Any = None, **headers: str) -> httpx2.Response:
    body = {"error": {"code": "x", "message": message, "trace_id": "u", "details": details}}
    return httpx2.Response(status, json=body, headers=headers)

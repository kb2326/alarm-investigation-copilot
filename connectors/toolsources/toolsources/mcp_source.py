"""MCP client for the copilot (CLI-01, CLI-07, MCP-09).

Unlike the ready-made adapters, every call sends the run's trace context in the request
``_meta`` (trace_id, conversation_id, client_id) and keeps the result's ``_meta.upstream`` raw
records for the GUI inspector. The server is stateless, so each operation opens its own session.
"""

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp_types import RequestParamsMeta

from .outcome import SourceUnavailable, ToolDef, ToolOutcome


class McpToolSource:
    def __init__(self, url: str, token: str, timeout_s: float = 90.0) -> None:
        self.url = url
        self._token = token
        self._timeout = timeout_s

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[Client]:
        http = httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {self._token}"}, timeout=self._timeout
        )
        try:
            async with Client(streamable_http_client(self.url, http_client=http)) as client:
                yield client
        except SourceUnavailable:
            raise
        except Exception as exc:  # transport, auth (401), protocol errors
            raise SourceUnavailable(
                f"MCP server at {self.url} unavailable: {type(exc).__name__}"
            ) from exc
        finally:
            await http.aclose()

    async def discover(self) -> list[ToolDef]:
        async with self._client() as client:
            listed = await client.list_tools()
        return [
            ToolDef(
                name=t.name,
                description=t.description or "",
                input_schema=t.input_schema,
                read_only=bool(t.annotations and t.annotations.read_only_hint),
                source="mcp",
            )
            for t in listed.tools
        ]

    async def call(self, name: str, args: dict[str, Any], meta: dict[str, str]) -> ToolOutcome:
        started = time.perf_counter()
        async with self._client() as client:
            # RequestParamsMeta is an open TypedDict; our keys (trace_id, ...) are extra items.
            result = await client.call_tool(name, args, meta=cast(RequestParamsMeta, meta))
        upstream: list[dict[str, Any]] = list((result.meta or {}).get("upstream", []))
        text = "\n".join(getattr(block, "text", "") for block in result.content).strip()
        return ToolOutcome(
            status="error" if result.is_error else "ok",
            text=text,
            structured=result.structured_content,
            upstream=upstream,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            attempts=sum(int(r.get("attempts", 0)) for r in upstream),
            api_status=upstream[-1].get("status") if upstream else None,
        )

"""Fakes for backend unit tests: an MCP source and a retrieval client that record calls."""

import asyncio
from typing import Any

from toolsources.outcome import SourceUnavailable, ToolDef, ToolOutcome
from toolsources.retrieval import PassageOut, RetrievalResponse


def tool_def(name: str, read_only: bool = True, schema: dict[str, Any] | None = None) -> ToolDef:
    return ToolDef(
        name=name,
        description=f"{name} tool",
        read_only=read_only,
        source="mcp",
        input_schema=schema
        or {
            "type": "object",
            "properties": {"asset_id": {"type": "string"}},
            "required": ["asset_id"],
        },
    )


class FakeMcp:
    def __init__(
        self,
        results: dict[str, ToolOutcome] | None = None,
        down: bool = False,
        delay_s: float = 0.0,
    ) -> None:
        self.results = results or {}
        self.down = down
        self.delay_s = delay_s
        self.calls: list[tuple[str, dict[str, Any], dict[str, str]]] = []

    async def discover(self) -> list[ToolDef]:
        if self.down:
            raise SourceUnavailable("MCP server at http://x/mcp unavailable: ConnectError")
        loose = {"type": "object", "properties": {}, "additionalProperties": True}
        return [
            tool_def(n, schema=loose)
            for n in ("search_assets", "list_alarms", "get_operator_recommendations")
        ]

    async def call(self, name: str, args: dict[str, Any], meta: dict[str, str]) -> ToolOutcome:
        self.calls.append((name, args, meta))
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        if self.down:
            raise SourceUnavailable("MCP server at http://x/mcp unavailable: ConnectError")
        return self.results.get(name, ToolOutcome(status="ok", text="{}", structured={}))


def passage(doc_id: str = "MM-BFP-010", suspicious: bool = False, n: int = 1) -> PassageOut:
    return PassageOut(
        chunk_id=f"{doc_id}#inspection-criteria-{n}",
        source=f"doc://{doc_id}/inspection-criteria-{n}",
        doc_id=doc_id,
        title="Suction Strainer",
        doc_type="maintenance_manual",
        section_path="Inspection criteria",
        revision="B",
        effective_date="2026-03-01",
        asset_types=["boiler_feed_pump"],
        asset_ids=["BFP-101"],
        text="Inspect and clean the strainer after three recurrences.",
        score=0.03,
        scores={"relevance": 0.03, "distance": 0.2, "bm25": 9.0},
        suspicious=suspicious,
    )


class FakeRetrieval:
    def __init__(self, response: RetrievalResponse | None = None, down: bool = False) -> None:
        self.response = response or RetrievalResponse(results=[passage()], low_confidence=False)
        self.down = down
        self.calls: list[tuple[str, int, dict[str, Any], dict[str, str]]] = []

    async def search(
        self, query: str, k: int, filters: dict[str, Any], headers: dict[str, str]
    ) -> RetrievalResponse:
        self.calls.append((query, k, filters, headers))
        if self.down:
            raise SourceUnavailable("retrieval service unavailable: ConnectError")
        return self.response

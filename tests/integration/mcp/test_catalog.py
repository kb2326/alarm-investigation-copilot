"""The tool surface as a whole: names, annotations, descriptions, and the catalogue doc."""

import re
from pathlib import Path

from tests.integration.mcp.conftest import McpCalls

SPEC_TOOLS = {
    "search_assets", "get_asset_metadata", "list_alarms", "get_alarm", "summarize_alarms",
    "get_alarm_trends", "correlate_alarms", "analyze_alarm_floods",
    "find_rationalization_candidates", "score_alarm_priority", "get_operator_recommendations",
    "list_kpi_definitions",
}  # fmt: skip
CATALOG = Path(__file__).resolve().parents[3] / "docs" / "mcp-tool-catalog.md"


async def test_exactly_twelve_tools_all_read_only(mcp_client: McpCalls) -> None:
    tools = (await mcp_client.list_tools()).tools
    assert {t.name for t in tools} == SPEC_TOOLS
    for t in tools:
        a = t.annotations
        assert t.title and t.output_schema, t.name
        assert (a.read_only_hint, a.destructive_hint, a.idempotent_hint) == (True, False, True), (
            t.name
        )
        assert len(t.description or "") >= 60, t.name


async def test_descriptions_have_no_imperatives(mcp_client: McpCalls) -> None:
    banned = re.compile(r"\b(always|must|never call|ignore|you should)\b", re.IGNORECASE)
    for t in (await mcp_client.list_tools()).tools:
        texts = [t.description or ""] + [
            str(p.get("description", "")) for p in t.input_schema.get("properties", {}).values()
        ]
        for text in texts:
            assert not banned.search(text), (t.name, text)


async def test_catalog_doc_lists_every_tool_and_param(mcp_client: McpCalls) -> None:
    doc = CATALOG.read_text(encoding="utf-8")
    for t in (await mcp_client.list_tools()).tools:
        section = doc.split(f"### `{t.name}`", 1)
        assert len(section) == 2, f"{t.name} has no section"
        body = section[1].split("\n### ", 1)[0]
        for prop in t.input_schema.get("properties", {}):
            assert f"`{prop}`" in body, (t.name, prop)

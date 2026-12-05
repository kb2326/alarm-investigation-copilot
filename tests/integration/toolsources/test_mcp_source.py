import json

import pytest
from alarm_mcp.settings import Settings
from toolsources.mcp_source import McpToolSource
from toolsources.outcome import SourceUnavailable

from tests.integration.mcp.conftest import MCP_TOKEN, free_port

META = {"trace_id": "ts-trace-1", "conversation_id": "conv-7", "client_id": "backend"}


async def test_discovers_twelve_read_only_tools(mcp_stack: tuple[str, Settings]) -> None:
    tools = await McpToolSource(mcp_stack[0], MCP_TOKEN).discover()
    assert len(tools) == 12 and all(t.read_only and t.source == "mcp" for t in tools)
    names = {t.name for t in tools}
    assert {"search_assets", "list_alarms", "get_operator_recommendations"} <= names
    sa = next(t for t in tools if t.name == "search_assets")
    assert sa.description and sa.input_schema["properties"]["query"]


async def test_call_passes_meta_and_returns_upstream_records(
    mcp_stack: tuple[str, Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    out = await McpToolSource(mcp_stack[0], MCP_TOKEN).call(
        "search_assets", {"query": "Boiler Feed Pump 101"}, META
    )
    assert out.status == "ok" and out.structured["results"][0]["asset_id"] == "BFP-101"
    assert out.upstream and out.upstream[0]["path"] == "/assets/search" and out.attempts == 1
    assert out.api_status == 200 and out.duration_ms > 0 and "BFP-101" in out.text
    logs = [json.loads(ln) for ln in capsys.readouterr().out.splitlines() if ln.startswith("{")]
    sim = [e for e in logs if e.get("event") == "request" and e.get("path") == "/assets/search"]
    assert (
        sim
        and sim[0]["trace_id"] == "ts-trace-1"
        and sim[0]["metadata_tag"] == "conv-7:search_assets"
    )


async def test_tool_error_becomes_error_outcome(mcp_stack: tuple[str, Settings]) -> None:
    out = await McpToolSource(mcp_stack[0], MCP_TOKEN).call(
        "get_alarm", {"alarm_id": "ALM-999999"}, META
    )
    assert out.status == "error" and "No alarm with id ALM-999999" in out.text
    assert out.upstream and out.upstream[0]["status"] == 404 and out.api_status == 404


async def test_server_down_raises_source_unavailable() -> None:
    src = McpToolSource(f"http://127.0.0.1:{free_port()}/mcp", MCP_TOKEN, timeout_s=2)
    with pytest.raises(SourceUnavailable):
        await src.discover()
    with pytest.raises(SourceUnavailable):
        await src.call("search_assets", {"query": "x"}, META)


async def test_wrong_token_is_source_unavailable(mcp_stack: tuple[str, Settings]) -> None:
    with pytest.raises(SourceUnavailable):
        await McpToolSource(mcp_stack[0], "wrong-token").discover()

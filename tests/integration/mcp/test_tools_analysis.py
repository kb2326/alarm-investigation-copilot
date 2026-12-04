from datetime import datetime, timedelta
from typing import Any

from tests.conftest import FIXED_NOW
from tests.integration.mcp.conftest import McpCalls


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


LAST_90 = {"start_time": iso(FIXED_NOW - timedelta(days=90)), "end_time": iso(FIXED_NOW)}
LAST_120 = {"start_time": iso(FIXED_NOW - timedelta(days=120)), "end_time": iso(FIXED_NOW)}


async def ok(c: McpCalls, tool: str, args: dict[str, Any]) -> Any:
    r = await c.call_tool(tool, args)
    assert not r.is_error, r.content[0].text
    return r


async def test_summarize_bfp101_groups_by_alarm_name(mcp_client: McpCalls) -> None:
    r = await ok(
        mcp_client,
        "summarize_alarms",
        {**LAST_90, "asset_ids": ["BFP-101"], "severity": ["high", "critical"]},
    )
    g = r.structured_content["groups"]
    assert g[0]["key"] == {"alarm_name": "Discharge Pressure Low"}
    assert set(g[0]["kpis"]) == {"alarm_count", "recurring_rate", "avg_ack_delay"}
    body = r.meta["upstream"][0]["body"]
    assert body["time_range"] == LAST_90 and body["group_by"] == ["alarm_name"]


async def test_trends_daily_points(mcp_client: McpCalls) -> None:
    start = FIXED_NOW.replace(hour=0) - timedelta(days=7)
    r = await ok(
        mcp_client,
        "get_alarm_trends",
        {
            "asset_ids": ["BFP-101"],
            "start_time": iso(start),
            "end_time": iso(start + timedelta(days=7)),
        },
    )
    series = r.structured_content["series"]
    assert series[0]["metric"] == "alarm_count" and len(series[0]["points"]) == 7


async def test_correlate_bfp101_finds_strainer_leading(mcp_client: McpCalls) -> None:
    r = await ok(
        mcp_client,
        "correlate_alarms",
        {**LAST_90, "asset_ids": ["BFP-101"], "severity_threshold": "high"},
    )
    pairs = r.structured_content["pairs"]
    strainer = next(p for p in pairs if p["alarm_b"]["alarm_name"] == "Suction Strainer DP High")
    assert strainer["median_lag_minutes"] < 0 and strainer["confidence"] >= 0.8
    assert any(p["alarm_b"] == {"asset_id": "DA-101", "alarm_name": "Level Low"} for p in pairs)
    assert r.meta["upstream"][0]["body"]["min_support"] == 2


async def test_floods_unit2_has_window(mcp_client: McpCalls) -> None:
    r = await ok(mcp_client, "analyze_alarm_floods", {**LAST_120, "unit": "Unit 2"})
    wins = r.structured_content["flood_windows"]
    assert wins and max(w["alarm_count"] for w in wins) >= 10


async def test_rationalization_unit4_chattering_and_stale(mcp_client: McpCalls) -> None:
    r = await ok(
        mcp_client,
        "find_rationalization_candidates",
        {**LAST_120, "unit": "Unit 4", "recurrence_threshold": 8, "stale_minutes_threshold": 180},
    )
    cands = {
        (c["asset_id"], c["alarm_name"], c["reason"]) for c in r.structured_content["candidates"]
    }
    assert ("CT-401", "Fan Vibration High", "chattering") in cands
    assert ("TK-401", "Level High", "stale") in cands


async def test_priority_bfp102_motor_current_is_p1(mcp_client: McpCalls) -> None:
    alarms = await ok(mcp_client, "list_alarms", {"asset_id": "BFP-102", "status": "active"})
    mch = next(
        a for a in alarms.structured_content["alarms"] if a["alarm_name"] == "Motor Current High"
    )
    r = await ok(mcp_client, "score_alarm_priority", {"alarm_id": mch["alarm_id"]})
    sc = r.structured_content
    assert sc["priority"] == "P1" and [f["name"] for f in sc["factors"]] == [
        "severity",
        "asset_criticality",
        "active",
        "recurrence_24h",
    ]
    missing = await mcp_client.call_tool("score_alarm_priority", {"alarm_id": "ALM-999999"})
    assert (
        missing.content[0].text == "No alarm with id ALM-999999. Use list_alarms to find valid ids"
    )


async def test_api_422_surfaces_as_invalid_request(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("get_alarm_trends", {**LAST_120, "bucket": "hourly"})
    assert r.is_error
    text = r.content[0].text
    assert text.startswith("Invalid request: ") and "2000" in text and "Expected:" in text


async def test_reversed_window_rejected_without_upstream(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool(
        "summarize_alarms", {"start_time": LAST_90["end_time"], "end_time": LAST_90["start_time"]}
    )
    assert r.is_error and "start_time must be before end_time" in r.content[0].text


async def test_correlate_requires_asset_ids_schema(mcp_client: McpCalls) -> None:
    for args in ({**LAST_90}, {**LAST_90, "asset_ids": []}):
        r = await mcp_client.call_tool("correlate_alarms", args)
        assert r.is_error and "asset_ids" in r.content[0].text


async def test_analysis_tools_have_full_metadata(mcp_client: McpCalls) -> None:
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    for name in (
        "summarize_alarms",
        "get_alarm_trends",
        "correlate_alarms",
        "analyze_alarm_floods",
        "find_rationalization_candidates",
        "score_alarm_priority",
    ):
        t = tools[name]
        assert t.title and t.output_schema and t.annotations.read_only_hint, name
        assert all(p.get("description") for p in t.input_schema["properties"].values()), name
    assert "negative" in tools["correlate_alarms"].description

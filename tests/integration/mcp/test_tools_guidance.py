from tests.integration.mcp.conftest import McpCalls


async def _active_dpl(c: McpCalls) -> str:
    r = await c.call_tool("list_alarms", {"asset_id": "BFP-101", "status": "active"})
    return str(next(a["alarm_id"] for a in r.structured_content["alarms"]
                    if a["alarm_name"] == "Discharge Pressure Low"))  # fmt: skip


async def test_recommendations_bfp101_dpl_has_three_steps_no_strainer(mcp_client: McpCalls) -> None:
    alarm_id = await _active_dpl(mcp_client)
    r = await mcp_client.call_tool("get_operator_recommendations", {"alarm_id": alarm_id})
    sc = r.structured_content
    assert not r.is_error and [a["step"] for a in sc["actions"]] == [1, 2, 3]
    assert sc["actions"][0]["action"] == "Acknowledge the alarm"
    assert all(a["source"] == "alarm_response_rules" for a in sc["actions"])
    # The API's advice never mentions the strainer (FLOW-05); related alarms may, and do.
    assert all("strainer" not in (a["action"] + a["rationale"]).lower() for a in sc["actions"])


async def test_recommendations_optional_blocks_follow_flags(mcp_client: McpCalls) -> None:
    alarm_id = await _active_dpl(mcp_client)
    default = await mcp_client.call_tool("get_operator_recommendations", {"alarm_id": alarm_id})
    sc = default.structured_content
    assert sc["related_context"] is not None and sc["historical_pattern"] is not None
    assert sc["asset_context"] is None
    sent = default.meta["upstream"][0]["body"]
    assert sent == {"alarm_id": alarm_id, "include_related": True,
                    "include_historical_pattern": True, "include_asset_context": False}  # fmt: skip
    bare = await mcp_client.call_tool(
        "get_operator_recommendations",
        {"alarm_id": alarm_id, "include_related": False, "include_historical_pattern": False,
         "include_asset_context": True},
    )  # fmt: skip
    b = bare.structured_content
    assert b["related_context"] is None and b["historical_pattern"] is None
    assert b["asset_context"]["asset_id"] == "BFP-101"


async def test_recommendations_unknown_alarm(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("get_operator_recommendations", {"alarm_id": "ALM-999999"})
    assert r.content[0].text == "No alarm with id ALM-999999. Use list_alarms to find valid ids"


async def test_kpi_definitions_five(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("list_kpi_definitions", {})
    names = {k["name"] for k in r.structured_content["kpis"]}
    assert names == {"alarm_count", "recurring_rate", "avg_ack_delay", "critical_count",
                     "suppression_candidate_rate"}  # fmt: skip

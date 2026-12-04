from datetime import timedelta
from typing import Any

from tests.conftest import FIXED_NOW
from tests.integration.mcp.conftest import McpCalls

READ_ONLY = {"read_only_hint": True, "destructive_hint": False, "idempotent_hint": True,
             "open_world_hint": False}  # fmt: skip


def iso(t: Any) -> str:
    return str(t.strftime("%Y-%m-%dT%H:%M:%SZ"))


async def test_search_assets_resolves_bfp101_first(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("search_assets", {"query": "Boiler Feed Pump 101"})
    assert not r.is_error
    assert r.structured_content["results"][0]["asset_id"] == "BFP-101"
    assert r.meta["upstream"][0]["path"] == "/assets/search"


async def test_get_asset_metadata_has_related_deaerator(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("get_asset_metadata", {"asset_id": "BFP-101"})
    related = {a["asset_id"] for a in r.structured_content["related_assets"]}
    assert "DA-101" in related and r.structured_content["maintenance_history"]


async def test_get_asset_metadata_unknown_is_404_hint(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("get_asset_metadata", {"asset_id": "XX-999"})
    assert r.is_error
    assert r.content[0].text == "No asset with id XX-999. Use search_assets to find valid ids"


async def test_get_asset_metadata_bad_pattern_rejected_by_schema(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("get_asset_metadata", {"asset_id": "boiler pump"})
    assert r.is_error and "asset_id" in r.content[0].text
    assert "upstream" not in (r.meta or {})  # rejected before any upstream call


async def test_list_alarms_bfp101_90_days_high_critical(mcp_client: McpCalls) -> None:
    args = {
        "asset_id": "BFP-101",
        "severity": ["high", "critical"],
        "start_time": iso(FIXED_NOW - timedelta(days=90)),
        "end_time": iso(FIXED_NOW),
    }
    r = await mcp_client.call_tool("list_alarms", args)
    sc = r.structured_content
    assert not r.is_error and sc["returned"] >= 27 and sc["truncated"] is False
    assert {a["asset_id"] for a in sc["alarms"]} == {"BFP-101"}
    assert {a["severity"] for a in sc["alarms"]} <= {"high", "critical"}
    q = r.meta["upstream"][0]["query"]
    assert q["severity"] == "high,critical" and q["start_time"].endswith("Z")


async def test_list_alarms_follows_pages(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool(
        "list_alarms", {"asset_id": "BFP-101", "page_size": 50, "max_items": 120}
    )
    sc = r.structured_content
    assert sc["returned"] == 120 and sc["truncated"] is True and sc["total_items"] > 120
    assert [u["query"]["page"] for u in r.meta["upstream"]] == ["1", "2", "3"]
    ids = [a["alarm_id"] for a in sc["alarms"]]
    assert len(set(ids)) == 120


async def test_list_alarms_truncation_boundary(mcp_client: McpCalls) -> None:
    base = {"asset_id": "BFP-102", "status": "active"}
    full = await mcp_client.call_tool("list_alarms", {**base, "max_items": 2})
    assert full.structured_content["total_items"] == 2
    assert (full.structured_content["returned"], full.structured_content["truncated"]) == (2, False)
    cut = await mcp_client.call_tool("list_alarms", {**base, "max_items": 1})
    assert (cut.structured_content["returned"], cut.structured_content["truncated"]) == (1, True)


async def test_list_alarms_empty_result(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("list_alarms", {"asset_id": "BFP-101", "status": "active",
                                                   "alarm_type": ["safety"]})  # fmt: skip
    sc = r.structured_content
    assert not r.is_error and (sc["returned"], sc["total_items"], sc["truncated"]) == (0, 0, False)


async def test_list_alarms_page_size_over_200_rejected(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("list_alarms", {"page_size": 500})
    assert r.is_error and "page_size" in r.content[0].text


async def test_get_alarm_detail_and_404_hint(mcp_client: McpCalls) -> None:
    first = await mcp_client.call_tool("list_alarms", {"asset_id": "BFP-101", "max_items": 1})
    alarm_id = first.structured_content["alarms"][0]["alarm_id"]
    r = await mcp_client.call_tool("get_alarm", {"alarm_id": alarm_id})
    assert r.structured_content["alarm_id"] == alarm_id
    assert isinstance(r.structured_content["related_alarm_ids"], list)
    missing = await mcp_client.call_tool("get_alarm", {"alarm_id": "ALM-999999"})
    assert missing.is_error
    assert (
        missing.content[0].text == "No alarm with id ALM-999999. Use list_alarms to find valid ids"
    )


async def test_tools_listed_with_annotations_title_and_output_schema(mcp_client: McpCalls) -> None:
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    for name in ("search_assets", "get_asset_metadata", "list_alarms", "get_alarm"):
        t = tools[name]
        assert t.title and t.description and t.output_schema, name
        assert {k: getattr(t.annotations, k) for k in READ_ONLY} == READ_ONLY, name
        props = t.input_schema["properties"]
        assert all(p.get("description") for p in props.values()), name


async def test_list_alarms_page_fanout_is_bounded(mcp_client: McpCalls) -> None:
    r = await mcp_client.call_tool("list_alarms", {"page_size": 1, "max_items": 1000})
    assert r.is_error and "upstream" not in (r.meta or {})  # rejected before any call
    text = r.content[0].text
    assert "more than 10 pages" in text and "page_size of at least 100" in text
    ok_call = await mcp_client.call_tool("list_alarms", {"page_size": 20, "max_items": 200})
    assert not ok_call.is_error and len(ok_call.meta["upstream"]) == 10


async def test_list_alarms_truncation_across_pages(mcp_client: McpCalls) -> None:
    base = {"asset_id": "BFP-101", "page_size": 50}
    total = (
        await mcp_client.call_tool("list_alarms", {**base, "max_items": 1})
    ).structured_content["total_items"]
    rest = total - 50  # starting at page 2
    full = await mcp_client.call_tool("list_alarms", {**base, "page": 2, "max_items": rest})
    sc = full.structured_content
    assert (sc["returned"], sc["truncated"]) == (rest, False)
    cut = await mcp_client.call_tool("list_alarms", {**base, "page": 2, "max_items": rest - 1})
    assert cut.structured_content["truncated"] is True

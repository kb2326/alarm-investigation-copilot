"""Alarm tools: list_alarms (follows pages), get_alarm."""

import math
from datetime import datetime
from typing import Annotated, Any, Literal

from mcp import types
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from ..models import AlarmDetailOut, AlarmListOut, AlarmPageIn, AlarmStatus, AlarmType, Severity
from ..pipeline import Caller, check_window, run_tool, run_tool_many
from ..upstream import AlarmApiClient
from . import ALARM_ID_PATTERN, ASSET_ID_PATTERN, READ_ONLY, TIME_HELP

AlarmId = Annotated[str, Field(pattern=ALARM_ID_PATTERN, description="Alarm id, e.g. ALM-000123")]
OptAssetId = Annotated[
    str | None, Field(pattern=ASSET_ID_PATTERN, description="Only this asset, e.g. BFP-101")
]
Site = Annotated[str | None, Field(description="Only this site, e.g. 'EastRefinery'")]
Unit = Annotated[str | None, Field(description="Only this unit, e.g. 'Unit 2'")]
Severities = Annotated[list[Severity] | None, Field(description="Any of these severities")]
Status = Annotated[AlarmStatus | None, Field(description="Only this status")]
AlarmTypes = Annotated[list[AlarmType] | None, Field(description="Any of these alarm types")]
Start = Annotated[datetime | None, Field(description=f"Window start (inclusive). {TIME_HELP}")]
End = Annotated[datetime | None, Field(description=f"Window end (exclusive). {TIME_HELP}")]
SortBy = Annotated[Literal["start_time", "severity", "priority"], Field(description="Sort field")]
SortOrder = Annotated[
    Literal["asc", "desc"],
    Field(description="desc = newest, most severe or most urgent first"),
]
Page = Annotated[int, Field(ge=1, description="First page to read (1-based)")]
PageSize = Annotated[int, Field(ge=1, le=200, description="Alarms per upstream page (1-200)")]
MaxItems = Annotated[int, Field(ge=1, le=1000, description="Stop after this many alarms (1-1000)")]

MAX_PAGES = 10  # upstream requests one list_alarms call may make (SEC-02: bounded fan-out)

LIST_EXPECTED = (
    "filters as documented; page_size 1-200, max_items 1-1000, ISO-8601 times with "
    "start_time before end_time"
)


def register_alarm_tools(mcp: MCPServer, api: AlarmApiClient) -> None:
    @mcp.tool(
        title="List alarms",
        description=(
            "Alarms filtered by asset, site, unit, severity, status, alarm type and time window "
            "(start_time inclusive, end_time exclusive), sorted as requested. Follows pages until "
            "max_items alarms are collected; total_items is the full match count and truncated "
            "is true when more matched than were returned. For one alarm's full detail, see "
            "get_alarm; for counts and KPIs over a window, see summarize_alarms."
        ),
        annotations=READ_ONLY,
    )
    async def list_alarms(
        ctx: Context,
        asset_id: OptAssetId = None,
        site: Site = None,
        unit: Unit = None,
        severity: Severities = None,
        status: Status = None,
        alarm_type: AlarmTypes = None,
        start_time: Start = None,
        end_time: End = None,
        sort_by: SortBy = "start_time",
        sort_order: SortOrder = "desc",
        page: Page = 1,
        page_size: PageSize = 100,
        max_items: MaxItems = 200,
    ) -> Annotated[types.CallToolResult, AlarmListOut]:
        if math.ceil(max_items / page_size) > MAX_PAGES:
            raise ToolError(
                f"Invalid request: max_items {max_items} with page_size {page_size} needs more "
                f"than {MAX_PAGES} pages. Expected: page_size of at least "
                f"{math.ceil(max_items / MAX_PAGES)}, or a smaller max_items"
            )
        if start_time is not None and end_time is not None:
            start_time, end_time = check_window(start_time, end_time)
        filters: dict[str, Any] = {
            "asset_id": asset_id, "site": site, "unit": unit, "severity": severity,
            "status": status, "alarm_type": alarm_type, "start_time": start_time,
            "end_time": end_time, "sort_by": sort_by, "sort_order": sort_order,
            "page_size": page_size,
        }  # fmt: skip

        async def calls(call: Caller) -> dict[str, Any]:
            alarms: list[dict[str, Any]] = []
            current, total = page, 0
            while True:
                body = AlarmPageIn.model_validate(
                    await call("GET", "/alarms", params={**filters, "page": current})
                )
                total = body.pagination.total_items
                alarms.extend(body.data)
                last_page = current >= body.pagination.total_pages
                if len(alarms) >= max_items or not body.data or last_page:
                    break
                current += 1
            alarms = alarms[:max_items]
            return {
                "alarms": alarms,
                "total_items": total,
                "returned": len(alarms),
                "truncated": (page - 1) * page_size + len(alarms) < total,
            }

        return await run_tool_many(ctx, api, tool="list_alarms", out_model=AlarmListOut,
                                   expected=LIST_EXPECTED, calls=calls)  # fmt: skip

    @mcp.tool(
        title="Get alarm",
        description=(
            "Full detail for one alarm: everything list_alarms returns plus description, "
            "setpoint and related_alarm_ids (alarms on the same or a related asset within ±15 "
            "minutes). For many alarms at once, see list_alarms."
        ),
        annotations=READ_ONLY,
    )
    async def get_alarm(
        ctx: Context, alarm_id: AlarmId
    ) -> Annotated[types.CallToolResult, AlarmDetailOut]:
        return await run_tool(
            ctx, api, tool="get_alarm", method="GET", path=f"/alarms/{alarm_id}",
            out_model=AlarmDetailOut, expected="an alarm id such as ALM-000123",
            not_found=("alarm", alarm_id, "list_alarms"),
        )  # fmt: skip

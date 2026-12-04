"""Guidance tools: the API's operator recommendations for an alarm, and KPI definitions."""

from typing import Annotated

from mcp import types
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import Field

from ..models import KpiDefinitionsOut, RecommendationsOut
from ..pipeline import run_tool
from ..upstream import AlarmApiClient
from . import READ_ONLY
from .params import AlarmId

IncludeRelated = Annotated[
    bool, Field(description="Add alarms on the same or related assets within ±15 minutes")
]
IncludeHistory = Annotated[
    bool, Field(description="Add how often this alarm occurred on the asset in the last 30 days")
]
IncludeAsset = Annotated[
    bool, Field(description="Add the asset's limits and related assets (see get_asset_metadata)")
]


def register_guidance_tools(mcp: MCPServer, api: AlarmApiClient) -> None:
    @mcp.tool(
        title="Get operator recommendations",
        description=(
            "The Alarm API's own recommended operator actions for one alarm, from its fixed "
            "alarm-response rules (generic per alarm name), with optional related alarms, "
            "30-day history and asset context. This is the API's advice, which the operating "
            "procedures and manuals may extend or contradict."
        ),
        annotations=READ_ONLY,
    )
    async def get_operator_recommendations(
        ctx: Context,
        alarm_id: AlarmId,
        include_related: IncludeRelated = True,
        include_historical_pattern: IncludeHistory = True,
        include_asset_context: IncludeAsset = False,
    ) -> Annotated[types.CallToolResult, RecommendationsOut]:
        body = {
            "alarm_id": alarm_id,
            "include_related": include_related,
            "include_historical_pattern": include_historical_pattern,
            "include_asset_context": include_asset_context,
        }
        return await run_tool(
            ctx,
            api,
            tool="get_operator_recommendations",
            method="POST",
            path="/recommendations/operator-actions",
            json=body,
            out_model=RecommendationsOut,
            expected="an alarm id such as ALM-000123",
            not_found=("alarm", alarm_id, "list_alarms"),
        )

    @mcp.tool(
        title="List KPI definitions",
        description=(
            "Definitions, formulas and units of the alarm KPIs that summarize_alarms reports "
            "(alarm_count, recurring_rate, avg_ack_delay, critical_count, "
            "suppression_candidate_rate)."
        ),
        annotations=READ_ONLY,
    )
    async def list_kpi_definitions(
        ctx: Context,
    ) -> Annotated[types.CallToolResult, KpiDefinitionsOut]:
        return await run_tool(
            ctx,
            api,
            tool="list_kpi_definitions",
            method="GET",
            path="/analytics/kpi-definitions",
            out_model=KpiDefinitionsOut,
            expected="no arguments",
        )

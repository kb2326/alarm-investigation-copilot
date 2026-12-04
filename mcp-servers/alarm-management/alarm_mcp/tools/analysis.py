"""Analysis tools over a time window: summary, trends, correlation, floods,
rationalization candidates, and the priority score of one alarm."""

from datetime import datetime
from typing import Annotated, Any, Literal

from mcp import types
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import Field

from ..models import (
    CorrelationOut,
    FloodOut,
    PriorityOut,
    RationalizationOut,
    Severity,
    SummaryOut,
    TrendsOut,
)
from ..pipeline import WINDOW_EXPECTED, check_window, run_tool
from ..upstream import AlarmApiClient, to_z
from . import READ_ONLY
from .params import (
    AlarmId,
    AlarmTypes,
    AssetIdItem,
    OptAssetIds,
    Severities,
    Site,
    Unit,
    WindowEnd,
    WindowStart,
)

GroupField = Literal[
    "asset_id", "asset_name", "alarm_name", "severity", "alarm_type", "site", "unit"
]
Kpi = Literal[
    "alarm_count", "recurring_rate", "avg_ack_delay", "critical_count", "suppression_candidate_rate"
]
GroupBy = Annotated[list[GroupField], Field(description="Fields to group by; [] = one total")]
Kpis = Annotated[
    list[Kpi],
    Field(
        min_length=1,
        description=(
            "alarm_count; recurring_rate (share that recurred within 24 h, 0-1); avg_ack_delay "
            "(seconds); critical_count; suppression_candidate_rate (share cleared in < 60 s). "
            "Definitions: list_kpi_definitions"
        ),
    ),
]
Bucket = Annotated[Literal["daily", "hourly"], Field(description="Bucket size (max 2000 buckets)")]
Metrics = Annotated[
    list[Literal["alarm_count", "avg_ack_delay"]],
    Field(min_length=1, description="Series to return"),
]
AssetIds = Annotated[
    list[AssetIdItem], Field(min_length=1, description="Assets whose alarms are the anchors")
]
LagWindow = Annotated[
    int,
    Field(ge=1, le=120, description="Minutes either side of an anchor that count as co-occurring"),
]
Threshold = Annotated[Severity, Field(description="Minimum anchor severity")]
MinSupport = Annotated[int, Field(ge=1, description="Drop pairs seen fewer times than this")]
FloodCount = Annotated[int, Field(ge=2, description="Alarms within the window that make a flood")]
FloodWindowMin = Annotated[int, Field(ge=1, le=1440, description="Rolling window in minutes")]
Recurrence = Annotated[
    int, Field(ge=2, description="Occurrences of one asset+alarm that count as chattering")
]
StaleMinutes = Annotated[
    int | None, Field(ge=1, description="Open longer than this many minutes = stale; omit to skip")
]


def _window(start: datetime, end: datetime) -> dict[str, str]:
    start, end = check_window(start, end)
    return {"start_time": to_z(start), "end_time": to_z(end)}


def _body(**fields: Any) -> dict[str, Any]:
    return {k: v for k, v in fields.items() if v is not None}


def register_analysis_tools(mcp: MCPServer, api: AlarmApiClient) -> None:
    @mcp.tool(
        title="Summarize alarms",
        description=(
            "Counts and KPIs for alarms in a time window, grouped by fields such as alarm_name, "
            "asset_id or severity (largest group first), plus totals. Useful for 'which alarms "
            "recur most'. For a time series, see get_alarm_trends; for individual alarms, "
            "see list_alarms."
        ),
        annotations=READ_ONLY,
    )
    async def summarize_alarms(
        ctx: Context,
        start_time: WindowStart,
        end_time: WindowEnd,
        asset_ids: OptAssetIds = None,
        site: Site = None,
        unit: Unit = None,
        severity: Severities = None,
        alarm_types: AlarmTypes = None,
        group_by: GroupBy = ["alarm_name"],  # noqa: B006 - immutable default for the schema
        kpis: Kpis = ["alarm_count", "recurring_rate", "avg_ack_delay"],  # noqa: B006
    ) -> Annotated[types.CallToolResult, SummaryOut]:
        body = _body(
            time_range=_window(start_time, end_time),
            asset_ids=asset_ids,
            site=site,
            unit=unit,
            severity=severity,
            alarm_types=alarm_types,
            group_by=group_by,
            kpis=kpis,
        )
        return await run_tool(
            ctx,
            api,
            tool="summarize_alarms",
            method="POST",
            path="/alarms/summary",
            json=body,
            out_model=SummaryOut,
            expected=f"{WINDOW_EXPECTED}; known group_by fields and KPIs",
        )

    @mcp.tool(
        title="Get alarm trends",
        description=(
            "Daily or hourly series of alarm count and/or average acknowledgement delay over a "
            "time window. Every bucket appears (count 0 and ack null when empty); at most 2000 "
            "buckets. For grouped totals, see summarize_alarms."
        ),
        annotations=READ_ONLY,
    )
    async def get_alarm_trends(
        ctx: Context,
        start_time: WindowStart,
        end_time: WindowEnd,
        asset_ids: OptAssetIds = None,
        site: Site = None,
        unit: Unit = None,
        severity: Severities = None,
        alarm_types: AlarmTypes = None,
        bucket: Bucket = "daily",
        metrics: Metrics = ["alarm_count"],  # noqa: B006
    ) -> Annotated[types.CallToolResult, TrendsOut]:
        body = _body(
            time_range=_window(start_time, end_time),
            asset_ids=asset_ids,
            site=site,
            unit=unit,
            severity=severity,
            alarm_types=alarm_types,
            bucket=bucket,
            metrics=metrics,
        )
        return await run_tool(
            ctx,
            api,
            tool="get_alarm_trends",
            method="POST",
            path="/alarms/trends",
            json=body,
            out_model=TrendsOut,
            expected=f"{WINDOW_EXPECTED}; at most 2000 buckets",
        )

    @mcp.tool(
        title="Correlate alarms",
        description=(
            "Alarms that co-occur with the anchor alarms on the given assets (also searching "
            "their related assets) within ±lag minutes: candidate contributing factors. Each pair "
            "has support, confidence, lift and median_lag_minutes; a negative lag means the "
            "related alarm usually comes first. Support and confidence are the reliable ranking; "
            "lift is inflated for rare alarms."
        ),
        annotations=READ_ONLY,
    )
    async def correlate_alarms(
        ctx: Context,
        asset_ids: AssetIds,
        start_time: WindowStart,
        end_time: WindowEnd,
        lag_window_minutes: LagWindow = 15,
        severity_threshold: Threshold = "medium",
        min_support: MinSupport = 2,
    ) -> Annotated[types.CallToolResult, CorrelationOut]:
        body = _body(
            asset_ids=asset_ids,
            time_range=_window(start_time, end_time),
            correlation_method="cooccurrence",
            lag_window_minutes=lag_window_minutes,
            severity_threshold=severity_threshold,
            min_support=min_support,
        )
        return await run_tool(
            ctx,
            api,
            tool="correlate_alarms",
            method="POST",
            path="/alarms/correlation",
            json=body,
            out_model=CorrelationOut,
            expected=f"{WINDOW_EXPECTED}; at least one asset id",
        )

    @mcp.tool(
        title="Analyze alarm floods",
        description=(
            "Flood windows in a time window: periods where at least threshold_count alarms "
            "started within rolling_window_minutes (overlaps merged), with the top 3 alarm names "
            "in each. Usually scoped by unit or site."
        ),
        annotations=READ_ONLY,
    )
    async def analyze_alarm_floods(
        ctx: Context,
        start_time: WindowStart,
        end_time: WindowEnd,
        unit: Unit = None,
        site: Site = None,
        threshold_count: FloodCount = 10,
        rolling_window_minutes: FloodWindowMin = 10,
    ) -> Annotated[types.CallToolResult, FloodOut]:
        body = _body(
            time_range=_window(start_time, end_time),
            unit=unit,
            site=site,
            threshold_count=threshold_count,
            rolling_window_minutes=rolling_window_minutes,
        )
        return await run_tool(
            ctx,
            api,
            tool="analyze_alarm_floods",
            method="POST",
            path="/alarms/flood-analysis",
            json=body,
            out_model=FloodOut,
            expected=WINDOW_EXPECTED,
        )

    @mcp.tool(
        title="Find rationalization candidates",
        description=(
            "Alarms worth reviewing under alarm rationalization (ISA-18.2): chattering (the same "
            "asset and alarm name at least recurrence_threshold times in the window) and stale "
            "(still open longer than stale_minutes_threshold, when given)."
        ),
        annotations=READ_ONLY,
    )
    async def find_rationalization_candidates(
        ctx: Context,
        start_time: WindowStart,
        end_time: WindowEnd,
        asset_ids: OptAssetIds = None,
        site: Site = None,
        unit: Unit = None,
        recurrence_threshold: Recurrence = 5,
        stale_minutes_threshold: StaleMinutes = None,
    ) -> Annotated[types.CallToolResult, RationalizationOut]:
        body = _body(
            time_range=_window(start_time, end_time),
            asset_ids=asset_ids,
            site=site,
            unit=unit,
            recurrence_threshold=recurrence_threshold,
            stale_minutes_threshold=stale_minutes_threshold,
        )
        return await run_tool(
            ctx,
            api,
            tool="find_rationalization_candidates",
            method="POST",
            path="/alarms/rationalization-candidates",
            json=body,
            out_model=RationalizationOut,
            expected=WINDOW_EXPECTED,
        )

    @mcp.tool(
        title="Score alarm priority",
        description=(
            "Priority of one alarm: score 0-100, band P1 (most urgent) to P4, and the weighted "
            "factors behind it (severity, asset criticality, active, recent alarms on the asset)."
        ),
        annotations=READ_ONLY,
    )
    async def score_alarm_priority(
        ctx: Context, alarm_id: AlarmId
    ) -> Annotated[types.CallToolResult, PriorityOut]:
        return await run_tool(
            ctx,
            api,
            tool="score_alarm_priority",
            method="POST",
            path="/alarms/priority-score",
            json={"alarm_id": alarm_id},
            out_model=PriorityOut,
            expected="an alarm id such as ALM-000123",
            not_found=("alarm", alarm_id, "list_alarms"),
        )

"""Output models: the MCP server's own copy of the Alarm API contract (docs/api-integration.md).

They become each tool's published output schema, and every upstream response is validated
against them before it reaches the model.
"""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Severity = Literal["medium", "high", "critical"]
AlarmStatus = Literal["active", "acknowledged", "cleared"]
AlarmType = Literal["safety", "device", "process"]


class AssetHit(BaseModel):
    asset_id: str
    name: str
    asset_type: str
    site: str
    unit: str
    criticality: str
    match_score: float


class AssetSearchOut(BaseModel):
    results: list[AssetHit]


class RelatedAsset(BaseModel):
    asset_id: str
    name: str
    relation: str


class MaintenanceRecord(BaseModel):
    date: date
    work_order: str
    description: str


class AssetMetadataOut(BaseModel):
    asset_id: str
    name: str
    asset_type: str
    site: str
    unit: str
    manufacturer: str
    model: str
    install_date: date
    criticality: str
    operating_limits: dict[str, float]
    related_assets: list[RelatedAsset]
    maintenance_history: list[MaintenanceRecord]


class AlarmOut(BaseModel):
    alarm_id: str
    asset_id: str
    alarm_name: str
    alarm_type: AlarmType
    severity: Severity
    status: AlarmStatus
    priority: int = Field(description="1 (most urgent) to 4, from the API's priority score")
    start_time: datetime
    end_time: datetime | None
    ack_time: datetime | None
    value: float
    limit: float
    unit_of_measure: str
    site: str
    unit: str


class AlarmDetailOut(AlarmOut):
    description: str
    setpoint: float
    related_alarm_ids: list[str] = Field(
        description="Alarms on the same or a related asset within ±15 minutes"
    )


class PaginationIn(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class AlarmPageIn(BaseModel):
    """One page of GET /alarms, as the API returns it (used while following pages)."""

    data: list[dict[str, Any]]
    pagination: PaginationIn


class AlarmListOut(BaseModel):
    alarms: list[AlarmOut]
    total_items: int = Field(description="All alarms matching the filters")
    returned: int = Field(description="Alarms in this result")
    truncated: bool = Field(description="True when more matching alarms exist than were returned")


class TimeRange(BaseModel):
    start_time: datetime
    end_time: datetime


class SummaryGroup(BaseModel):
    key: dict[str, str] = Field(description="The group_by fields and their values")
    kpis: dict[str, float | None] = Field(description="KPI name to value (null when undefined)")


class SummaryOut(BaseModel):
    time_range: TimeRange
    group_by: list[str]
    groups: list[SummaryGroup] = Field(description="Largest alarm count first")
    totals: dict[str, float | None]


class TrendPoint(BaseModel):
    t: datetime = Field(description="Bucket start (UTC)")
    value: float | None


class TrendSeries(BaseModel):
    metric: str
    points: list[TrendPoint]


class TrendsOut(BaseModel):
    bucket: str
    series: list[TrendSeries]


class AlarmRef(BaseModel):
    asset_id: str
    alarm_name: str


class CorrelationPair(BaseModel):
    alarm_a: AlarmRef = Field(description="The anchor alarm on a requested asset")
    alarm_b: AlarmRef = Field(description="The alarm that co-occurs with it")
    support: int = Field(description="Anchors with alarm_b within the lag window")
    confidence: float = Field(description="support / anchor count (0-1)")
    lift: float = Field(description="Confidence relative to chance; large for rare alarms")
    median_lag_minutes: float = Field(
        description="alarm_b start minus anchor start; negative = b first"
    )


class CorrelationOut(BaseModel):
    method: str
    lag_window_minutes: int
    pairs: list[CorrelationPair]


class TopAlarm(BaseModel):
    alarm_name: str
    count: int


class FloodWindow(BaseModel):
    start: datetime
    end: datetime
    alarm_count: int
    top_alarms: list[TopAlarm]


class FloodOut(BaseModel):
    unit: str | None
    site: str | None
    threshold_count: int
    rolling_window_minutes: int
    flood_windows: list[FloodWindow]


class RationalizationCandidate(BaseModel):
    alarm_name: str
    asset_id: str
    reason: Literal["chattering", "stale"]
    recurrence: int = Field(description="Occurrences of this asset and alarm name in the window")
    stale_minutes: int | None = Field(description="Minutes open, for stale candidates")


class RationalizationOut(BaseModel):
    candidates: list[RationalizationCandidate]


class PriorityFactor(BaseModel):
    name: str
    weight: float
    value: float


class PriorityOut(BaseModel):
    alarm_id: str
    score: int = Field(description="0-100; higher is more urgent")
    priority: Literal["P1", "P2", "P3", "P4"]
    factors: list[PriorityFactor]


class OperatorAction(BaseModel):
    step: int
    action: str
    rationale: str
    source: str = Field(description="Where the advice comes from: the API's alarm response rules")


class RelatedAlarm(BaseModel):
    alarm_id: str
    asset_id: str
    alarm_name: str
    severity: str
    start_time: datetime


class RelatedContext(BaseModel):
    related_alarm_ids: list[str]
    related_alarms: list[RelatedAlarm]


class AssetContext(BaseModel):
    asset_id: str
    name: str
    asset_type: str
    criticality: str
    operating_limits: dict[str, float]
    related_assets: list[RelatedAsset]


class HistoricalPattern(BaseModel):
    occurrences_30d: int = Field(description="Same asset and alarm name in the 30 days up to it")
    last_occurrence: datetime | None
    recurring: bool = Field(description="True when it occurred 3 or more times in 30 days")


class RecommendationsOut(BaseModel):
    alarm_id: str
    alarm_name: str
    asset_id: str
    actions: list[OperatorAction]
    related_context: RelatedContext | None
    asset_context: AssetContext | None
    historical_pattern: HistoricalPattern | None


class KpiDefinition(BaseModel):
    name: str
    definition: str
    formula: str
    unit: str


class KpiDefinitionsOut(BaseModel):
    kpis: list[KpiDefinition]

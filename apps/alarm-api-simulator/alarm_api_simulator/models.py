"""Request and response models. Shapes are documented in docs/api-integration.md."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .data.store import AlarmFilter
from .timeutil import TimeRange, UtcDatetime


class AssetSearchResult(BaseModel):
    asset_id: str
    name: str
    asset_type: str
    site: str
    unit: str
    criticality: str
    match_score: float


class AssetSearchResponse(BaseModel):
    results: list[AssetSearchResult]


class RelatedAsset(BaseModel):
    asset_id: str
    name: str
    relation: str


class MaintenanceRecord(BaseModel):
    date: date
    work_order: str
    description: str


class AssetMetadata(BaseModel):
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
    alarm_type: str
    severity: str
    status: str
    start_time: UtcDatetime
    end_time: UtcDatetime | None
    ack_time: UtcDatetime | None
    value: float
    limit: float
    unit_of_measure: str
    site: str
    unit: str
    priority: int


class AlarmDetail(AlarmOut):
    description: str
    setpoint: float
    related_alarm_ids: list[str]


class Pagination(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class AlarmPage(BaseModel):
    data: list[AlarmOut]
    pagination: Pagination


Severity = Literal["medium", "high", "critical"]
AlarmType = Literal["safety", "device", "process"]
GroupField = Literal[
    "asset_id", "asset_name", "alarm_name", "severity", "alarm_type", "site", "unit"
]
SummaryKpi = Literal[
    "alarm_count", "recurring_rate", "avg_ack_delay", "critical_count", "suppression_candidate_rate"
]
Number = int | float | None


class AnalysisRequest(BaseModel):
    """Fields shared by the analysis endpoints; they all become one AlarmFilter."""

    time_range: TimeRange
    asset_ids: list[str] | None = None
    site: str | None = None
    unit: str | None = None
    severity: list[Severity] | None = None
    alarm_types: list[AlarmType] | None = None

    def to_filter(self) -> AlarmFilter:
        return AlarmFilter(
            start=self.time_range.start_time,
            end=self.time_range.end_time,
            site=self.site,
            unit=self.unit,
            asset_ids=self.asset_ids,
            severity=self.severity,
            alarm_types=self.alarm_types,
        )


class SummaryRequest(AnalysisRequest):
    group_by: list[GroupField] = []
    kpis: list[SummaryKpi] = ["alarm_count"]


class SummaryGroup(BaseModel):
    key: dict[str, str]
    kpis: dict[str, Number]


class SummaryResponse(BaseModel):
    time_range: TimeRange
    group_by: list[GroupField]
    groups: list[SummaryGroup]
    totals: dict[str, Number]


class TrendsRequest(AnalysisRequest):
    bucket: Literal["daily", "hourly"] = "daily"
    metrics: list[Literal["alarm_count", "avg_ack_delay"]] = ["alarm_count"]


class TrendPoint(BaseModel):
    t: UtcDatetime
    value: Number


class TrendSeries(BaseModel):
    metric: str
    points: list[TrendPoint]


class TrendsResponse(BaseModel):
    bucket: str
    series: list[TrendSeries]


class CorrelationRequest(BaseModel):
    asset_ids: list[str] = Field(min_length=1)
    time_range: TimeRange
    correlation_method: Literal["cooccurrence"] = "cooccurrence"
    lag_window_minutes: int = Field(15, ge=1, le=120)
    severity_threshold: Severity = "medium"
    min_support: int = Field(1, ge=1)


class AlarmRef(BaseModel):
    asset_id: str
    alarm_name: str


class CorrelationPair(BaseModel):
    alarm_a: AlarmRef
    alarm_b: AlarmRef
    support: int
    confidence: float
    lift: float
    median_lag_minutes: float


class CorrelationResponse(BaseModel):
    method: str
    lag_window_minutes: int
    pairs: list[CorrelationPair]

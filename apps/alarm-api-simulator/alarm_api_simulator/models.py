"""Request and response models. Shapes are documented in docs/api-integration.md."""

from datetime import date, timedelta
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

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
MAX_TREND_BUCKETS = 2000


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

    @field_validator("metrics")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @model_validator(mode="after")
    def _cap_buckets(self) -> Self:
        step = timedelta(days=1) if self.bucket == "daily" else timedelta(hours=1)
        span = self.time_range.end_time - self.time_range.start_time
        if span / step > MAX_TREND_BUCKETS:
            raise ValueError(
                f"time_range holds more than {MAX_TREND_BUCKETS} {self.bucket} buckets"
            )
        return self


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


class FloodRequest(BaseModel):
    time_range: TimeRange
    unit: str | None = None
    site: str | None = None
    threshold_count: int = Field(10, ge=2)
    rolling_window_minutes: int = Field(10, ge=1, le=1440)


class TopAlarm(BaseModel):
    alarm_name: str
    count: int


class FloodWindowOut(BaseModel):
    start: UtcDatetime
    end: UtcDatetime
    alarm_count: int
    top_alarms: list[TopAlarm]


class FloodResponse(BaseModel):
    unit: str | None
    site: str | None
    threshold_count: int
    rolling_window_minutes: int
    flood_windows: list[FloodWindowOut]


class RationalizationRequest(BaseModel):
    time_range: TimeRange
    asset_ids: list[str] | None = None
    site: str | None = None
    unit: str | None = None
    recurrence_threshold: int = Field(5, ge=2)
    stale_minutes_threshold: int | None = Field(None, ge=1)


class RationalizationCandidate(BaseModel):
    alarm_name: str
    asset_id: str
    reason: Literal["chattering", "stale"]
    recurrence: int
    stale_minutes: int | None


class RationalizationResponse(BaseModel):
    candidates: list[RationalizationCandidate]


class AlarmIdRequest(BaseModel):
    alarm_id: str


class FactorOut(BaseModel):
    name: str
    weight: float
    value: float


class PriorityResponse(BaseModel):
    alarm_id: str
    score: int
    priority: Literal["P1", "P2", "P3", "P4"]
    factors: list[FactorOut]


class RecommendationRequest(BaseModel):
    alarm_id: str
    include_related: bool = False
    include_asset_context: bool = False
    include_historical_pattern: bool = False


class ActionOut(BaseModel):
    step: int
    action: str
    rationale: str
    source: Literal["alarm_response_rules"] = "alarm_response_rules"


class RelatedAlarmOut(BaseModel):
    alarm_id: str
    asset_id: str
    alarm_name: str
    severity: str
    start_time: UtcDatetime


class RelatedContext(BaseModel):
    related_alarm_ids: list[str]
    related_alarms: list[RelatedAlarmOut]


class AssetContext(BaseModel):
    asset_id: str
    name: str
    asset_type: str
    criticality: str
    operating_limits: dict[str, float]
    related_assets: list[RelatedAsset]


class HistoricalPattern(BaseModel):
    occurrences_30d: int
    last_occurrence: UtcDatetime | None
    recurring: bool


class RecommendationResponse(BaseModel):
    alarm_id: str
    alarm_name: str
    asset_id: str
    actions: list[ActionOut]
    related_context: RelatedContext | None
    asset_context: AssetContext | None
    historical_pattern: HistoricalPattern | None


class CalcFilters(BaseModel):
    start_time: UtcDatetime
    end_time: UtcDatetime
    unit: str | None = None
    site: str | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("filters.start_time must be before filters.end_time")
        return self


CalculationTypeName = Literal[
    "alarm_flood_index", "critical_alarm_density", "operator_response_efficiency",
    "nuisance_alarm_score",
]  # fmt: skip


class CalcGenerateRequest(BaseModel):
    calculation_type: CalculationTypeName
    filters: CalcFilters


class CalcGenerateResponse(BaseModel):
    calculation_id: str
    calculation_type: str
    language: Literal["python"] = "python"
    code: str
    filters: CalcFilters


class CalcExecuteRequest(BaseModel):
    calculation_id: str
    filters: CalcFilters | None = None


class CalcResultOut(BaseModel):
    value: float
    unit: str
    details: dict[str, Any]


class CalcExecuteResponse(BaseModel):
    calculation_id: str
    calculation_type: str
    result: CalcResultOut
    computed_at: UtcDatetime


class KpiDefinition(BaseModel):
    name: str
    definition: str
    formula: str
    unit: str


class KpiDefinitionsResponse(BaseModel):
    kpis: list[KpiDefinition]

"""Request and response models. Shapes are documented in docs/api-integration.md."""

from datetime import date

from pydantic import BaseModel

from .timeutil import UtcDatetime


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

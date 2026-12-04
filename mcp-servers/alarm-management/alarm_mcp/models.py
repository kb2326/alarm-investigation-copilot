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


class AlarmPageIn(BaseModel):
    """One page of GET /alarms, as the API returns it (used while following pages)."""

    data: list[dict[str, Any]]
    pagination: dict[str, int]


class AlarmListOut(BaseModel):
    alarms: list[AlarmOut]
    total_items: int = Field(description="All alarms matching the filters")
    returned: int = Field(description="Alarms in this result")
    truncated: bool = Field(description="True when more matching alarms exist than were returned")

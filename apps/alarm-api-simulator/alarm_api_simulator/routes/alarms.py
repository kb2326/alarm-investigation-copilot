"""Alarm list and detail."""

import math
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request

from ..auth import require_bearer
from ..data.generator import Alarm
from ..data.store import AlarmFilter, AlarmStore
from ..errors import ApiError
from ..faults import fault
from ..models import AlarmDetail, AlarmOut, AlarmPage, Pagination
from ..timeutil import UtcDatetime

router = APIRouter(dependencies=[Depends(require_bearer)])

SEVERITY_RANK = {"medium": 0, "high": 1, "critical": 2}
_STUB_PRIORITY = {"critical": 1, "high": 2, "medium": 3}


def priority_for(alarm: Alarm) -> int:
    """Severity-only stub; Task 7 replaces it with the scored priority."""
    return _STUB_PRIORITY[alarm.severity]


def _csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


def to_out(alarm: Alarm) -> AlarmOut:
    fields = asdict(alarm)
    fields.pop("description")
    fields.pop("setpoint")
    return AlarmOut(**fields, priority=priority_for(alarm))


def _store(request: Request) -> AlarmStore:
    store: AlarmStore = request.app.state.store
    return store


@router.get("/alarms", dependencies=[Depends(fault("alarms"))])
def list_alarms(
    request: Request,
    asset_id: str | None = None,
    site: str | None = None,
    unit: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    alarm_type: str | None = None,
    start_time: UtcDatetime | None = None,
    end_time: UtcDatetime | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    sort_by: Literal["start_time", "severity", "priority"] = "start_time",
    sort_order: Literal["asc", "desc"] = "desc",
) -> AlarmPage:
    if start_time and end_time and start_time >= end_time:
        raise ApiError(422, "validation_error", "start_time must be before end_time")
    rows = _store(request).query(
        AlarmFilter(
            start=start_time,
            end=end_time,
            site=site,
            unit=unit,
            status=status,
            asset_ids=[asset_id] if asset_id else None,
            severity=_csv(severity),
            alarm_types=_csv(alarm_type),
        )
    )
    reverse = sort_order == "desc"
    if sort_by == "severity":
        rows.sort(key=lambda a: (SEVERITY_RANK[a.severity], a.start_time), reverse=reverse)
    elif sort_by == "priority":
        # Priority 1 is the most urgent, so "desc" (most important first) means ascending number.
        rows.sort(key=lambda a: (-priority_for(a), a.start_time), reverse=reverse)
    else:
        rows.sort(key=lambda a: a.start_time, reverse=reverse)
    total = len(rows)
    offset = (page - 1) * page_size
    return AlarmPage(
        data=[to_out(a) for a in rows[offset : offset + page_size]],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=math.ceil(total / page_size),
        ),
    )


@router.get("/alarms/{alarm_id}", dependencies=[Depends(fault("alarm"))])
def get_alarm(request: Request, alarm_id: str) -> AlarmDetail:
    store = _store(request)
    alarm = store.get(alarm_id)
    if alarm is None:
        raise ApiError(404, "not_found", f"No alarm with id {alarm_id!r}")
    return AlarmDetail(
        **to_out(alarm).model_dump(),
        description=alarm.description,
        setpoint=alarm.setpoint,
        related_alarm_ids=store.related_alarm_ids(alarm),
    )

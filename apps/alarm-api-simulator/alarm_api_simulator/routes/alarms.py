"""Alarm list and detail."""

import math
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request

from ..auth import require_bearer
from ..data.store import AlarmFilter
from ..errors import ApiError
from ..faults import fault
from ..models import AlarmDetail, AlarmPage, Pagination
from ..timeutil import UtcDatetime
from .common import alarm_score, get_alarm_or_404, get_store, to_out

router = APIRouter(dependencies=[Depends(require_bearer)])

SEVERITY_RANK = {"medium": 0, "high": 1, "critical": 2}


SEVERITIES = ("medium", "high", "critical")
ALARM_TYPES = ("safety", "device", "process")


def _csv(value: str | None, name: str, allowed: tuple[str, ...]) -> list[str] | None:
    """Parse a comma list; an unknown value is a 422, never a silent empty result."""
    if not value:
        return None
    items = [v.strip() for v in value.split(",") if v.strip()]
    bad = [v for v in items if v not in allowed]
    if bad:
        raise ApiError(
            422, "validation_error", f"Invalid {name}: {', '.join(bad)}", {"allowed": list(allowed)}
        )
    return items


@router.get("/alarms", dependencies=[Depends(fault("alarms"))])
def list_alarms(
    request: Request,
    asset_id: str | None = None,
    site: str | None = None,
    unit: str | None = None,
    severity: str | None = None,
    status: Literal["active", "acknowledged", "cleared"] | None = None,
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
    store = get_store(request)
    rows = store.query(
        AlarmFilter(
            start=start_time,
            end=end_time,
            site=site,
            unit=unit,
            status=status,
            asset_ids=[asset_id] if asset_id else None,
            severity=_csv(severity, "severity", SEVERITIES),
            alarm_types=_csv(alarm_type, "alarm_type", ALARM_TYPES),
        )
    )
    reverse = sort_order == "desc"
    if sort_by == "severity":
        rows.sort(key=lambda a: (SEVERITY_RANK[a.severity], a.start_time), reverse=reverse)
    elif sort_by == "priority":
        # Sort on the score: "desc" puts the most urgent (highest score, P1) first.
        scores = {a.alarm_id: alarm_score(store, a)[0] for a in rows}
        rows.sort(key=lambda a: (scores[a.alarm_id], a.start_time), reverse=reverse)
    else:
        rows.sort(key=lambda a: a.start_time, reverse=reverse)
    total = len(rows)
    offset = (page - 1) * page_size
    return AlarmPage(
        data=[to_out(store, a) for a in rows[offset : offset + page_size]],
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=math.ceil(total / page_size),
        ),
    )


@router.get("/alarms/{alarm_id}", dependencies=[Depends(fault("alarm"))])
def get_alarm(request: Request, alarm_id: str) -> AlarmDetail:
    store = get_store(request)
    alarm = get_alarm_or_404(store, alarm_id)
    return AlarmDetail(
        **to_out(store, alarm).model_dump(),
        description=alarm.description,
        setpoint=alarm.setpoint,
        related_alarm_ids=store.related_alarm_ids(alarm),
    )

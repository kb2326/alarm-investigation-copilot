"""Alarm analysis endpoints: summary, trends, correlation."""

from fastapi import APIRouter, Depends, Request

from ..analytics.correlation import correlate
from ..analytics.summary import summarize
from ..analytics.trends import build_series
from ..auth import require_bearer
from ..data.catalog import ASSETS
from ..data.store import AlarmFilter, AlarmStore
from ..faults import fault
from ..models import (
    AlarmRef,
    CorrelationPair,
    CorrelationRequest,
    CorrelationResponse,
    SummaryGroup,
    SummaryRequest,
    SummaryResponse,
    TrendPoint,
    TrendSeries,
    TrendsRequest,
    TrendsResponse,
)

router = APIRouter(dependencies=[Depends(require_bearer)])

SEVERITY_ORDER = ("medium", "high", "critical")


def _store(request: Request) -> AlarmStore:
    store: AlarmStore = request.app.state.store
    return store


@router.post("/alarms/summary", dependencies=[Depends(fault("summary"))])
def summary(request: Request, body: SummaryRequest) -> SummaryResponse:
    alarms = _store(request).query(body.to_filter())
    result = summarize(alarms, ASSETS, body.group_by, body.kpis)
    return SummaryResponse(
        time_range=body.time_range,
        group_by=body.group_by,
        groups=[SummaryGroup(key=g.key, kpis=g.kpis) for g in result.groups],
        totals=result.totals,
    )


@router.post("/alarms/trends", dependencies=[Depends(fault("trends"))])
def trends(request: Request, body: TrendsRequest) -> TrendsResponse:
    alarms = _store(request).query(body.to_filter())
    series = build_series(
        alarms, body.time_range.start_time, body.time_range.end_time, body.bucket, body.metrics
    )
    return TrendsResponse(
        bucket=body.bucket,
        series=[
            TrendSeries(metric=s.metric, points=[TrendPoint(t=t, value=v) for t, v in s.points])
            for s in series
        ],
    )


@router.post("/alarms/correlation", dependencies=[Depends(fault("correlation"))])
def correlation(request: Request, body: CorrelationRequest) -> CorrelationResponse:
    store = _store(request)
    start, end = body.time_range.start_time, body.time_range.end_time
    neighbours = set(body.asset_ids)
    for asset_id in body.asset_ids:
        asset = ASSETS.get(asset_id)
        neighbours.update(rid for rid, _ in (asset.related if asset else ()))
    allowed = SEVERITY_ORDER[SEVERITY_ORDER.index(body.severity_threshold) :]
    anchors = store.query(
        AlarmFilter(start=start, end=end, asset_ids=body.asset_ids, severity=allowed)
    )
    candidates = store.query(AlarmFilter(start=start, end=end, asset_ids=sorted(neighbours)))
    pairs = correlate(
        anchors,
        candidates,
        lag=body.lag_window_minutes,
        window_minutes=(end - start).total_seconds() / 60,
        min_support=body.min_support,
    )
    return CorrelationResponse(
        method=body.correlation_method,
        lag_window_minutes=body.lag_window_minutes,
        pairs=[
            CorrelationPair(
                alarm_a=AlarmRef(asset_id=p.a_asset, alarm_name=p.a_name),
                alarm_b=AlarmRef(asset_id=p.b_asset, alarm_name=p.b_name),
                support=p.support,
                confidence=p.confidence,
                lift=p.lift,
                median_lag_minutes=p.median_lag_minutes,
            )
            for p in pairs
        ],
    )

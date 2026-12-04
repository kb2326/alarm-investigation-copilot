"""Alarm analysis endpoints: summary, trends, correlation, floods, rationalization,
priority score and operator recommendations."""

from datetime import timedelta

from fastapi import APIRouter, Depends, Request

from ..analytics.correlation import correlate
from ..analytics.floods import find_floods
from ..analytics.rationalization import find_candidates
from ..analytics.recommendations import actions_for
from ..analytics.summary import summarize
from ..analytics.trends import build_series
from ..auth import require_bearer
from ..data.catalog import ASSETS
from ..data.store import AlarmFilter
from ..faults import fault
from ..models import (
    ActionOut,
    AlarmIdRequest,
    AlarmRef,
    AssetContext,
    CorrelationPair,
    CorrelationRequest,
    CorrelationResponse,
    FactorOut,
    FloodRequest,
    FloodResponse,
    FloodWindowOut,
    HistoricalPattern,
    PriorityResponse,
    RationalizationCandidate,
    RationalizationRequest,
    RationalizationResponse,
    RecommendationRequest,
    RecommendationResponse,
    RelatedAlarmOut,
    RelatedAsset,
    RelatedContext,
    SummaryGroup,
    SummaryRequest,
    SummaryResponse,
    TopAlarm,
    TrendPoint,
    TrendSeries,
    TrendsRequest,
    TrendsResponse,
)
from .common import alarm_score, get_alarm_or_404, get_store

router = APIRouter(dependencies=[Depends(require_bearer)])

SEVERITY_ORDER = ("medium", "high", "critical")
HISTORY_WINDOW = timedelta(days=30)
RECURRING_MIN = 3


@router.post("/alarms/summary", dependencies=[Depends(fault("summary"))])
def summary(request: Request, body: SummaryRequest) -> SummaryResponse:
    alarms = get_store(request).query(body.to_filter())
    result = summarize(alarms, ASSETS, body.group_by, body.kpis)
    return SummaryResponse(
        time_range=body.time_range,
        group_by=body.group_by,
        groups=[SummaryGroup(key=g.key, kpis=g.kpis) for g in result.groups],
        totals=result.totals,
    )


@router.post("/alarms/trends", dependencies=[Depends(fault("trends"))])
def trends(request: Request, body: TrendsRequest) -> TrendsResponse:
    alarms = get_store(request).query(body.to_filter())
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
    store = get_store(request)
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


@router.post("/alarms/flood-analysis", dependencies=[Depends(fault("flood"))])
def flood_analysis(request: Request, body: FloodRequest) -> FloodResponse:
    alarms = get_store(request).query(
        AlarmFilter(
            start=body.time_range.start_time,
            end=body.time_range.end_time,
            site=body.site,
            unit=body.unit,
        )
    )
    windows = find_floods(alarms, body.threshold_count, body.rolling_window_minutes)
    return FloodResponse(
        unit=body.unit,
        site=body.site,
        threshold_count=body.threshold_count,
        rolling_window_minutes=body.rolling_window_minutes,
        flood_windows=[
            FloodWindowOut(
                start=w.start,
                end=w.end,
                alarm_count=w.alarm_count,
                top_alarms=[TopAlarm(alarm_name=n, count=c) for n, c in w.top_alarms],
            )
            for w in windows
        ],
    )


@router.post("/alarms/rationalization-candidates", dependencies=[Depends(fault("rationalization"))])
def rationalization(request: Request, body: RationalizationRequest) -> RationalizationResponse:
    alarms = get_store(request).query(
        AlarmFilter(
            start=body.time_range.start_time,
            end=body.time_range.end_time,
            site=body.site,
            unit=body.unit,
            asset_ids=body.asset_ids,
        )
    )
    measure_to = min(request.app.state.now, body.time_range.end_time)
    cands = find_candidates(
        alarms, body.recurrence_threshold, body.stale_minutes_threshold, measure_to
    )
    return RationalizationResponse(
        candidates=[
            RationalizationCandidate(
                alarm_name=c.alarm_name,
                asset_id=c.asset_id,
                reason=c.reason,
                recurrence=c.recurrence,
                stale_minutes=c.stale_minutes,
            )
            for c in cands
        ]
    )


@router.post("/alarms/priority-score", dependencies=[Depends(fault("priority"))])
def priority_score(request: Request, body: AlarmIdRequest) -> PriorityResponse:
    store = get_store(request)
    alarm = get_alarm_or_404(store, body.alarm_id)
    score, prio, factors = alarm_score(store, alarm)
    return PriorityResponse(
        alarm_id=alarm.alarm_id,
        score=score,
        priority=f"P{prio}",
        factors=[FactorOut(name=f.name, weight=f.weight, value=f.value) for f in factors],
    )


@router.post("/recommendations/operator-actions", dependencies=[Depends(fault("recommendations"))])
def operator_actions(request: Request, body: RecommendationRequest) -> RecommendationResponse:
    store = get_store(request)
    alarm = get_alarm_or_404(store, body.alarm_id)

    related = None
    if body.include_related:
        ids = store.related_alarm_ids(alarm)
        rows = [r for r in (store.get(i) for i in ids) if r is not None]
        related = RelatedContext(
            related_alarm_ids=ids,
            related_alarms=[
                RelatedAlarmOut(
                    alarm_id=r.alarm_id,
                    asset_id=r.asset_id,
                    alarm_name=r.alarm_name,
                    severity=r.severity,
                    start_time=r.start_time,
                )
                for r in rows
            ],
        )

    asset_ctx = None
    asset = ASSETS.get(alarm.asset_id)
    if body.include_asset_context and asset is not None:
        asset_ctx = AssetContext(
            asset_id=asset.asset_id,
            name=asset.name,
            asset_type=asset.asset_type,
            criticality=asset.criticality,
            operating_limits=asset.operating_limits,
            related_assets=[
                RelatedAsset(asset_id=rid, name=ASSETS[rid].name, relation=rel)
                for rid, rel in asset.related
            ],
        )

    history = None
    if body.include_historical_pattern:
        same = [
            a
            for a in store.query(
                AlarmFilter(
                    start=alarm.start_time - HISTORY_WINDOW,
                    end=alarm.start_time + timedelta(seconds=1),
                    asset_ids=[alarm.asset_id],
                )
            )
            if a.alarm_name == alarm.alarm_name
        ]
        earlier = [a for a in same if a.alarm_id != alarm.alarm_id]
        history = HistoricalPattern(
            occurrences_30d=len(same),
            last_occurrence=earlier[-1].start_time if earlier else None,
            recurring=len(same) >= RECURRING_MIN,
        )

    return RecommendationResponse(
        alarm_id=alarm.alarm_id,
        alarm_name=alarm.alarm_name,
        asset_id=alarm.asset_id,
        actions=[
            ActionOut(step=a.step, action=a.action, rationale=a.rationale)
            for a in actions_for(alarm.alarm_name)
        ],
        related_context=related,
        asset_context=asset_ctx,
        historical_pattern=history,
    )

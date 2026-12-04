"""Grouped alarm KPIs for POST /alarms/summary."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from statistics import mean

from ..data.catalog import Asset
from ..data.generator import Alarm

RECURRENCE_WINDOW = timedelta(hours=24)
SUPPRESSION_SECONDS = 60

Kpis = dict[str, float | None]


@dataclass(frozen=True)
class Group:
    key: dict[str, str]
    kpis: Kpis


@dataclass(frozen=True)
class SummaryResult:
    groups: list[Group]
    totals: Kpis


def _recurring_ids(alarms: Sequence[Alarm]) -> set[str]:
    """Alarms whose asset and name also occurred in the previous 24 h (within this list)."""
    last_seen: dict[tuple[str, str], list[Alarm]] = defaultdict(list)
    recurring: set[str] = set()
    for a in sorted(alarms, key=lambda x: x.start_time):
        seen = last_seen[(a.asset_id, a.alarm_name)]
        if seen and a.start_time - seen[-1].start_time <= RECURRENCE_WINDOW:
            recurring.add(a.alarm_id)
        seen.append(a)
    return recurring


def _kpis(alarms: Sequence[Alarm], kpis: Sequence[str], recurring: set[str]) -> Kpis:
    n = len(alarms)
    out: Kpis = {}
    for k in kpis:
        if k == "alarm_count":
            out[k] = n
        elif k == "critical_count":
            out[k] = sum(a.severity == "critical" for a in alarms)
        elif k == "recurring_rate":
            out[k] = round(sum(a.alarm_id in recurring for a in alarms) / n, 3) if n else 0.0
        elif k == "avg_ack_delay":
            delays = [(a.ack_time - a.start_time).total_seconds() for a in alarms if a.ack_time]
            out[k] = round(mean(delays), 1) if delays else None
        elif k == "suppression_candidate_rate":
            short = sum(
                a.end_time is not None
                and (a.end_time - a.start_time).total_seconds() < SUPPRESSION_SECONDS
                for a in alarms
            )
            out[k] = round(short / n, 3) if n else 0.0
    return out


def _field(a: Alarm, field: str, assets: Mapping[str, Asset]) -> str:
    if field == "asset_name":
        asset = assets.get(a.asset_id)
        return asset.name if asset else a.asset_id
    value: str = getattr(a, field)
    return value


def summarize(
    alarms: Sequence[Alarm],
    assets: Mapping[str, Asset],
    group_by: Sequence[str],
    kpis: Sequence[str],
) -> SummaryResult:
    recurring = _recurring_ids(alarms)
    buckets: dict[tuple[str, ...], list[Alarm]] = defaultdict(list)
    for a in alarms:
        buckets[tuple(_field(a, f, assets) for f in group_by)].append(a)
    if not group_by:
        buckets.setdefault((), [])
    groups = [
        Group(key=dict(zip(group_by, key, strict=True)), kpis=_kpis(rows, kpis, recurring))
        for key, rows in buckets.items()
    ]
    groups.sort(key=lambda g: (-len(buckets[tuple(g.key.values())]), tuple(g.key.values())))
    return SummaryResult(groups=groups, totals=_kpis(alarms, kpis, recurring))

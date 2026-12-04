"""Bucketed time series for POST /alarms/trends."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean

from ..data.generator import Alarm

BUCKETS = {"daily": timedelta(days=1), "hourly": timedelta(hours=1)}


@dataclass(frozen=True)
class Series:
    metric: str
    points: list[tuple[datetime, float | None]]


def _floor(t: datetime, bucket: str) -> datetime:
    t = t.replace(minute=0, second=0, microsecond=0)
    return t.replace(hour=0) if bucket == "daily" else t


def build_series(
    alarms: Sequence[Alarm],
    start: datetime,
    end: datetime,
    bucket: str,
    metrics: Sequence[str],
) -> list[Series]:
    """Every bucket from floor(start) up to end appears; empty count is 0, empty ack is None."""
    step = BUCKETS[bucket]
    starts: list[datetime] = []
    t = _floor(start, bucket)
    while t < end:
        starts.append(t)
        t += step
    rows: dict[datetime, list[Alarm]] = defaultdict(list)
    for a in alarms:
        rows[_floor(a.start_time, bucket)].append(a)
    series = []
    for metric in metrics:
        points: list[tuple[datetime, float | None]] = []
        for b in starts:
            in_bucket = rows.get(b, [])
            if metric == "alarm_count":
                points.append((b, len(in_bucket)))
            else:
                delays = [
                    (a.ack_time - a.start_time).total_seconds() for a in in_bucket if a.ack_time
                ]
                points.append((b, round(mean(delays), 1) if delays else None))
        series.append(Series(metric=metric, points=points))
    return series

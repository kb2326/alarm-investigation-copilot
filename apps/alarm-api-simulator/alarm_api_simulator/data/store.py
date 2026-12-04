"""In-memory alarm store with the filters every alarm endpoint shares."""

from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .catalog import Asset
from .generator import Alarm

RELATED_WINDOW = timedelta(minutes=15)
RECENT_WINDOW = timedelta(hours=24)


@dataclass(frozen=True)
class AlarmFilter:
    """All fields optional; the window is half-open: start <= start_time < end."""

    start: datetime | None = None
    end: datetime | None = None
    site: str | None = None
    unit: str | None = None
    status: str | None = None
    asset_ids: Sequence[str] | None = None
    severity: Sequence[str] | None = None
    alarm_types: Sequence[str] | None = None

    def matches(self, a: Alarm) -> bool:
        return (
            (self.start is None or a.start_time >= self.start)
            and (self.end is None or a.start_time < self.end)
            and (self.site is None or a.site == self.site)
            and (self.unit is None or a.unit == self.unit)
            and (self.status is None or a.status == self.status)
            and (not self.asset_ids or a.asset_id in self.asset_ids)
            and (not self.severity or a.severity in self.severity)
            and (not self.alarm_types or a.alarm_type in self.alarm_types)
        )


class AlarmStore:
    def __init__(self, alarms: Sequence[Alarm], assets: Mapping[str, Asset]) -> None:
        self._alarms = sorted(alarms, key=lambda a: a.start_time)
        self._starts = [a.start_time for a in self._alarms]
        self._by_id = {a.alarm_id: a for a in self._alarms}
        self._assets = assets

    def query(self, f: AlarmFilter) -> list[Alarm]:
        """Matching alarms in start-time order."""
        lo = bisect_left(self._starts, f.start) if f.start else 0
        hi = bisect_left(self._starts, f.end) if f.end else len(self._alarms)
        return [a for a in self._alarms[lo:hi] if f.matches(a)]

    def get(self, alarm_id: str) -> Alarm | None:
        return self._by_id.get(alarm_id)

    def related_alarm_ids(self, alarm: Alarm) -> list[str]:
        """Alarms on the same or a related asset that start within 15 minutes of this one."""
        asset = self._assets.get(alarm.asset_id)
        neighbours = {alarm.asset_id} | {rid for rid, _ in (asset.related if asset else ())}
        window = AlarmFilter(
            start=alarm.start_time - RELATED_WINDOW,
            end=alarm.start_time + RELATED_WINDOW + timedelta(seconds=1),
            asset_ids=sorted(neighbours),
        )
        return [a.alarm_id for a in self.query(window) if a.alarm_id != alarm.alarm_id]

    def recent_count_on_asset(self, alarm: Alarm) -> int:
        """Alarms on the same asset that started in the 24 h before this one (not itself)."""
        window = AlarmFilter(
            start=alarm.start_time - RECENT_WINDOW, end=alarm.start_time, asset_ids=[alarm.asset_id]
        )
        return len(self.query(window))

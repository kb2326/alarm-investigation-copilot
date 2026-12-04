"""Alarm flood windows for POST /alarms/flood-analysis."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..data.generator import Alarm

TOP_N = 3


@dataclass(frozen=True)
class FloodWindow:
    start: datetime
    end: datetime
    alarm_count: int
    top_alarms: list[tuple[str, int]]


def find_floods(alarms: Sequence[Alarm], threshold: int, window_minutes: int) -> list[FloodWindow]:
    """Runs where >= threshold alarms start within the rolling window; overlapping runs merge."""
    rows = sorted(alarms, key=lambda a: a.start_time)
    width = timedelta(minutes=window_minutes)
    spans: list[tuple[int, int]] = []  # inclusive index ranges
    j = 0
    for i, a in enumerate(rows):
        j = max(j, i)
        while j + 1 < len(rows) and rows[j + 1].start_time < a.start_time + width:
            j += 1
        if j - i + 1 >= threshold:
            if spans and i <= spans[-1][1]:
                spans[-1] = (spans[-1][0], j)
            else:
                spans.append((i, j))
    windows = []
    for lo, hi in spans:
        chunk = rows[lo : hi + 1]
        top = Counter(a.alarm_name for a in chunk).most_common(TOP_N)
        windows.append(FloodWindow(chunk[0].start_time, chunk[-1].start_time, len(chunk), top))
    return windows

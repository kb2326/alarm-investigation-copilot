"""Chattering and stale alarms for POST /alarms/rationalization-candidates."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ..data.generator import Alarm


@dataclass(frozen=True)
class Candidate:
    alarm_name: str
    asset_id: str
    reason: Literal["chattering", "stale"]
    recurrence: int
    stale_minutes: int | None


def find_candidates(
    alarms: Sequence[Alarm],
    recurrence_threshold: int,
    stale_threshold: int | None,
    measure_to: datetime,
) -> list[Candidate]:
    """chattering: same asset and name >= threshold times.
    stale: still open (active, or acknowledged without end) longer than the stale threshold,
    measured up to ``measure_to`` (the earlier of now and the range end)."""
    counts = Counter((a.asset_id, a.alarm_name) for a in alarms)
    out = [
        Candidate(name, asset_id, "chattering", n, None)
        for (asset_id, name), n in counts.most_common()
        if n >= recurrence_threshold
    ]
    if stale_threshold is not None:
        for a in alarms:
            if a.end_time is not None or a.status == "cleared":
                continue
            minutes = int((measure_to - a.start_time).total_seconds() // 60)
            if minutes > stale_threshold:
                n = counts[(a.asset_id, a.alarm_name)]
                out.append(Candidate(a.alarm_name, a.asset_id, "stale", n, minutes))
    return out

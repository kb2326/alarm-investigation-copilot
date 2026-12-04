"""Calculation code for POST /calculation-code/{generate,execute}.

``generate`` returns a read-only code template that shows the formula. ``execute`` never
runs that text: it calls the built-in Python function for the calculation type.
"""

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

from ..data.generator import Alarm

CalculationType = Literal[
    "alarm_flood_index", "critical_alarm_density", "operator_response_efficiency",
    "nuisance_alarm_score",
]  # fmt: skip

FLOOD_WINDOW = timedelta(minutes=10)
FLOOD_THRESHOLD = 10
ACK_TARGET_S = 300
CHATTER_GAP = timedelta(minutes=10)
SHORT_S = 60

TEMPLATES: dict[str, str] = {
    "alarm_flood_index": '''def alarm_flood_index(alarms, start, end):
    """Share of 10-minute windows in which at least 10 alarms start."""
    windows = ceil((end - start) / timedelta(minutes=10))
    counts = Counter((a.start_time - start) // timedelta(minutes=10) for a in alarms)
    return sum(c >= 10 for c in counts.values()) / windows
''',
    "critical_alarm_density": '''def critical_alarm_density(alarms, asset_count, start, end):
    """Critical alarms per asset per day."""
    days = (end - start) / timedelta(days=1)
    return sum(a.severity == "critical" for a in alarms) / (asset_count * days)
''',
    "operator_response_efficiency": '''def operator_response_efficiency(alarms):
    """Share of alarms acknowledged within 5 minutes."""
    fast = [a for a in alarms if a.ack_time and (a.ack_time - a.start_time).seconds <= 300]
    return len(fast) / len(alarms)
''',
    "nuisance_alarm_score": '''def nuisance_alarm_score(alarms):
    """Share of alarms that chatter (same asset and name again within 10 min) or last < 60 s."""
    nuisance = {a for a in alarms if repeats_within(a, minutes=10) or duration(a) < 60}
    return len(nuisance) / len(alarms)
''',
}


@dataclass(frozen=True)
class CalcResult:
    value: float
    unit: str
    details: dict[str, Any] = field(default_factory=dict)


def calculation_id(calculation_type: str, filters: Mapping[str, Any]) -> str:
    canonical = json.dumps(filters, sort_keys=True, separators=(",", ":"))
    return "calc-" + hashlib.sha256((calculation_type + canonical).encode()).hexdigest()[:12]


def _ratio(n: int, d: int) -> float:
    return round(n / d, 3) if d else 0.0


def _flood_index(alarms: Sequence[Alarm], start: datetime, end: datetime) -> CalcResult:
    total = math.ceil((end - start) / FLOOD_WINDOW)
    counts: dict[int, int] = {}
    for a in alarms:
        i = (a.start_time - start) // FLOOD_WINDOW
        counts[i] = counts.get(i, 0) + 1
    flooded = sum(c >= FLOOD_THRESHOLD for c in counts.values())
    return CalcResult(
        _ratio(flooded, total), "ratio", {"windows_total": total, "flood_windows": flooded}
    )


def _critical_density(
    alarms: Sequence[Alarm], asset_count: int, start: datetime, end: datetime
) -> CalcResult:
    days = (end - start) / timedelta(days=1)
    critical = sum(a.severity == "critical" for a in alarms)
    value = round(critical / (asset_count * days), 4) if asset_count and days else 0.0
    details = {"critical_alarms": critical, "assets": asset_count, "days": round(days, 2)}
    return CalcResult(value, "alarms/asset/day", details)


def _response_efficiency(alarms: Sequence[Alarm]) -> CalcResult:
    fast = sum(
        a.ack_time is not None and (a.ack_time - a.start_time).total_seconds() <= ACK_TARGET_S
        for a in alarms
    )
    details = {"alarms": len(alarms), "acked_within_5_min": fast}
    return CalcResult(_ratio(fast, len(alarms)), "ratio", details)


def _nuisance(alarms: Sequence[Alarm]) -> CalcResult:
    last: dict[tuple[str, str], datetime] = {}
    chattering = short = nuisance = 0
    for a in sorted(alarms, key=lambda x: x.start_time):
        key = (a.asset_id, a.alarm_name)
        chatter = key in last and a.start_time - last[key] <= CHATTER_GAP
        brief = a.end_time is not None and (a.end_time - a.start_time).total_seconds() < SHORT_S
        last[key] = a.start_time
        chattering += chatter
        short += brief
        nuisance += chatter or brief
    details = {"alarms": len(alarms), "chattering": chattering, "short_duration": short}
    return CalcResult(_ratio(nuisance, len(alarms)), "ratio", details)


def run(
    calculation_type: str,
    alarms: Sequence[Alarm],
    asset_count: int,
    start: datetime,
    end: datetime,
) -> CalcResult:
    """Run the built-in function for the type. The template text is never executed."""
    if calculation_type == "alarm_flood_index":
        return _flood_index(alarms, start, end)
    if calculation_type == "critical_alarm_density":
        return _critical_density(alarms, asset_count, start, end)
    if calculation_type == "operator_response_efficiency":
        return _response_efficiency(alarms)
    if calculation_type == "nuisance_alarm_score":
        return _nuisance(alarms)
    raise ValueError(f"unknown calculation type {calculation_type!r}")

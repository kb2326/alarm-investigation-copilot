"""Deterministic synthetic alarm data.

Two blocks are generated from the same story functions:

* the rolling block covers the 120 days before ``now``; every event sits at a fixed
  offset back from ``now``, so "the last 90 days" shows the same stories on any date;
* the Postman block covers 2026-05-01..2026-07-01, the window the Postman collections use.

Each story plants a pattern the copilot should be able to find (see docs/api-integration.md).
"""

import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from .catalog import ASSETS

Severity = Literal["medium", "high", "critical"]
Status = Literal["active", "acknowledged", "cleared"]
AlarmType = Literal["safety", "device", "process"]

POSTMAN_START = datetime(2026, 5, 1, tzinfo=UTC)
POSTMAN_END = datetime(2026, 7, 1, tzinfo=UTC)
ROLLING_DAYS = 120


@dataclass(frozen=True)
class Alarm:
    alarm_id: str
    asset_id: str
    alarm_name: str
    alarm_type: AlarmType
    severity: Severity
    status: Status
    start_time: datetime
    end_time: datetime | None
    ack_time: datetime | None
    value: float
    limit: float
    unit_of_measure: str
    site: str
    unit: str
    description: str
    setpoint: float


# alarm_name -> (alarm_type, unit of measure, limit, direction, description)
# direction +1 means the value exceeded a high limit, -1 means it fell below a low limit.
_NAMES: dict[str, tuple[AlarmType, str, float, int, str]] = {
    "Discharge Pressure Low": (
        "process",
        "bar",
        95.0,
        -1,
        "Pump discharge pressure below low limit",
    ),
    "Suction Strainer DP High": (
        "device",
        "bar",
        0.8,
        1,
        "Differential pressure across suction strainer high",
    ),
    "Bearing Temperature High": ("device", "degC", 85.0, 1, "Pump bearing temperature above limit"),
    "Vibration High": ("device", "mm/s", 7.1, 1, "Pump vibration above limit"),
    "Level Low": ("process", "%", 35.0, -1, "Deaerator level below low limit"),
    "Motor Current High": ("device", "A", 410.0, 1, "Motor current above limit"),
    "Discharge Pressure High": (
        "process",
        "bar",
        9.5,
        1,
        "Compressor discharge pressure above limit",
    ),
    "Anti-Surge Valve Position Deviation": (
        "device",
        "%",
        5.0,
        1,
        "Anti-surge valve position deviates from demand",
    ),
    "Motor Trip": ("safety", "A", 520.0, 1, "Motor tripped by protection relay"),
    "Low Flow": ("process", "m3/h", 120.0, -1, "Pump flow below minimum"),
    "Breaker Trip": ("safety", "A", 600.0, 1, "MCC breaker tripped on overcurrent"),
    "Cooling Fan Failure": ("device", "rpm", 900.0, -1, "Motor cooling fan speed below minimum"),
    "Fan Vibration High": ("device", "mm/s", 11.0, 1, "Cooling tower fan vibration above limit"),
    "Level High": ("process", "%", 90.0, 1, "Tank level above high limit"),
    "Outlet Temperature High": (
        "process",
        "degC",
        140.0,
        1,
        "Exchanger outlet temperature above limit",
    ),
    "Drum Level Low": ("process", "%", 40.0, -1, "Boiler drum level below low limit"),
    "Feedwater Flow Low": ("process", "t/h", 80.0, -1, "Feedwater flow below minimum"),
    "Seal Leak Detected": ("device", "l/h", 0.5, 1, "Mechanical seal leakage detected"),
    "Lube Oil Pressure Low": ("device", "bar", 1.2, -1, "Lube oil pressure below minimum"),
    "Inlet Temperature High": ("process", "degC", 45.0, 1, "Inlet temperature above limit"),
    "Insulation Resistance Low": ("device", "MOhm", 100.0, -1, "Winding insulation resistance low"),
    "Communication Loss": ("device", "s", 10.0, 1, "Lost communication with field device"),
}

# Background (noise) alarm names per asset type. They never reuse a story name on that asset.
_NOISE: dict[str, tuple[str, ...]] = {
    "boiler_feed_pump": ("Seal Leak Detected", "Lube Oil Pressure Low"),
    "deaerator": ("Communication Loss",),
    "boiler": ("Communication Loss", "Feedwater Flow Low"),
    "heat_exchanger": ("Inlet Temperature High", "Communication Loss"),
    "centrifugal_pump": ("Seal Leak Detected", "Communication Loss"),
    "compressor": ("Lube Oil Pressure Low", "Inlet Temperature High"),
    "cooling_fan": ("Communication Loss",),
    "tank": ("Communication Loss",),
    "electric_motor": ("Insulation Resistance Low", "Communication Loss"),
    "breaker": ("Communication Loss",),
}


@dataclass
class _Event:
    asset_id: str
    alarm_name: str
    severity: Severity
    start: datetime
    duration: timedelta | None  # None = still open
    ack_delay: timedelta | None
    status: Status


@dataclass
class _Block:
    end: datetime
    rng: random.Random
    rolling: bool
    events: list[_Event] = field(default_factory=list)

    def at(self, days: float = 0, hours: float = 0, minutes: float = 0) -> datetime:
        return self.end - timedelta(days=days, hours=hours, minutes=minutes)

    def add(
        self,
        asset_id: str,
        alarm_name: str,
        severity: Severity,
        start: datetime,
        *,
        open_: bool = False,
        acked: bool = False,
        duration_min: tuple[float, float] = (10, 90),
        duration_s: float | None = None,
    ) -> None:
        rng = self.rng
        ack = timedelta(seconds=rng.uniform(60, 420))
        if duration_s is not None:
            duration: timedelta | None = timedelta(seconds=duration_s)
        else:
            duration = timedelta(minutes=rng.uniform(*duration_min))
        if open_ and self.rolling:
            # Open alarms exist only in the rolling block; the Postman block lies in the past.
            status: Status = "acknowledged" if acked else "active"
            self.events.append(
                _Event(asset_id, alarm_name, severity, start, None, ack if acked else None, status)
            )
            return
        if duration is not None and ack > duration:
            ack = duration / 2
        self.events.append(_Event(asset_id, alarm_name, severity, start, duration, ack, "cleared"))


def _story_bfp101(b: _Block) -> None:
    """Recurring low discharge pressure with strainer-fouling and deaerator precursors."""
    rng = b.rng
    # 3 occurrences in the last 24 h (latest still active) + 18 spread over 2..88 days.
    offsets_h = [2.0, 9.0, 20.0] + [24 * (2 + i * 4.8 + rng.uniform(0, 0.8)) for i in range(18)]
    escalated = (1, 4, 8, 11, 15, 19)  # 6 escalations to critical, 2 min later
    for i, off in enumerate(offsets_h):
        t = b.at(hours=off)
        b.add("BFP-101", "Discharge Pressure Low", "high", t, open_=(i == 0))
        has_precursor = i % 7 != 6  # 18 of 21 have the strainer precursor
        if has_precursor:
            lag = rng.uniform(5, 12)
            b.add("BFP-101", "Suction Strainer DP High", "medium", t - timedelta(minutes=lag))
            if i in escalated:
                b.add("BFP-101", "Discharge Pressure Low", "critical", t + timedelta(minutes=2))
        if i % 2 == 0 or i in escalated:  # low deaerator level; always when it escalates
            b.add("DA-101", "Level Low", "high", t + timedelta(minutes=rng.uniform(-10, 10)))
        if i < 14:  # cavitation follows: bearing temperature, then vibration
            b.add(
                "BFP-101",
                "Bearing Temperature High",
                "high",
                t + timedelta(minutes=rng.uniform(20, 50)),
            )
        if i < 12:
            b.add("BFP-101", "Vibration High", "high", t + timedelta(minutes=rng.uniform(25, 55)))


def _story_bfp102(b: _Block) -> None:
    """Two active critical alarms right now."""
    b.add("BFP-102", "Motor Current High", "critical", b.at(minutes=35), open_=True)
    b.add("BFP-102", "Discharge Pressure Low", "critical", b.at(minutes=80), open_=True)


def _story_compressors(b: _Block) -> None:
    """Repeated high discharge pressure, each preceded by anti-surge valve deviation."""
    rng = b.rng
    for c, cid in enumerate(("C-201", "C-202", "C-203")):
        for i in range(8):
            if cid == "C-202" and i == 0:
                t = b.at(hours=3)
            else:
                t = b.at(days=3 + i * 10.5 + c * 1.3 + rng.uniform(0, 1))
            b.add(cid, "Discharge Pressure High", "high", t, open_=(cid == "C-202" and i == 0))
            lag = rng.uniform(2.5, 9.5)
            b.add(cid, "Anti-Surge Valve Position Deviation", "medium", t - timedelta(minutes=lag))


def _story_motor_trip(b: _Block) -> None:
    """Motor 501 trips; fan failure, low flow and breaker trip on related assets come first."""
    for days, open_ in ((0.0, True), (30.0, False), (60.0, False)):
        trip = b.at(days=days, minutes=40)
        b.add("FAN-501", "Cooling Fan Failure", "high", trip - timedelta(minutes=9))
        b.add("P-501", "Low Flow", "high", trip - timedelta(minutes=4))
        b.add("MCC-501", "Breaker Trip", "critical", trip - timedelta(minutes=1))
        b.add("M-501", "Motor Trip", "critical", trip, open_=open_)


def _story_unit2_flood(b: _Block) -> None:
    """14 alarms within 8 minutes across Unit 2 (not on BFP-101, to keep its story clean)."""
    rng = b.rng
    start = b.at(days=20, hours=6)
    names = (
        ("BLR-201", "Drum Level Low", "high"),
        ("BLR-201", "Feedwater Flow Low", "medium"),
        ("DA-101", "Communication Loss", "medium"),
        ("BFP-102", "Seal Leak Detected", "medium"),
    )
    for i in range(14):
        asset_id, name, sev = names[i % len(names)]
        b.add(asset_id, name, sev, start + timedelta(minutes=rng.uniform(0, 8)))  # type: ignore[arg-type]


def _story_chattering_and_stale(b: _Block) -> None:
    rng = b.rng
    day = b.at(days=10)
    for i in range(12):
        b.add(
            "CT-401",
            "Fan Vibration High",
            "medium",
            day + timedelta(minutes=i * 47 + rng.uniform(0, 5)),
            duration_s=rng.uniform(20, 50),
        )
    b.add(
        "TK-401",
        "Level High",
        "medium",
        b.at(minutes=300),
        open_=True,
        acked=True,
        duration_min=(300, 300),
    )


def _story_hx301(b: _Block) -> None:
    rng = b.rng
    for i in range(5):
        b.add(
            "HX-301",
            "Outlet Temperature High",
            "critical",
            b.at(days=5 + i * 16 + rng.uniform(0, 2)),
        )


def _noise(b: _Block, days: float) -> None:
    """About one medium alarm every two days per asset."""
    rng = b.rng
    for asset in ASSETS.values():
        names = _NOISE[asset.asset_type]
        for i in range(int(days // 2)):
            t = b.at(days=i * 2 + rng.uniform(0.05, 1.9))
            b.add(asset.asset_id, names[i % len(names)], "medium", t, duration_min=(5, 60))


_STORIES = (
    _story_bfp101,
    _story_bfp102,
    _story_compressors,
    _story_motor_trip,
    _story_unit2_flood,
    _story_chattering_and_stale,
    _story_hx301,
)


def _build(block: _Block, days: float) -> list[_Event]:
    for story in _STORIES:
        story(block)
    _noise(block, days)
    start = block.end - timedelta(days=days)
    return [e for e in block.events if start <= e.start < block.end]


def _to_alarm(n: int, e: _Event, rng: random.Random) -> Alarm:
    alarm_type, uom, limit, direction, description = _NAMES[e.alarm_name]
    asset = ASSETS[e.asset_id]
    value = round(limit * (1 + direction * rng.uniform(0.02, 0.15)), 2)
    return Alarm(
        alarm_id=f"ALM-{n:06d}",
        asset_id=e.asset_id,
        alarm_name=e.alarm_name,
        alarm_type=alarm_type,
        severity=e.severity,
        status=e.status,
        start_time=e.start.replace(microsecond=0),
        end_time=(e.start + e.duration).replace(microsecond=0) if e.duration else None,
        ack_time=(e.start + e.ack_delay).replace(microsecond=0) if e.ack_delay else None,
        value=value,
        limit=limit,
        unit_of_measure=uom,
        site=asset.site,
        unit=asset.unit,
        description=description,
        setpoint=limit,
    )


def generate_alarms(now: datetime, seed: int = 42) -> list[Alarm]:
    """Generate every alarm for both blocks, ids assigned in start-time order."""
    now = now.astimezone(UTC)
    rolling = _build(_Block(now, random.Random(seed), rolling=True), ROLLING_DAYS)
    postman_days = (POSTMAN_END - POSTMAN_START).days
    postman = _build(_Block(POSTMAN_END, random.Random(seed + 1), rolling=False), postman_days)
    events = sorted(rolling + postman, key=lambda e: (e.start, e.asset_id, e.alarm_name))
    value_rng = random.Random(seed + 2)
    return [_to_alarm(i + 1, e, value_rng) for i, e in enumerate(events)]

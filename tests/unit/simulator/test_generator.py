from collections import Counter
from datetime import timedelta

from alarm_api_simulator.data.catalog import ASSETS
from alarm_api_simulator.data.generator import POSTMAN_END, POSTMAN_START, Alarm, generate_alarms

from tests.conftest import FIXED_NOW

ALARMS = generate_alarms(FIXED_NOW)


def last(days: float) -> list[Alarm]:
    return [a for a in ALARMS if FIXED_NOW - timedelta(days=days) <= a.start_time < FIXED_NOW]


def precursor_ratio(targets: list[Alarm], asset_id: str, name: str, lo: int, hi: int) -> float:
    """Share of targets preceded lo..hi minutes earlier by alarm `name` on `asset_id`."""
    pre = [a.start_time for a in ALARMS if a.asset_id == asset_id and a.alarm_name == name]
    hits = sum(
        any(timedelta(minutes=lo) <= t.start_time - p <= timedelta(minutes=hi) for p in pre)
        for t in targets
    )
    return hits / len(targets)


def test_deterministic() -> None:
    assert generate_alarms(FIXED_NOW) == ALARMS


def test_ids_unique_and_ordered_by_start() -> None:
    assert len({a.alarm_id for a in ALARMS}) == len(ALARMS)
    assert [a.start_time for a in ALARMS] == sorted(a.start_time for a in ALARMS)
    assert ALARMS[0].alarm_id == "ALM-000001"


def test_every_alarm_matches_its_asset_site_and_unit() -> None:
    for a in ALARMS:
        asset = ASSETS[a.asset_id]
        assert (a.site, a.unit) == (asset.site, asset.unit)


def test_rolling_block_is_shift_invariant() -> None:
    later_now = FIXED_NOW + timedelta(days=1)
    later = generate_alarms(later_now)

    def sig(xs: list[Alarm], now: object) -> list[tuple[str, str, timedelta]]:
        return sorted(
            (a.asset_id, a.alarm_name, now - a.start_time)  # type: ignore[operator]
            for a in xs
            if now - a.start_time < timedelta(days=120)  # type: ignore[operator]
        )

    assert sig(ALARMS, FIXED_NOW) == sig(later, later_now)


def test_bfp101_recurring_story() -> None:
    hi = [a for a in last(90) if a.asset_id == "BFP-101" and a.severity in ("high", "critical")]
    assert len(hi) >= 40
    assert Counter(a.alarm_name for a in hi).most_common(1)[0][0] == "Discharge Pressure Low"
    dpl = [a for a in hi if a.alarm_name == "Discharge Pressure Low"]
    assert sum(a.start_time > FIXED_NOW - timedelta(hours=24) for a in dpl) >= 3
    assert precursor_ratio(dpl, "BFP-101", "Suction Strainer DP High", 5, 15) >= 0.8
    assert precursor_ratio_pm(dpl, "DA-101", "Level Low", 15) >= 0.5


def precursor_ratio_pm(targets: list[Alarm], asset_id: str, name: str, window: int) -> float:
    other = [a.start_time for a in ALARMS if a.asset_id == asset_id and a.alarm_name == name]
    hits = sum(
        any(abs(t.start_time - o) <= timedelta(minutes=window) for o in other) for t in targets
    )
    return hits / len(targets)


def test_bfp101_latest_discharge_pressure_low_is_active() -> None:
    dpl = [
        a for a in ALARMS if a.asset_id == "BFP-101" and a.alarm_name == "Discharge Pressure Low"
    ]
    assert dpl[-1].status == "active" and dpl[-1].end_time is None


def test_bfp102_two_active_critical() -> None:
    active = [a for a in ALARMS if a.asset_id == "BFP-102" and a.status == "active"]
    assert sorted((a.alarm_name, a.severity) for a in active) == [
        ("Discharge Pressure Low", "critical"),
        ("Motor Current High", "critical"),
    ]


def test_compressors_surge_story() -> None:
    for cid in ("C-201", "C-202", "C-203"):
        dph = [
            a for a in last(90) if a.asset_id == cid and a.alarm_name == "Discharge Pressure High"
        ]
        assert len(dph) == 8
        assert precursor_ratio(dph, cid, "Anti-Surge Valve Position Deviation", 2, 10) == 1.0
    assert any(a.asset_id == "C-202" and a.status == "active" for a in ALARMS)


def test_motor_trip_has_precursors_on_related_assets() -> None:
    trip = next(
        a
        for a in ALARMS
        if a.asset_id == "M-501" and a.alarm_name == "Motor Trip" and a.status == "active"
    )
    assert trip.severity == "critical" and trip.alarm_type == "safety"
    window = [
        a for a in ALARMS if timedelta(0) < trip.start_time - a.start_time <= timedelta(minutes=10)
    ]
    assert {(a.asset_id, a.alarm_name) for a in window} >= {
        ("P-501", "Low Flow"),
        ("MCC-501", "Breaker Trip"),
        ("FAN-501", "Cooling Fan Failure"),
    }
    assert len([a for a in ALARMS if a.asset_id == "M-501" and a.alarm_name == "Motor Trip"]) >= 3


def test_unit2_flood_window() -> None:
    starts = sorted(a.start_time for a in last(120) if a.unit == "Unit 2")
    assert any(sum(s <= t < s + timedelta(minutes=10) for t in starts) >= 12 for s in starts)


def test_chattering_and_stale_story() -> None:
    ct = [a for a in last(120) if a.asset_id == "CT-401" and a.alarm_name == "Fan Vibration High"]
    assert len(ct) >= 12
    assert all(
        a.end_time is not None and (a.end_time - a.start_time).total_seconds() < 60 for a in ct
    )
    tk = next(
        a
        for a in ALARMS
        if a.asset_id == "TK-401" and a.alarm_name == "Level High" and a.end_time is None
    )
    assert tk.status == "acknowledged" and FIXED_NOW - tk.start_time >= timedelta(minutes=180)


def test_hx301_critical_density() -> None:
    hx = [a for a in last(90) if a.asset_id == "HX-301" and a.severity == "critical"]
    assert len(hx) == 5


def test_postman_window_supports_every_chain() -> None:
    pm = [a for a in ALARMS if POSTMAN_START <= a.start_time < POSTMAN_END]
    for asset in ("BFP-101", "BFP-102", "C-201", "M-501", "HX-301", "CT-401"):
        assert any(a.asset_id == asset for a in pm), asset
    for unit in ("Unit 1", "Unit 2", "Unit 3", "Unit 4", "Unit 5"):
        assert any(a.unit == unit for a in pm), unit
    assert any(a.site == "SouthPlant" for a in pm)
    assert all(a.status != "active" for a in pm)
    assert any(a.status == "active" and a.site == "EastRefinery" for a in ALARMS)


def test_active_only_in_rolling_block() -> None:
    for a in ALARMS:
        if a.status == "active":
            assert FIXED_NOW - timedelta(days=1) < a.start_time < FIXED_NOW

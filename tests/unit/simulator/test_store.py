from datetime import timedelta

from alarm_api_simulator.data.catalog import ASSETS
from alarm_api_simulator.data.generator import generate_alarms
from alarm_api_simulator.data.store import AlarmFilter, AlarmStore

from tests.conftest import FIXED_NOW

STORE = AlarmStore(generate_alarms(FIXED_NOW), ASSETS)


def test_filter_half_open_window() -> None:
    first = STORE.query(AlarmFilter())[0]
    start = first.start_time
    assert first in STORE.query(AlarmFilter(start=start, end=start + timedelta(seconds=1)))
    assert first not in STORE.query(AlarmFilter(start=start - timedelta(days=1), end=start))


def test_filter_combines_fields() -> None:
    rows = STORE.query(AlarmFilter(site="EastRefinery", status="active", severity=["critical"]))
    assert rows and all(
        a.site == "EastRefinery" and a.status == "active" and a.severity == "critical" for a in rows
    )


def test_filter_by_asset_ids_and_types() -> None:
    rows = STORE.query(AlarmFilter(asset_ids=["M-501"], alarm_types=["safety"]))
    assert rows and {a.alarm_name for a in rows} == {"Motor Trip"}


def test_get_known_and_unknown() -> None:
    a = STORE.query(AlarmFilter())[5]
    assert STORE.get(a.alarm_id) == a
    assert STORE.get("ALM-999999") is None


def test_related_alarm_ids_includes_deaerator() -> None:
    dpl = [
        a
        for a in STORE.query(AlarmFilter(asset_ids=["BFP-101"]))
        if a.alarm_name == "Discharge Pressure Low"
    ]
    related_names = set()
    for a in dpl:
        for rid in STORE.related_alarm_ids(a):
            r = STORE.get(rid)
            assert r is not None and r.alarm_id != a.alarm_id
            related_names.add((r.asset_id, r.alarm_name))
    assert ("DA-101", "Level Low") in related_names
    assert ("BFP-101", "Suction Strainer DP High") in related_names


def test_recent_count_on_asset_excludes_self_and_later() -> None:
    bfp102 = STORE.query(AlarmFilter(asset_ids=["BFP-102"], status="active"))
    by_name = {a.alarm_name: a for a in bfp102}
    mch, dpl = by_name["Motor Current High"], by_name["Discharge Pressure Low"]
    # Motor Current High (35 min ago) comes after Discharge Pressure Low (80 min ago).
    assert STORE.recent_count_on_asset(mch) >= STORE.recent_count_on_asset(dpl) + 1

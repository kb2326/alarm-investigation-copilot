from dataclasses import replace
from datetime import timedelta

from alarm_api_simulator.analytics.rationalization import find_candidates

from tests.conftest import FIXED_NOW

from ._factory import make_alarm


def test_chattering_counts_same_asset_and_name() -> None:
    alarms = [make_alarm(i, i * 60, asset_id="CT-401", alarm_name="Fan Vibration High")
              for i in range(6)] + [make_alarm(50, 0)]  # fmt: skip
    cands = find_candidates(alarms, recurrence_threshold=5, stale_threshold=None,
                            measure_to=FIXED_NOW + timedelta(days=1))  # fmt: skip
    assert [(c.asset_id, c.alarm_name, c.reason, c.recurrence) for c in cands] == [
        ("CT-401", "Fan Vibration High", "chattering", 6)
    ]


def test_stale_open_alarm_measured_to_cutoff() -> None:
    open_acked = replace(make_alarm(1, -300, asset_id="TK-401", alarm_name="Level High"),
                         status="acknowledged", end_time=None)  # fmt: skip
    short = replace(make_alarm(2, -30), status="active", end_time=None)
    cleared = make_alarm(3, -600)
    cands = find_candidates([open_acked, short, cleared], recurrence_threshold=5,
                            stale_threshold=180, measure_to=FIXED_NOW)  # fmt: skip
    assert [(c.asset_id, c.reason, c.stale_minutes) for c in cands] == [("TK-401", "stale", 300)]


def test_no_stale_check_without_threshold() -> None:
    open_alarm = replace(make_alarm(1, -300), status="active", end_time=None)
    assert find_candidates([open_alarm], 5, None, FIXED_NOW) == []

from datetime import timedelta

from alarm_api_simulator.analytics.calculations import TEMPLATES, calculation_id, run

from tests.conftest import FIXED_NOW

from ._factory import make_alarm

START, END = FIXED_NOW, FIXED_NOW + timedelta(days=2)


def test_calculation_id_is_deterministic_and_order_independent() -> None:
    a = calculation_id("critical_alarm_density", {"unit": "Unit 3", "start_time": "x"})
    b = calculation_id("critical_alarm_density", {"start_time": "x", "unit": "Unit 3"})
    assert a == b and a.startswith("calc-") and len(a) == 17
    assert a != calculation_id("nuisance_alarm_score", {"unit": "Unit 3", "start_time": "x"})


def test_every_type_has_a_template() -> None:
    assert set(TEMPLATES) == {
        "alarm_flood_index", "critical_alarm_density", "operator_response_efficiency",
        "nuisance_alarm_score",
    }  # fmt: skip


def test_critical_density_per_asset_per_day() -> None:
    alarms = [make_alarm(i, i * 60, severity="critical") for i in range(4)] + [make_alarm(9, 5)]
    r = run("critical_alarm_density", alarms, asset_count=2, start=START, end=END)
    assert r.value == 1.0 and r.unit == "alarms/asset/day"  # 4 / (2 assets * 2 days)


def test_response_efficiency_share_acked_within_5_min() -> None:
    alarms = [
        make_alarm(1, 0, ack_s=120),
        make_alarm(2, 1, ack_s=600),
        make_alarm(3, 2, ack_s=None),
    ]
    r = run("operator_response_efficiency", alarms, asset_count=1, start=START, end=END)
    assert r.value == 0.333 and r.details["acked_within_5_min"] == 1


def test_flood_index_share_of_flooded_windows() -> None:
    burst = [make_alarm(i, i * 0.5) for i in range(10)]  # one 10-minute window flooded
    r = run("alarm_flood_index", burst, asset_count=1, start=START, end=START + timedelta(hours=1))
    assert r.details == {"windows_total": 6, "flood_windows": 1} and r.value == 0.167


def test_nuisance_counts_chattering_and_short() -> None:
    alarms = [
        make_alarm(1, 0), make_alarm(2, 5),  # second repeats within 10 min -> chattering
        make_alarm(3, 100, alarm_name="Level High", duration_s=20),  # short
        make_alarm(4, 500, alarm_name="Level Low"),
    ]  # fmt: skip
    r = run("nuisance_alarm_score", alarms, asset_count=1, start=START, end=END)
    assert r.value == 0.5

from alarm_api_simulator.analytics.summary import summarize
from alarm_api_simulator.data.catalog import ASSETS

from ._factory import make_alarm

# Three DPL on BFP-101: at 0 min, +60 min (recurs), +3 days (does not recur).
# One Vibration High, critical, 30 s long (suppression candidate), never acked.
ALARMS = [
    make_alarm(1, 0),
    make_alarm(2, 60, ack_s=300),
    make_alarm(3, 3 * 24 * 60),
    make_alarm(4, 10, alarm_name="Vibration High", severity="critical", duration_s=30, ack_s=None),
]


def test_recurring_rate_counts_same_asset_and_name_in_previous_24h() -> None:
    result = summarize(ALARMS, ASSETS, [], ["recurring_rate"])
    assert result.totals["recurring_rate"] == 0.25  # only alarm 2 recurs


def test_kpis_totals() -> None:
    kpis = ["alarm_count", "avg_ack_delay", "critical_count", "suppression_candidate_rate"]
    t = summarize(ALARMS, ASSETS, [], kpis).totals
    assert t == {
        "alarm_count": 4,
        "avg_ack_delay": 180.0,  # (120 + 300 + 120) / 3 acked
        "critical_count": 1,
        "suppression_candidate_rate": 0.25,
    }


def test_group_by_name_sorted_by_count_with_asset_name() -> None:
    result = summarize(ALARMS, ASSETS, ["asset_name", "alarm_name"], ["alarm_count"])
    keys = [g.key for g in result.groups]
    assert keys[0] == {"asset_name": "Boiler Feed Pump 101", "alarm_name": "Discharge Pressure Low"}
    assert [g.kpis["alarm_count"] for g in result.groups] == [3, 1]


def test_avg_ack_delay_none_when_nothing_acked() -> None:
    result = summarize([ALARMS[3]], ASSETS, [], ["avg_ack_delay"])
    assert result.totals["avg_ack_delay"] is None


def test_no_group_by_gives_one_group() -> None:
    result = summarize(ALARMS, ASSETS, [], ["alarm_count"])
    assert len(result.groups) == 1 and result.groups[0].key == {}

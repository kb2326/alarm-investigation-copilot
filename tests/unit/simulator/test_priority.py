from alarm_api_simulator.analytics.priority import score_priority
from alarm_api_simulator.data.catalog import ASSETS

from ._factory import make_alarm


def test_priority_factor_names_and_weights() -> None:
    alarm = make_alarm(1, 0, severity="critical")  # cleared, on BFP-101
    score, _prio, factors = score_priority(alarm, ASSETS["BFP-101"], recent_count_24h=10)
    assert [(f.name, f.weight) for f in factors] == [
        ("severity", 0.4),
        ("asset_criticality", 0.3),
        ("active", 0.2),
        ("recurrence_24h", 0.1),
    ]
    values = {f.name: f.value for f in factors}
    assert values["severity"] == 1.0 and values["active"] == 0.0 and values["recurrence_24h"] == 1.0
    crit = values["asset_criticality"]
    assert score == round(100 * (0.4 + 0.3 * crit + 0.1))


def test_priority_bands() -> None:
    asset = ASSETS["BFP-101"]
    medium = make_alarm(1, 0, severity="medium")
    score, prio, _ = score_priority(medium, asset, recent_count_24h=0)
    expected = 1 if score >= 75 else 2 if score >= 50 else 3 if score >= 25 else 4
    assert prio == expected
    assert 0 <= score <= 100

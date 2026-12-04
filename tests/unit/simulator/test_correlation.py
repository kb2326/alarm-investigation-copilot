from alarm_api_simulator.analytics.correlation import correlate

from ._factory import make_alarm


def test_support_confidence_lift_and_lag() -> None:
    # 4 anchors (DPL) 1 day apart; strainer precedes 3 of them by 8 min; one strainer far away.
    day = 24 * 60
    anchors = [make_alarm(i, i * day) for i in range(4)]
    strainer = [
        make_alarm(10 + i, i * day - 8, alarm_name="Suction Strainer DP High", severity="medium")
        for i in range(3)
    ] + [make_alarm(20, 2 * day + 600, alarm_name="Suction Strainer DP High")]
    pairs = correlate(anchors, anchors + strainer, lag=15, window_minutes=4 * day, min_support=1)
    p = next(p for p in pairs if p.b_name == "Suction Strainer DP High")
    assert (p.support, p.confidence, p.median_lag_minutes) == (3, 0.75, -8.0)
    # lift = 0.75 / (4 candidates * 2 * 15 / 5760 min) = 36.0
    assert p.lift == 36.0


def test_same_asset_same_name_excluded_and_min_support() -> None:
    anchors = [make_alarm(1, 0), make_alarm(2, 5)]
    pairs = correlate(anchors, anchors, lag=15, window_minutes=1000, min_support=1)
    assert pairs == []
    other = [make_alarm(3, 3, asset_id="DA-101", alarm_name="Level Low")]
    assert correlate(anchors, other, lag=15, window_minutes=1000, min_support=3) == []

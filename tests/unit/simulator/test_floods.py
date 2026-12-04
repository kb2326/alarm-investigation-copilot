from alarm_api_simulator.analytics.floods import find_floods

from ._factory import make_alarm


def test_flood_window_merges_overlaps_and_counts_top_names() -> None:
    burst = [make_alarm(i, i * 0.5, alarm_name="Drum Level Low" if i % 3 else "Level Low")
             for i in range(12)]  # fmt: skip  # 12 alarms in 5.5 minutes
    quiet = [make_alarm(100 + i, 600 + i * 30) for i in range(5)]
    windows = find_floods(burst + quiet, threshold=10, window_minutes=10)
    assert len(windows) == 1
    w = windows[0]
    assert w.alarm_count == 12
    assert w.start == burst[0].start_time and w.end == burst[-1].start_time
    assert w.top_alarms[0] == ("Drum Level Low", 8)
    assert len(w.top_alarms) <= 3


def test_no_flood_below_threshold() -> None:
    assert find_floods([make_alarm(i, i) for i in range(9)], threshold=10, window_minutes=10) == []

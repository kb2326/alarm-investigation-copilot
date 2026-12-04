from datetime import timedelta

from alarm_api_simulator.analytics.trends import build_series

from tests.conftest import FIXED_NOW

from ._factory import make_alarm

DAY0 = FIXED_NOW.replace(hour=0)


def test_daily_has_every_bucket_with_zero_and_null() -> None:
    alarms = [make_alarm(1, 0), make_alarm(2, 30, ack_s=300)]  # both on FIXED_NOW's day
    series = build_series(alarms, DAY0 - timedelta(days=6), DAY0 + timedelta(days=1), "daily",
                          ["alarm_count", "avg_ack_delay"])  # fmt: skip
    count, ack = series
    assert count.metric == "alarm_count" and len(count.points) == 7
    assert [v for _, v in count.points] == [0, 0, 0, 0, 0, 0, 2]
    assert [v for _, v in ack.points][:6] == [None] * 6 and ack.points[-1][1] == 210.0
    assert count.points[0][0] == DAY0 - timedelta(days=6)


def test_hourly_buckets_floor_unaligned_start() -> None:
    series = build_series([], FIXED_NOW + timedelta(minutes=30), FIXED_NOW + timedelta(hours=3),
                          "hourly", ["alarm_count"])  # fmt: skip
    times = [t for t, _ in series[0].points]
    assert times == [FIXED_NOW + timedelta(hours=h) for h in range(3)]

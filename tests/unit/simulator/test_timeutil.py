from datetime import UTC, datetime

import pytest
from alarm_api_simulator.timeutil import TimeRange, to_z
from pydantic import ValidationError


def test_naive_is_utc() -> None:
    tr = TimeRange(start_time="2026-05-01T00:00:00", end_time="2026-05-02T00:00:00Z")  # type: ignore[arg-type]
    assert tr.start_time == datetime(2026, 5, 1, tzinfo=UTC)


def test_offset_is_converted_to_utc() -> None:
    tr = TimeRange(start_time="2026-05-01T05:30:00+05:30", end_time="2026-05-02T00:00:00Z")  # type: ignore[arg-type]
    assert tr.start_time == datetime(2026, 5, 1, tzinfo=UTC)


def test_inverted_range_rejected() -> None:
    with pytest.raises(ValidationError):
        TimeRange(start_time="2026-05-02T00:00:00Z", end_time="2026-05-01T00:00:00Z")  # type: ignore[arg-type]


def test_to_z() -> None:
    assert to_z(datetime(2026, 5, 1, tzinfo=UTC)) == "2026-05-01T00:00:00Z"

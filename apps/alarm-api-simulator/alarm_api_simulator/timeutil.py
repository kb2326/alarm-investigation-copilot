"""UTC timestamp handling shared by every request and response model."""

from datetime import UTC, datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, PlainSerializer, model_validator


def _as_utc(value: datetime) -> datetime:
    # Naive timestamps are read as UTC; aware ones are converted to UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def to_z(value: datetime) -> str:
    """Format as 2026-05-01T00:00:00Z."""
    return _as_utc(value).strftime("%Y-%m-%dT%H:%M:%SZ")


UtcDatetime = Annotated[
    datetime,
    AfterValidator(_as_utc),
    PlainSerializer(to_z, return_type=str),
]


class TimeRange(BaseModel):
    start_time: UtcDatetime
    end_time: UtcDatetime

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("time_range.start_time must be before time_range.end_time")
        return self

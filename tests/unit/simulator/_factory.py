"""Hand-built alarms for analytics unit tests."""

from datetime import timedelta

from alarm_api_simulator.data.generator import Alarm

from tests.conftest import FIXED_NOW


def make_alarm(
    n: int,
    minutes: float,
    asset_id: str = "BFP-101",
    alarm_name: str = "Discharge Pressure Low",
    severity: str = "high",
    duration_s: float | None = 600,
    ack_s: float | None = 120,
) -> Alarm:
    start = FIXED_NOW + timedelta(minutes=minutes)
    return Alarm(
        alarm_id=f"ALM-{n:06d}",
        asset_id=asset_id,
        alarm_name=alarm_name,
        alarm_type="process",
        severity=severity,  # type: ignore[arg-type]
        status="cleared",
        start_time=start,
        end_time=start + timedelta(seconds=duration_s) if duration_s is not None else None,
        ack_time=start + timedelta(seconds=ack_s) if ack_s is not None else None,
        value=90.0,
        limit=95.0,
        unit_of_measure="bar",
        site="EastRefinery",
        unit="Unit 2",
        description="",
        setpoint=95.0,
    )

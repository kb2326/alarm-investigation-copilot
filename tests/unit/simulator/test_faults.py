import pytest
from alarm_api_simulator.faults import FaultPlan


def test_parse() -> None:
    plan = FaultPlan.parse("correlation:500, alarms:slow")
    assert plan.action_for("alarms") == "slow"
    assert plan.action_for("correlation") == "500"
    assert plan.action_for("summary") is None


def test_empty_spec_has_no_faults() -> None:
    assert FaultPlan.parse("").action_for("alarms") is None


def test_unknown_action_rejected() -> None:
    with pytest.raises(ValueError, match="418"):
        FaultPlan.parse("alarms:418")

from alarm_api_simulator.analytics.recommendations import RULES, actions_for


def test_discharge_pressure_low_text_is_exact_and_never_mentions_strainer() -> None:
    actions = actions_for("Discharge Pressure Low")
    assert [a.action for a in actions] == [
        "Acknowledge the alarm",
        "Monitor discharge pressure trend for 30 minutes",
        "Notify the shift supervisor if pressure stays below the low limit",
    ]
    assert [a.step for a in actions] == [1, 2, 3]
    assert all("strainer" not in (a.action + a.rationale).lower() for a in actions)


def test_named_rules_exist_and_unknown_gets_generic_two_steps() -> None:
    for name in ("Motor Current High", "Discharge Pressure High", "Motor Trip",
                 "Bearing Temperature High", "Level High"):  # fmt: skip
        assert name in RULES and len(actions_for(name)) >= 2
    assert len(actions_for("Communication Loss")) == 2

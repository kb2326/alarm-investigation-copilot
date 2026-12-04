"""Rule-based operator actions for POST /recommendations/operator-actions.

These are the API's own alarm-response rules. They are deliberately generic: the
Discharge Pressure Low rule never mentions the suction strainer, so the copilot has to
find that in the maintenance manual (FLOW-05: compare API advice with documents).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    step: int
    action: str
    rationale: str


_Rule = tuple[tuple[str, str], ...]

RULES: dict[str, _Rule] = {
    "Discharge Pressure Low": (
        ("Acknowledge the alarm", "Confirms an operator has seen it"),
        (
            "Monitor discharge pressure trend for 30 minutes",
            "Separates a transient dip from a sustained loss",
        ),
        (
            "Notify the shift supervisor if pressure stays below the low limit",
            "Sustained low pressure can starve the boiler feed",
        ),
    ),
    "Motor Current High": (
        ("Acknowledge the alarm", "Confirms an operator has seen it"),
        ("Check motor load and reduce it if the process allows", "Overcurrent heats the windings"),
        (
            "Prepare to start the standby unit if current keeps rising",
            "Keeps the duty available if the motor trips",
        ),
    ),
    "Discharge Pressure High": (
        ("Acknowledge the alarm", "Confirms an operator has seen it"),
        ("Verify the downstream valve line-up", "A closed valve is the most common cause"),
        (
            "Reduce compressor load if pressure keeps rising",
            "Keeps pressure below the relief setting",
        ),
    ),
    "Motor Trip": (
        ("Acknowledge the alarm and make the area safe", "A trip is a protective action"),
        (
            "Do not restart until the trip cause is identified",
            "Restarting into a fault can damage the motor",
        ),
        (
            "Inform the shift supervisor and electrical maintenance",
            "Trips need a qualified inspection",
        ),
    ),
    "Bearing Temperature High": (
        ("Acknowledge the alarm", "Confirms an operator has seen it"),
        (
            "Check lubrication and cooling for the bearing",
            "Most high bearing temperatures are lubrication related",
        ),
        ("Arrange a controlled shutdown if temperature keeps rising", "Avoids bearing seizure"),
    ),
    "Level High": (
        ("Acknowledge the alarm", "Confirms an operator has seen it"),
        ("Reduce inflow or increase outflow", "Prevents overfilling"),
        ("Verify the level reading against a second instrument", "Rules out a faulty transmitter"),
    ),
}

_GENERIC: _Rule = (
    ("Acknowledge the alarm", "Confirms an operator has seen it"),
    (
        "Check the process value and consult the operating procedure",
        "No specific rule exists for this alarm",
    ),
)


def actions_for(alarm_name: str) -> list[Action]:
    rule = RULES.get(alarm_name, _GENERIC)
    return [Action(i + 1, action, why) for i, (action, why) in enumerate(rule)]

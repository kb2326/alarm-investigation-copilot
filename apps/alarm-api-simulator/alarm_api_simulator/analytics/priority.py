"""Priority score for POST /alarms/priority-score and AlarmOut.priority."""

from dataclasses import dataclass

from ..data.catalog import Asset
from ..data.generator import Alarm

SEVERITY_VALUE = {"critical": 1.0, "high": 0.7, "medium": 0.4}
CRITICALITY_VALUE = {"high": 1.0, "medium": 0.6, "low": 0.3}
RECURRENCE_SATURATION = 5


@dataclass(frozen=True)
class Factor:
    name: str
    weight: float
    value: float


def band(score: int) -> int:
    """P1 >= 75, P2 >= 50, P3 >= 25, otherwise P4."""
    return 1 if score >= 75 else 2 if score >= 50 else 3 if score >= 25 else 4


def score_priority(
    alarm: Alarm, asset: Asset | None, recent_count_24h: int
) -> tuple[int, int, list[Factor]]:
    """recent_count_24h: alarms on the same asset that started in the 24 h before this one."""
    factors = [
        Factor("severity", 0.4, SEVERITY_VALUE[alarm.severity]),
        Factor("asset_criticality", 0.3, CRITICALITY_VALUE[asset.criticality] if asset else 0.6),
        Factor("active", 0.2, 1.0 if alarm.status == "active" else 0.0),
        Factor("recurrence_24h", 0.1, min(recent_count_24h / RECURRENCE_SATURATION, 1.0)),
    ]
    score = round(100 * sum(f.weight * f.value for f in factors))
    return score, band(score), factors

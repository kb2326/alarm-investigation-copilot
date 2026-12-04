"""Helpers shared by the alarm routes."""

from dataclasses import asdict

from fastapi import Request

from ..analytics.priority import Factor, score_priority
from ..data.catalog import ASSETS
from ..data.generator import Alarm
from ..data.store import AlarmStore
from ..errors import ApiError
from ..models import AlarmOut


def get_store(request: Request) -> AlarmStore:
    store: AlarmStore = request.app.state.store
    return store


def get_alarm_or_404(store: AlarmStore, alarm_id: str) -> Alarm:
    alarm = store.get(alarm_id)
    if alarm is None:
        raise ApiError(404, "not_found", f"No alarm with id {alarm_id!r}")
    return alarm


def alarm_score(store: AlarmStore, alarm: Alarm) -> tuple[int, int, list[Factor]]:
    return score_priority(alarm, ASSETS.get(alarm.asset_id), store.recent_count_on_asset(alarm))


def to_out(store: AlarmStore, alarm: Alarm) -> AlarmOut:
    fields = asdict(alarm)
    fields.pop("description")
    fields.pop("setpoint")
    return AlarmOut(**fields, priority=alarm_score(store, alarm)[1])

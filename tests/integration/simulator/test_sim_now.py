from datetime import UTC, datetime

from alarm_api_simulator.app import create_app
from alarm_api_simulator.data.store import AlarmFilter
from alarm_api_simulator.settings import Settings
from fastapi.testclient import TestClient


def test_naive_sim_now_is_read_as_utc() -> None:
    naive = Settings(sim_now=datetime(2026, 12, 4, 8, 0))
    assert naive.sim_now == datetime(2026, 12, 4, 8, 0, tzinfo=UTC)
    app = create_app(naive)
    aware = create_app(Settings(sim_now=datetime(2026, 12, 4, 8, 0, tzinfo=UTC)))
    assert app.state.now == aware.state.now
    assert app.state.store.query(AlarmFilter()) == aware.state.store.query(AlarmFilter())


def test_rationalization_works_with_naive_sim_now() -> None:
    app = create_app(Settings(sim_now=datetime(2026, 12, 4, 8, 0)))
    with TestClient(app) as c:
        body = {"unit": "Unit 4", "recurrence_threshold": 8, "stale_minutes_threshold": 180,
                "time_range": {"start_time": "2026-09-01T00:00:00Z",
                               "end_time": "2026-12-04T08:00:00Z"}}  # fmt: skip
        r = c.post("/alarms/rationalization-candidates", json=body,
                   headers={"Authorization": "Bearer demo-token"})  # fmt: skip
        assert r.status_code == 200

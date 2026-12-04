import builtins
from typing import Any

import pytest
from fastapi.testclient import TestClient

FILTERS = {
    "unit": "Unit 3",
    "start_time": "2026-05-01T00:00:00Z",
    "end_time": "2026-07-01T00:00:00Z",
}


def _gen(client: TestClient, auth: dict[str, str]) -> Any:
    r = client.post(
        "/calculation-code/generate",
        json={"calculation_type": "critical_alarm_density", "filters": FILTERS},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_generate_is_deterministic_and_execute_roundtrips(
    client: TestClient, auth: dict[str, str]
) -> None:
    g1, g2 = _gen(client, auth), _gen(client, auth)
    assert g1["calculation_id"] == g2["calculation_id"]
    assert set(g1) == {"calculation_id", "calculation_type", "language", "code", "filters"}
    assert g1["language"] == "python" and "def " in g1["code"]
    r = client.post(
        "/calculation-code/execute",
        json={"calculation_id": g1["calculation_id"], "filters": FILTERS},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["calculation_type"] == "critical_alarm_density"
    assert body["result"]["value"] > 0 and body["computed_at"].endswith("Z")
    assert set(body["result"]) == {"value", "unit", "details"}


def test_execute_uses_stored_filters_when_omitted(client: TestClient, auth: dict[str, str]) -> None:
    calc_id = _gen(client, auth)["calculation_id"]
    r = client.post("/calculation-code/execute", json={"calculation_id": calc_id}, headers=auth)
    assert r.status_code == 200 and r.json()["result"]["value"] > 0


def test_execute_unknown_id_404(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post(
        "/calculation-code/execute",
        json={"calculation_id": "calc-000000000000", "filters": FILTERS},
        headers=auth,
    )
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_unknown_calculation_type_is_422(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post(
        "/calculation-code/generate",
        json={"calculation_type": "rm_rf", "filters": FILTERS},
        headers=auth,
    )
    assert r.status_code == 422


def test_code_is_never_executed(
    client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calc_id = _gen(client, auth)["calculation_id"]

    def boom(*_: object, **__: object) -> None:
        raise AssertionError("generated code must never be executed")

    monkeypatch.setattr(builtins, "exec", boom)
    monkeypatch.setattr(builtins, "eval", boom)
    r = client.post(
        "/calculation-code/execute",
        json={"calculation_id": calc_id, "filters": FILTERS},
        headers=auth,
    )
    assert r.status_code == 200


def test_kpi_definitions_lists_five(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/analytics/kpi-definitions", headers=auth)
    assert r.status_code == 200
    kpis = r.json()["kpis"]
    assert {k["name"] for k in kpis} == {
        "alarm_count", "recurring_rate", "avg_ack_delay", "critical_count",
        "suppression_candidate_rate",
    }  # fmt: skip
    assert all(set(k) == {"name", "definition", "formula", "unit"} for k in kpis)

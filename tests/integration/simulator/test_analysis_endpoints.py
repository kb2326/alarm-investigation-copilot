from datetime import datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import FIXED_NOW


def iso(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


LAST_90 = {"start_time": iso(FIXED_NOW - timedelta(days=90)), "end_time": iso(FIXED_NOW)}


def _post(client: TestClient, auth: dict[str, str], path: str, body: dict[str, Any]) -> Any:
    r = client.post(path, json=body, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def test_bfp101_correlation_finds_strainer_and_deaerator(
    client: TestClient, auth: dict[str, str]
) -> None:
    body = {
        "asset_ids": ["BFP-101"], "time_range": LAST_90, "correlation_method": "cooccurrence",
        "lag_window_minutes": 15, "severity_threshold": "high", "min_support": 3,
    }  # fmt: skip
    res = _post(client, auth, "/alarms/correlation", body)
    assert res["method"] == "cooccurrence" and res["lag_window_minutes"] == 15
    pairs = res["pairs"]
    b = {(p["alarm_a"]["alarm_name"], p["alarm_b"]["asset_id"], p["alarm_b"]["alarm_name"])
         for p in pairs}  # fmt: skip
    assert ("Discharge Pressure Low", "BFP-101", "Suction Strainer DP High") in b
    assert ("Discharge Pressure Low", "DA-101", "Level Low") in b
    strainer = next(p for p in pairs if p["alarm_b"]["alarm_name"] == "Suction Strainer DP High")
    assert strainer["median_lag_minutes"] < 0 and strainer["confidence"] >= 0.8
    assert set(strainer) == {"alarm_a", "alarm_b", "support", "confidence", "lift",
                             "median_lag_minutes"}  # fmt: skip


def test_correlation_postman_body_defaults(client: TestClient, auth: dict[str, str]) -> None:
    body = {
        "asset_ids": ["C-201", "C-202", "C-203"],
        "time_range": {"start_time": "2026-05-01T00:00:00Z", "end_time": "2026-07-01T00:00:00Z"},
        "severity_threshold": "high", "correlation_method": "cooccurrence", "min_support": 1,
    }  # fmt: skip
    res = _post(client, auth, "/alarms/correlation", body)
    assert res["lag_window_minutes"] == 15
    names = {p["alarm_b"]["alarm_name"] for p in res["pairs"]}
    assert "Anti-Surge Valve Position Deviation" in names
    assert len(res["pairs"]) <= 20


def test_correlation_requires_asset_ids(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post("/alarms/correlation", json={"time_range": LAST_90}, headers=auth)
    assert r.status_code == 422
    r = client.post("/alarms/correlation", json={"asset_ids": [], "time_range": LAST_90},
                    headers=auth)  # fmt: skip
    assert r.status_code == 422


def test_summary_group_by_alarm_name_kpis(client: TestClient, auth: dict[str, str]) -> None:
    body = {
        "asset_ids": ["BFP-101"], "time_range": LAST_90, "severity": ["high", "critical"],
        "group_by": ["alarm_name"], "kpis": ["alarm_count", "recurring_rate", "avg_ack_delay"],
    }  # fmt: skip
    res = _post(client, auth, "/alarms/summary", body)
    assert set(res) == {"time_range", "group_by", "groups", "totals"}
    assert res["time_range"] == LAST_90 and res["group_by"] == ["alarm_name"]
    g = res["groups"]
    assert g[0]["key"] == {"alarm_name": "Discharge Pressure Low"}
    assert set(g[0]["kpis"]) == {"alarm_count", "recurring_rate", "avg_ack_delay"}
    assert g[0]["kpis"]["alarm_count"] >= 21 and 0 < g[0]["kpis"]["recurring_rate"] <= 1
    assert res["totals"]["alarm_count"] == sum(x["kpis"]["alarm_count"] for x in g)


def test_summary_postman_group_by_asset_name_severity(
    client: TestClient, auth: dict[str, str]
) -> None:
    body = {
        "unit": "Unit 2",
        "time_range": {"start_time": "2026-05-01T00:00:00Z", "end_time": "2026-07-01T00:00:00Z"},
        "group_by": ["asset_id", "asset_name", "severity"], "kpis": ["alarm_count"],
    }  # fmt: skip
    g = _post(client, auth, "/alarms/summary", body)["groups"]
    assert g and set(g[0]["key"]) == {"asset_id", "asset_name", "severity"}
    counts = [x["kpis"]["alarm_count"] for x in g]
    assert counts == sorted(counts, reverse=True)


def test_summary_no_group_returns_single_total(client: TestClient, auth: dict[str, str]) -> None:
    res = _post(client, auth, "/alarms/summary", {"time_range": LAST_90})
    assert res["group_by"] == [] and len(res["groups"]) == 1
    assert res["groups"][0]["key"] == {} and set(res["totals"]) == {"alarm_count"}


def test_summary_unknown_kpi_is_422(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post("/alarms/summary", json={"time_range": LAST_90, "kpis": ["mtbf"]},
                    headers=auth)  # fmt: skip
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_summary_reversed_time_range_is_422(client: TestClient, auth: dict[str, str]) -> None:
    bad = {"start_time": LAST_90["end_time"], "end_time": LAST_90["start_time"]}
    r = client.post("/alarms/summary", json={"time_range": bad}, headers=auth)
    assert r.status_code == 422


def test_trends_daily_has_every_bucket(client: TestClient, auth: dict[str, str]) -> None:
    day0 = FIXED_NOW.replace(hour=0)
    body = {
        "asset_ids": ["BFP-101"],
        "time_range": {"start_time": iso(day0 - timedelta(days=7)), "end_time": iso(day0)},
        "bucket": "daily", "metrics": ["alarm_count", "avg_ack_delay"],
    }  # fmt: skip
    res = _post(client, auth, "/alarms/trends", body)
    assert res["bucket"] == "daily"
    assert [s["metric"] for s in res["series"]] == ["alarm_count", "avg_ack_delay"]
    for s in res["series"]:
        assert len(s["points"]) == 7 and all(p["t"].endswith("Z") for p in s["points"])


def test_analysis_requires_auth(client: TestClient) -> None:
    assert client.post("/alarms/summary", json={"time_range": LAST_90}).status_code == 401

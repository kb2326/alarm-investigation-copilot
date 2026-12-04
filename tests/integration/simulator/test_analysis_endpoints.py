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


ROLLING = {"start_time": iso(FIXED_NOW - timedelta(days=120)), "end_time": iso(FIXED_NOW)}


def test_unit2_flood_window_found(client: TestClient, auth: dict[str, str]) -> None:
    body = {"unit": "Unit 2", "time_range": ROLLING, "threshold_count": 10,
            "rolling_window_minutes": 10}  # fmt: skip
    res = _post(client, auth, "/alarms/flood-analysis", body)
    assert res["unit"] == "Unit 2" and res["threshold_count"] == 10
    wins = res["flood_windows"]
    assert wins and max(w["alarm_count"] for w in wins) >= 10
    assert set(wins[0]) == {"start", "end", "alarm_count", "top_alarms"}
    assert set(wins[0]["top_alarms"][0]) == {"alarm_name", "count"}


def test_chattering_ct401(client: TestClient, auth: dict[str, str]) -> None:
    body = {"unit": "Unit 4", "time_range": ROLLING, "recurrence_threshold": 8}
    cands = _post(client, auth, "/alarms/rationalization-candidates", body)["candidates"]
    assert any(c["asset_id"] == "CT-401" and c["alarm_name"] == "Fan Vibration High"
               and c["reason"] == "chattering" for c in cands)  # fmt: skip


def test_stale_tk401(client: TestClient, auth: dict[str, str]) -> None:
    body = {"unit": "Unit 4", "time_range": ROLLING, "recurrence_threshold": 50,
            "stale_minutes_threshold": 180}  # fmt: skip
    cands = _post(client, auth, "/alarms/rationalization-candidates", body)["candidates"]
    stale = [c for c in cands if c["reason"] == "stale"]
    assert any(c["asset_id"] == "TK-401" and c["alarm_name"] == "Level High"
               and c["stale_minutes"] >= 180 for c in stale)  # fmt: skip


def test_eastrefinery_top_priority_is_bfp102_motor_current(
    client: TestClient, auth: dict[str, str]
) -> None:
    params = {"site": "EastRefinery", "status": "active", "page_size": 50}
    active = client.get("/alarms", params=params, headers=auth).json()["data"]
    scored = [a | _post(client, auth, "/alarms/priority-score", {"alarm_id": a["alarm_id"]})
              for a in active]  # fmt: skip
    scored.sort(key=lambda s: -s["score"])
    top = scored[0]
    assert (top["asset_id"], top["alarm_name"]) == ("BFP-102", "Motor Current High")
    assert top["score"] > scored[1]["score"] and top["priority"] == "P1"


def test_priority_score_shape_and_list_priority_matches(
    client: TestClient, auth: dict[str, str]
) -> None:
    a = client.get("/alarms", params={"asset_id": "BFP-102", "status": "active"},
                   headers=auth).json()["data"][0]  # fmt: skip
    res = _post(client, auth, "/alarms/priority-score", {"alarm_id": a["alarm_id"]})
    assert set(res) == {"alarm_id", "score", "priority", "factors"}
    assert [f["name"] for f in res["factors"]] == [
        "severity",
        "asset_criticality",
        "active",
        "recurrence_24h",
    ]
    assert res["priority"] == f"P{a['priority']}"


def test_bfp101_recommendations_omit_strainer(client: TestClient, auth: dict[str, str]) -> None:
    dpl = client.get("/alarms", params={"asset_id": "BFP-101", "status": "active"},
                     headers=auth).json()["data"]  # fmt: skip
    alarm = next(a for a in dpl if a["alarm_name"] == "Discharge Pressure Low")
    res = _post(client, auth, "/recommendations/operator-actions", {"alarm_id": alarm["alarm_id"]})
    assert res["alarm_name"] == "Discharge Pressure Low" and len(res["actions"]) == 3
    assert all(a["source"] == "alarm_response_rules" for a in res["actions"])
    assert "strainer" not in str(res).lower()


def test_recommendation_includes_optional_blocks_only_when_asked(
    client: TestClient, auth: dict[str, str]
) -> None:
    a = client.get("/alarms", params={"asset_id": "BFP-101", "page_size": 1},
                   headers=auth).json()["data"][0]  # fmt: skip
    plain = _post(client, auth, "/recommendations/operator-actions", {"alarm_id": a["alarm_id"]})
    assert plain["related_context"] is None and plain["asset_context"] is None
    assert plain["historical_pattern"] is None
    full = _post(client, auth, "/recommendations/operator-actions", {
        "alarm_id": a["alarm_id"], "include_related": True, "include_asset_context": True,
        "include_historical_pattern": True,
    })  # fmt: skip
    assert isinstance(full["related_context"]["related_alarm_ids"], list)
    assert full["asset_context"]["asset_id"] == "BFP-101"
    hist = full["historical_pattern"]
    assert set(hist) == {"occurrences_30d", "last_occurrence", "recurring"}
    assert hist["occurrences_30d"] >= 1


def test_unknown_alarm_404(client: TestClient, auth: dict[str, str]) -> None:
    for path in ("/alarms/priority-score", "/recommendations/operator-actions"):
        r = client.post(path, json={"alarm_id": "ALM-999999"}, headers=auth)
        assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_trends_bucket_cap_is_422(client: TestClient, auth: dict[str, str]) -> None:
    body = {"time_range": ROLLING, "bucket": "hourly", "metrics": ["alarm_count"]}  # 2880 buckets
    r = client.post("/alarms/trends", json=body, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_trends_duplicate_metrics_collapse(client: TestClient, auth: dict[str, str]) -> None:
    body = {"time_range": ROLLING, "bucket": "daily", "metrics": ["alarm_count", "alarm_count"]}
    assert len(_post(client, auth, "/alarms/trends", body)["series"]) == 1

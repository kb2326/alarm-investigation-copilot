from typing import Any

from fastapi.testclient import TestClient

ALARM_FIELDS = {
    "alarm_id",
    "asset_id",
    "alarm_name",
    "alarm_type",
    "severity",
    "status",
    "start_time",
    "end_time",
    "ack_time",
    "value",
    "limit",
    "unit_of_measure",
    "site",
    "unit",
    "priority",
}


def _get(client: TestClient, auth: dict[str, str], **params: Any) -> Any:
    r = client.get("/alarms", params=params, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def test_postman_get_alarms_shape(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(
        client, auth, asset_id="BFP-101", page=1, page_size=50, sort_by="start_time",
        sort_order="desc",
    )  # fmt: skip
    assert body["data"][0]["alarm_id"].startswith("ALM-")
    assert set(body["data"][0]) == ALARM_FIELDS
    assert body["pagination"]["page"] == 1 and body["pagination"]["total_items"] >= 50
    assert body["pagination"]["total_pages"] >= 1
    times = [a["start_time"] for a in body["data"]]
    assert times == sorted(times, reverse=True)
    assert all(t.endswith("Z") for t in times)


def test_filters_site_status(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(client, auth, site="EastRefinery", status="active", page_size=50)
    rows = body["data"]
    assert len(rows) >= 3
    assert all(a["site"] == "EastRefinery" and a["status"] == "active" for a in rows)


def test_severity_comma_list(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(client, auth, asset_id="BFP-101", severity="high,critical", page_size=200)
    severities = {a["severity"] for a in body["data"]}
    assert severities == {"high", "critical"}


def test_alarm_type_comma_list(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(client, auth, alarm_type="safety", page_size=200)
    assert body["data"] and {a["alarm_type"] for a in body["data"]} == {"safety"}


def test_unit_and_window_filter(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(
        client, auth, unit="Unit 2", start_time="2026-05-01T00:00:00Z",
        end_time="2026-07-01T00:00:00Z", page=1, page_size=200,
    )  # fmt: skip
    rows = body["data"]
    assert rows and len(rows) <= 200
    assert all(a["unit"] == "Unit 2" for a in rows)
    assert all("2026-05-01T00:00:00Z" <= a["start_time"] < "2026-07-01T00:00:00Z" for a in rows)


def test_sort_by_severity_asc(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(client, auth, asset_id="BFP-101", sort_by="severity", sort_order="asc",
                page_size=200)  # fmt: skip
    rank = {"medium": 0, "high": 1, "critical": 2}
    ranks = [rank[a["severity"]] for a in body["data"]]
    assert ranks == sorted(ranks)


def test_priority_stub_follows_severity(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(client, auth, asset_id="BFP-102", status="active", page_size=20)
    assert body["data"] and all(a["priority"] == 1 for a in body["data"])  # both critical


def test_page_past_end_is_empty(client: TestClient, auth: dict[str, str]) -> None:
    body = _get(client, auth, asset_id="BFP-101", page=999)
    assert body["data"] == []
    assert body["pagination"]["page"] == 999 and body["pagination"]["total_items"] > 0


def test_page_size_over_200_is_422(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/alarms", params={"page_size": 201}, headers=auth)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_bad_sort_by_is_422(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/alarms", params={"sort_by": "colour"}, headers=auth)
    assert r.status_code == 422


def test_start_after_end_is_422(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get(
        "/alarms",
        params={"start_time": "2026-07-01T00:00:00Z", "end_time": "2026-05-01T00:00:00Z"},
        headers=auth,
    )
    assert r.status_code == 422


def test_alarms_require_auth(client: TestClient) -> None:
    assert client.get("/alarms").status_code == 401


def test_alarm_detail_and_404(client: TestClient, auth: dict[str, str]) -> None:
    first = _get(client, auth, asset_id="BFP-101", page_size=1)["data"][0]
    r = client.get(f"/alarms/{first['alarm_id']}", headers=auth)
    assert r.status_code == 200
    detail = r.json()
    assert set(detail) == ALARM_FIELDS | {"description", "setpoint", "related_alarm_ids"}
    assert detail["alarm_id"] == first["alarm_id"]
    assert isinstance(detail["related_alarm_ids"], list)
    missing = client.get("/alarms/ALM-999999", headers=auth)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_invalid_severity_or_status_is_422(client: TestClient, auth: dict[str, str]) -> None:
    for params in ({"severity": "bogus"}, {"severity": "high,urgent"}, {"status": "Active"},
                   {"alarm_type": "electrical"}):  # fmt: skip
        r = client.get("/alarms", params=params, headers=auth)
        assert r.status_code == 422, params
        assert r.json()["error"]["code"] == "validation_error"

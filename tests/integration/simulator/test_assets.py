from fastapi.testclient import TestClient


def _ids(r_json: dict[str, list[dict[str, str]]]) -> list[str]:
    return [a["asset_id"] for a in r_json["results"]]


def test_search_exact_name_ranks_first(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get(
        "/assets/search", params={"query": "Boiler Feed Pump 101", "limit": 10}, headers=auth
    )
    assert r.status_code == 200
    first = r.json()["results"][0]
    assert first["asset_id"] == "BFP-101"
    assert first["match_score"] == 1.0
    assert set(first) == {
        "asset_id",
        "name",
        "asset_type",
        "site",
        "unit",
        "criticality",
        "match_score",
    }


def test_search_compressor_returns_three(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/assets/search", params={"query": "compressor", "limit": 5}, headers=auth)
    assert _ids(r.json()) == ["C-201", "C-202", "C-203"]


def test_search_motor_unit5(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get(
        "/assets/search", params={"query": "motor", "unit": "Unit 5", "limit": 5}, headers=auth
    )
    assert _ids(r.json()) == ["M-501", "M-502"]


def test_search_no_match_is_empty_list(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/assets/search", params={"query": "zzz"}, headers=auth)
    assert r.status_code == 200 and r.json() == {"results": []}


def test_search_limit_over_50_is_422(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/assets/search", params={"query": "pump", "limit": 51}, headers=auth)
    assert r.status_code == 422


def test_search_needs_auth(client: TestClient) -> None:
    assert client.get("/assets/search", params={"query": "pump"}).status_code == 401


def test_metadata_has_related_assets(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/assets/BFP-101/metadata", headers=auth).json()
    assert {"asset_id": "DA-101", "name": "Deaerator 101", "relation": "suction source"} in body[
        "related_assets"
    ]
    assert any("strainer" in m["description"].lower() for m in body["maintenance_history"])
    assert body["install_date"].count("-") == 2


def test_metadata_unknown_is_404(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/assets/NOPE-1/metadata", headers=auth)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"

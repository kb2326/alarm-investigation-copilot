import re
from collections.abc import Iterator

import pytest
from alarm_api_simulator.app import create_app
from alarm_api_simulator.settings import Settings
from fastapi.testclient import TestClient

from tests.conftest import FIXED_NOW


def _client(**kw: object) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(sim_now=FIXED_NOW, debug_routes=True, **kw))) as c:
        yield c


@pytest.fixture
def client_dbg() -> Iterator[TestClient]:
    yield from _client()


@pytest.fixture
def client_dbg_faults() -> Iterator[TestClient]:
    yield from _client(faults="probe:500")


def test_missing_token_gives_401_envelope(client_dbg: TestClient) -> None:
    r = client_dbg.get("/_probe", headers={"trace_id": "t-1"})
    assert r.status_code == 401
    assert r.json()["error"] == {
        "code": "unauthorized",
        "message": "Missing or invalid bearer token",
        "trace_id": "t-1",
        "details": None,
    }


def test_wrong_token_gives_401(client_dbg: TestClient) -> None:
    r = client_dbg.get("/_probe", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


def test_trace_headers_echoed(client_dbg: TestClient, auth: dict[str, str]) -> None:
    h = {**auth, "trace_id": "t-2", "x-client-id": "c", "x-metadata-tag": "m"}
    r = client_dbg.get("/_probe", headers=h)
    assert r.status_code == 200
    assert (r.headers["trace_id"], r.headers["x-client-id"], r.headers["x-metadata-tag"]) == (
        "t-2",
        "c",
        "m",
    )


def test_trace_id_generated_when_missing(client_dbg: TestClient, auth: dict[str, str]) -> None:
    trace_id = client_dbg.get("/_probe", headers=auth).headers["trace_id"]
    assert re.fullmatch(r"[0-9a-f]{32}", trace_id)


def test_trace_id_echoed_on_error(client_dbg: TestClient) -> None:
    r = client_dbg.get("/_probe", headers={"trace_id": "t-3"})
    assert r.headers["trace_id"] == "t-3"


def test_injected_500_uses_envelope(client_dbg_faults: TestClient, auth: dict[str, str]) -> None:
    r = client_dbg_faults.get("/_probe", headers=auth)
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert r.json()["error"]["message"] == "Injected fault for 'probe'"


def test_validation_error_uses_envelope(client_dbg: TestClient, auth: dict[str, str]) -> None:
    r = client_dbg.post(
        "/_probe/range",
        json={
            "time_range": {"start_time": "2026-05-02T00:00:00Z", "end_time": "2026-05-01T00:00:00Z"}
        },
        headers=auth,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert r.json()["error"]["details"]["errors"]


def test_unknown_route_404_envelope(client_dbg: TestClient, auth: dict[str, str]) -> None:
    r = client_dbg.get("/nope", headers=auth)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_non_ascii_bearer_token_is_401_not_500(client: TestClient) -> None:
    # Raw latin-1 bytes: the client won't encode a non-ASCII str header for us.
    r = client.get("/alarms", headers={b"Authorization": b"Bearer \xe9"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_injected_429_sends_retry_after() -> None:
    for c in _client(faults="probe:429"):
        r = c.get("/_probe", headers={"Authorization": "Bearer demo-token"})
        assert r.status_code == 429 and r.headers["retry-after"] == "1"
        assert r.json()["error"]["code"] == "rate_limited"

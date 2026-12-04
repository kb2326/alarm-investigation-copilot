import json
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any

import httpx2
import pytest
from alarm_mcp.upstream import AlarmApiClient, UpstreamError
from pydantic import SecretStr

TRACE = {"trace_id": "t-1", "x-client-id": "backend", "x-metadata-tag": "c-1:list_alarms"}
Step = httpx2.Response | Exception


class Script:
    """A MockTransport handler that replays responses in order and records requests."""

    def __init__(self, steps: Iterable[Step]) -> None:
        self.steps = list(steps)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def ok(body: Any = None, **headers: str) -> httpx2.Response:
    return httpx2.Response(200, json=body if body is not None else {"ok": True}, headers=headers)


def err(status: int, message: str = "boom", details: Any = None, **headers: str) -> httpx2.Response:
    body = {"error": {"code": "x", "message": message, "trace_id": "u", "details": details}}
    return httpx2.Response(status, json=body, headers=headers)


def make(script: Script, sleeps: list[float], attempts: int = 3) -> AlarmApiClient:
    async def sleep(s: float) -> None:
        sleeps.append(s)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(script), base_url="http://api")
    rand: Callable[[], float] = lambda: 0.5  # jitter factor 0.8 + 0.4 * 0.5 = 1.0  # noqa: E731
    return AlarmApiClient("http://api", SecretStr("demo-token"), timeout_s=1, max_attempts=attempts,
                          http_client=http, sleep=sleep, rand=rand)  # fmt: skip


async def test_success_first_try_record() -> None:
    sleeps: list[float] = []
    api = make(Script([ok({"data": [1]}, **{"x-extra": "v"})]), sleeps)
    res = await api.request("GET", "/alarms", params={"asset_id": "BFP-101"}, headers=TRACE)
    assert res.status == 200 and res.body == {"data": [1]}
    rec = res.record
    assert (rec.method, rec.path, rec.status, rec.attempts) == ("GET", "/alarms", 200, 1)
    assert rec.query == {"asset_id": "BFP-101"} and rec.body is None and sleeps == []
    assert rec.response_headers["x-extra"] == "v"
    assert (
        "demo-token" not in rec.model_dump_json()
        and "authorization" not in rec.model_dump_json().lower()
    )


async def test_bearer_and_trace_headers_sent() -> None:
    script = Script([ok()])
    await make(script, []).request("POST", "/alarms/summary", json={"a": 1}, headers=TRACE)
    req = script.requests[0]
    assert req.headers["authorization"] == "Bearer demo-token"
    assert {k: req.headers[k] for k in TRACE} == TRACE
    assert json.loads(req.content) == {"a": 1}


async def test_retries_5xx_then_succeeds() -> None:
    sleeps: list[float] = []
    res = await make(Script([err(503), ok()]), sleeps).request("GET", "/x", headers=TRACE)
    assert res.record.attempts == 2 and res.status == 200 and sleeps == [0.5]


async def test_retry_after_is_honoured_and_capped() -> None:
    sleeps: list[float] = []
    script = Script([err(429, **{"Retry-After": "3"}), err(429, **{"Retry-After": "60"}), ok()])
    await make(script, sleeps).request("GET", "/x", headers=TRACE)
    assert sleeps == [3.0, 10.0]


async def test_exhausted_is_unavailable() -> None:
    sleeps: list[float] = []
    with pytest.raises(UpstreamError) as e:
        await make(Script([err(500), err(500), err(500)]), sleeps).request(
            "GET", "/x", headers=TRACE
        )
    assert (e.value.kind, e.value.status, e.value.attempts) == ("unavailable", 500, 3)
    assert sleeps == [0.5, 1.0] and e.value.record.attempts == 3


async def test_timeout_is_retried_then_unavailable() -> None:
    sleeps: list[float] = []
    timeouts = [httpx2.ReadTimeout("slow") for _ in range(3)]
    with pytest.raises(UpstreamError) as e:
        await make(Script(timeouts), sleeps).request("GET", "/x", headers=TRACE)
    assert (e.value.kind, e.value.status, e.value.attempts) == ("unavailable", None, 3)
    assert e.value.record.status is None


async def test_connection_error_is_unavailable() -> None:
    with pytest.raises(UpstreamError) as e:
        await make(Script([httpx2.ConnectError("down")] * 3), []).request(
            "GET", "/x", headers=TRACE
        )
    assert e.value.kind == "unavailable"


@pytest.mark.parametrize(("status", "kind"), [(400, "invalid"), (422, "invalid"), (401, "auth"),
                                               (403, "auth"), (404, "not_found")])  # fmt: skip
async def test_4xx_not_retried(status: int, kind: str) -> None:
    sleeps: list[float] = []
    script = Script([err(status, "bad thing")])
    with pytest.raises(UpstreamError) as e:
        await make(script, sleeps).request("GET", "/x", headers=TRACE)
    assert (e.value.kind, e.value.status, e.value.attempts) == (kind, status, 1)
    assert len(script.requests) == 1 and sleeps == [] and "bad thing" in e.value.detail


async def test_validation_details_summarised_in_detail() -> None:
    details = {"errors": [{"loc": ["body", "kpis", 0], "msg": "Input should be 'alarm_count'"}]}
    with pytest.raises(UpstreamError) as e:
        await make(Script([err(422, "Invalid request", details)]), []).request(
            "GET", "/x", headers=TRACE
        )
    assert "kpis.0" in e.value.detail and "Input should be" in e.value.detail


async def test_non_json_body_is_bad_response() -> None:
    script = Script([httpx2.Response(200, text="<html>oops</html>")])
    with pytest.raises(UpstreamError) as e:
        await make(script, []).request("GET", "/x", headers=TRACE)
    assert e.value.kind == "bad_response"


async def test_naive_datetime_and_list_params_serialised() -> None:
    script = Script([ok()])
    params = {"start_time": datetime(2026, 9, 5, 8, 0), "severity": ["high", "critical"], "x": None}
    res = await make(script, []).request("GET", "/alarms", params=params, headers=TRACE)
    q = dict(script.requests[0].url.params)
    assert q == {"start_time": "2026-09-05T08:00:00Z", "severity": "high,critical"}
    assert res.record.query == q

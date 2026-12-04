"""run_tool / run_tool_many through a real MCP server in memory, with a scripted upstream."""

import json
from datetime import datetime
from typing import Annotated, Any

import httpx2
import pytest
from alarm_mcp.pipeline import check_window, run_tool
from alarm_mcp.upstream import AlarmApiClient
from mcp import types
from mcp.client import Client
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import BaseModel, SecretStr
from structlog.testing import capture_logs

from ._http import Script, err, ok

EXPECTED = "ISO-8601 times with start_time before end_time"


class Out(BaseModel):
    value: int


def server_with(script: Script) -> MCPServer:
    async def no_sleep(_: float) -> None:
        return None

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(script), base_url="http://api")
    api = AlarmApiClient("http://api", SecretStr("sekret-api-token"), 1, 3, http_client=http,
                         sleep=no_sleep)  # fmt: skip
    mcp = MCPServer("t")

    @mcp.tool()
    async def probe(
        ctx: Context,
        alarm_id: str = "ALM-000001",
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> Annotated[types.CallToolResult, Out]:
        params: dict[str, Any] = {"alarm_id": alarm_id}
        if start_time and end_time:
            params["start_time"], params["end_time"] = check_window(start_time, end_time)
        return await run_tool(ctx, api, tool="probe", method="GET", path="/x", params=params,
                              out_model=Out, expected=EXPECTED,
                              not_found=("alarm", alarm_id, "list_alarms"))  # fmt: skip

    return mcp


async def call(script: Script, args: dict[str, Any] | None = None, meta: Any = None) -> Any:
    async with Client(server_with(script)) as c:
        return await c.call_tool("probe", args or {}, meta=meta)


def text(r: Any) -> str:
    return str(r.content[0].text)


async def test_ok_result_has_structured_text_and_upstream_meta() -> None:
    r = await call(Script([ok({"value": 7})]))
    assert not r.is_error and r.structured_content == {"value": 7}
    assert json.loads(text(r)) == {"value": 7}
    up = r.meta["upstream"]
    assert len(up) == 1 and up[0]["path"] == "/x" and up[0]["status"] == 200
    assert len(r.meta["trace_id"]) == 32


async def test_trace_from_call_meta_reaches_upstream_headers() -> None:
    script = Script([ok({"value": 1})])
    meta = {"trace_id": "abc-123", "conversation_id": "c-1", "client_id": "backend"}
    r = await call(script, meta=meta)
    h = script.requests[0].headers
    assert (h["trace_id"], h["x-client-id"], h["x-metadata-tag"]) == (
        "abc-123",
        "backend",
        "c-1:probe",
    )
    assert r.meta["trace_id"] == "abc-123"


async def test_upstream_401_is_config_error_not_retried() -> None:
    script = Script([err(401, "Missing or invalid bearer token")])
    r = await call(script)
    assert r.is_error and len(script.requests) == 1
    assert text(r) == ("Alarm API rejected the server's credentials "
                       "(configuration problem, not retryable)")  # fmt: skip
    assert "sekret-api-token" not in json.dumps(r.model_dump(mode="json"))


async def test_404_message_names_id_and_hint() -> None:
    r = await call(Script([err(404)]), {"alarm_id": "ALM-424242"})
    assert (
        r.is_error and text(r) == "No alarm with id ALM-424242. Use list_alarms to find valid ids"
    )
    assert r.meta["upstream"][0]["status"] == 404


async def test_422_message_has_detail_and_expected() -> None:
    r = await call(
        Script(
            [err(422, "Invalid request.", {"errors": [{"loc": ["query", "kpis"], "msg": "bad"}]})]
        )
    )
    assert r.is_error
    assert text(r) == f"Invalid request: Invalid request (kpis: bad). Expected: {EXPECTED}"


async def test_unavailable_message_has_attempts_and_last_status() -> None:
    r = await call(Script([err(503), err(503), err(503)]))
    assert r.is_error and text(r) == ("Alarm API unavailable after 3 attempts (last: HTTP 503). "
                                      "Try later or continue without this data")  # fmt: skip
    assert r.meta["upstream"][0]["attempts"] == 3


async def test_timeout_reported_as_timeout() -> None:
    r = await call(Script([httpx2.ReadTimeout("t")] * 3))
    assert "(last: timeout)" in text(r)


async def test_bad_shape_is_tool_error() -> None:
    r = await call(Script([ok({"value": "not-a-number"})]))
    assert r.is_error and text(r) == "Alarm API returned an unexpected response for probe"


async def test_reversed_window_is_tool_error_without_upstream_call() -> None:
    script = Script([])
    r = await call(
        script, {"start_time": "2026-12-01T00:00:00Z", "end_time": "2026-11-01T00:00:00Z"}
    )
    assert r.is_error and script.requests == []
    assert "Invalid request: start_time must be before end_time. Expected: ISO-8601" in text(r)


async def test_naive_time_is_sent_as_utc_z() -> None:
    script = Script([ok({"value": 1})])
    await call(script, {"start_time": "2026-09-05T08:00:00", "end_time": "2026-12-04T08:00:00"})
    q = dict(script.requests[0].url.params)
    assert (q["start_time"], q["end_time"]) == ("2026-09-05T08:00:00Z", "2026-12-04T08:00:00Z")


@pytest.mark.parametrize("ok_call", [True, False])
async def test_one_log_event_per_call(ok_call: bool) -> None:
    script = Script([ok({"value": 1})] if ok_call else [err(404)])
    with capture_logs() as logs:
        await call(script, meta={"trace_id": "log-1", "conversation_id": "c-2", "client_id": "b"})
    events = [e for e in logs if e["event"] == "tool_call"]
    assert len(events) == 1
    e = events[0]
    assert (e["tool"], e["trace_id"], e["conversation_id"], e["client_id"]) == (
        "probe",
        "log-1",
        "c-2",
        "b",
    )
    assert e["outcome"] == ("ok" if ok_call else "error")
    assert e["error_kind"] == (None if ok_call else "not_found")
    assert e["attempts"] == 1 and e["upstream_status"] == (200 if ok_call else 404)
    assert "sekret-api-token" not in str(logs) and "authorization" not in str(logs).lower()


async def test_unexpected_exception_becomes_internal_error_with_record() -> None:
    import alarm_mcp.pipeline as pl

    async def boom(call: Any) -> Any:
        await call("GET", "/x")
        raise RuntimeError("bug")

    script = Script([ok({"value": 1})])
    mcp = server_with(script)

    @mcp.tool()
    async def broken(ctx: Context) -> Annotated[types.CallToolResult, Out]:
        api = AlarmApiClient("http://api", SecretStr("s"), 1, 1,
                             http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(script),
                                                            base_url="http://api"))  # fmt: skip
        return await pl.run_tool_many(ctx, api, tool="broken", out_model=Out, expected="x",
                                      calls=boom)  # fmt: skip

    script.steps.append(ok({"value": 1}))
    with capture_logs() as logs:
        async with Client(mcp) as c:
            r = await c.call_tool("broken", {})
    assert r.is_error and r.content[0].text.startswith("Internal error in broken")
    assert r.meta["upstream"][0]["path"] == "/x"
    event = next(e for e in logs if e["event"] == "tool_call")
    assert (event["outcome"], event["error_kind"]) == ("error", "internal")


async def test_tool_deadline_bounds_total_time(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    import alarm_mcp.pipeline as pl

    monkeypatch.setattr(pl, "TOOL_DEADLINE_S", 0.2)

    async def slow(request: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(5)
        return ok({"value": 1})

    mcp = MCPServer("t")
    api = AlarmApiClient("http://api", SecretStr("s"), 10, 1,
                         http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(slow),
                                                        base_url="http://api"))  # fmt: skip

    @mcp.tool()
    async def sleepy(ctx: Context) -> Annotated[types.CallToolResult, Out]:
        return await run_tool(ctx, api, tool="sleepy", method="GET", path="/x", out_model=Out,
                              expected="x")  # fmt: skip

    started = asyncio.get_running_loop().time()
    async with Client(mcp) as c:
        r = await c.call_tool("sleepy", {})
    assert asyncio.get_running_loop().time() - started < 2
    assert r.is_error and r.content[0].text == (
        "Alarm API did not finish within 0.2 s for sleepy. Try later or continue without this data"
    )

"""Chat API over HTTP with fake tool sources and a scripted model."""

import json
from typing import Any

from copilot.api.app import create_app
from copilot.llm.scripted import ScriptedProvider, ScriptedTurn
from copilot.settings import BackendSettings
from fastapi.testclient import TestClient
from toolsources.outcome import ToolOutcome

from scripts.export_schemas import ToolsResponse
from tests.unit.backend.fakes import FakeMcp, FakeRetrieval

ALARMS = ToolOutcome(
    status="ok",
    text='{"alarms": []}',
    structured={
        "alarms": [{"alarm_id": "ALM-000001", "severity": "critical"}],
        "total_items": 1,
        "returned": 1,
        "truncated": False,
    },
    upstream=[{"status": 200, "attempts": 1}],
)


def settings(**over: Any) -> BackendSettings:
    return BackendSettings(llm_provider="scripted", _env_file=None, **over)  # type: ignore[call-arg]


def card() -> dict[str, Any]:
    return {
        "status": "complete",
        "question": "q",
        "asset": None,
        "what_we_saw": "w",
        "alarm_summary": None,
        "likely_causes": [{"cause": "c", "confidence": "high", "evidence": ["E1"]}],
        "consequence": None,
        "recommended_actions": [],
        "consistency": [],
        "procedures": [],
        "gaps": [],
        "clarifying_question": None,
    }


def client(
    script: list[ScriptedTurn] | None = None,
    mcp: FakeMcp | None = None,
    provider: bool = True,
    retrieval: FakeRetrieval | None = None,
) -> tuple[TestClient, FakeMcp]:
    mcp = mcp or FakeMcp({"list_alarms": ALARMS})
    prov = ScriptedProvider(script or []) if provider else None
    app = create_app(settings(), provider=prov, mcp=mcp, retrieval=retrieval or FakeRetrieval())
    return TestClient(app), mcp


def sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_health_reports_dependencies() -> None:
    c, _ = client()
    body = c.get("/api/health").json()
    assert body["status"] == "ok" and body["mcp"]["reachable"] and body["mcp"]["tools"] == 3
    assert body["llm"]["configured"] is True and body["retrieval"]["ready"] in (True, False)
    down, _ = client(mcp=FakeMcp(down=True), provider=False)
    b2 = down.get("/api/health").json()
    assert b2["mcp"]["reachable"] is False and b2["llm"]["configured"] is False


def test_tools_endpoint_lists_discovered() -> None:
    c, _ = client()
    tools = {t["name"]: t for t in c.get("/api/tools").json()["tools"]}
    assert {
        "search_assets",
        "list_alarms",
        "search_procedures",
        "state_plan",
        "submit_answer",
    } <= set(tools)
    assert tools["list_alarms"]["source"] == "mcp" and tools["search_procedures"]["source"] == "rag"
    assert "input_schema" in tools["list_alarms"]


def test_tools_response_matches_the_schema_the_gui_types_come_from() -> None:
    """ToolsResponse is defined in the export script; this fails when /api/tools drifts from it."""
    c, _ = client()
    for body in (
        c.get("/api/tools").json(),
        client(mcp=FakeMcp(down=True))[0].get("/api/tools").json(),
    ):
        ToolsResponse.model_validate(body)
        assert set(body) == set(ToolsResponse.model_fields)
    assert isinstance(client(mcp=FakeMcp(down=True))[0].get("/api/tools").json()["degraded"], str)


def test_alarms_endpoint_goes_through_mcp() -> None:
    c, mcp = client()
    r = c.get(
        "/api/alarms",
        params={"site": "EastRefinery", "status": "active", "severity": "critical"},
        headers={"trace_id": "gui-trace-1"},
    )
    assert r.status_code == 200 and r.json()["alarms"][0]["alarm_id"] == "ALM-000001"
    name, args, meta = mcp.calls[0]
    assert (
        name == "list_alarms"
        and args["site"] == "EastRefinery"
        and args["severity"] == ["critical"]
    )
    assert meta["trace_id"] == "gui-trace-1"


def test_alarms_endpoint_mcp_down_is_503() -> None:
    c, _ = client(mcp=FakeMcp(down=True))
    r = c.get("/api/alarms")
    assert r.status_code == 503 and r.json()["error"]["code"] == "unavailable"


def test_message_streams_events_in_order() -> None:
    c, _ = client(
        [
            ScriptedTurn(tool_calls=[("state_plan", {"intent": "i", "steps": ["a"]})]),
            ScriptedTurn(tool_calls=[("list_alarms", {"asset_id": "BFP-101"})]),
            ScriptedTurn(tool_calls=[("submit_answer", card())]),
        ]
    )
    conv = c.post("/api/conversations").json()["conversation_id"]
    r = c.post(f"/api/conversations/{conv}/messages", json={"text": "Investigate the pump"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse(r.text)
    types = [t for t, _ in events]
    assert (
        types[0] == "run_started"
        and types[-1] == "run_finished"
        and "answer" in types
        and "plan" in types
    )
    assert [d["seq"] for _, d in events] == list(range(1, len(events) + 1))
    assert len({d["trace_id"] for _, d in events}) == 1


def test_investigate_button_passes_alarm_id() -> None:
    c, _ = client([ScriptedTurn(tool_calls=[("submit_answer", card() | {"likely_causes": []})])])
    conv = c.post("/api/conversations").json()["conversation_id"]
    r = c.post(
        f"/api/conversations/{conv}/messages",
        json={
            "text": "Investigate alarm Discharge Pressure Low on BFP-101",
            "alarm_id": "ALM-000123",
        },
    )
    started = sse(r.text)[0][1]
    assert "ALM-000123" in started["question"]


def test_unknown_conversation_404() -> None:
    c, _ = client()
    r = c.post("/api/conversations/nope/messages", json={"text": "hi"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_empty_message_422() -> None:
    c, _ = client()
    conv = c.post("/api/conversations").json()["conversation_id"]
    for body in ({"text": ""}, {"text": "x" * 4001}, {"text": "ok", "alarm_id": "bad id"}, {}):
        r = c.post(f"/api/conversations/{conv}/messages", json=body)
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error", body


def test_llm_not_configured_returns_clear_error() -> None:
    c, _ = client(provider=False)
    conv = c.post("/api/conversations").json()["conversation_id"]
    r = c.post(f"/api/conversations/{conv}/messages", json={"text": "hi"})
    assert r.status_code == 503 and "LLM_API_KEY" in r.json()["error"]["message"]


def test_env_example_documents_every_backend_setting() -> None:
    """CFG: every variable the backend reads is in .env.example (and so documented)."""
    import re
    from pathlib import Path

    env_example = (Path(__file__).resolve().parents[3] / ".env.example").read_text(encoding="utf-8")
    names = [
        n
        for f in BackendSettings.model_fields.values()
        for n in getattr(f.validation_alias, "choices", [])
        if isinstance(n, str) and re.fullmatch(r"[A-Z_]+", n)
    ]
    assert len(names) == len(BackendSettings.model_fields)
    for n in names:
        assert f"{n}=" in env_example, f".env.example misses {n}"
    for gui in ("GUI_BACKEND_URL", "GUI_API_BASE_URL"):
        assert f"{gui}=" in env_example, f".env.example misses {gui}"


class GatedProvider:
    """A model whose first turn waits until the test releases it."""

    name = "gated"

    def __init__(self) -> None:
        import asyncio

        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = False

    async def turn(self, system: str, messages: Any, tools: Any) -> Any:
        import asyncio

        from copilot.llm.base import LLMTurn

        self.entered.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return LLMTurn(
            content=[{"type": "text", "text": "x"}], tool_uses=[], text="x", stop_reason="end_turn"
        )


async def test_second_message_while_answering_is_409() -> None:
    """Review finding: a double-click on Investigate must not start two runs on one conversation."""
    import asyncio

    import httpx2

    prov = GatedProvider()
    app = create_app(
        settings(),
        provider=prov,
        mcp=FakeMcp({"list_alarms": ALARMS}),  # type: ignore[arg-type]
        retrieval=FakeRetrieval(),
    )
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://t"
    ) as c:
        conv = (await c.post("/api/conversations")).json()["conversation_id"]
        first = asyncio.create_task(
            c.post(f"/api/conversations/{conv}/messages", json={"text": "a"})
        )
        await asyncio.wait_for(prov.entered.wait(), 5)
        second = await c.post(f"/api/conversations/{conv}/messages", json={"text": "b"})
        assert second.status_code == 409 and second.json()["error"]["code"] == "busy"
        prov.release.set()
        assert (await asyncio.wait_for(first, 10)).status_code == 200
        third = await c.post(f"/api/conversations/{conv}/messages", json={"text": "c"})
        assert third.status_code != 409  # released after the run


def test_unexpected_error_still_ends_the_stream_cleanly() -> None:
    """Review finding: an exception that is not an LLMError must end with error + run_finished."""

    class Broken:
        name = "broken"

        async def turn(self, system: str, messages: Any, tools: Any) -> Any:
            raise RuntimeError("boom")

    app = create_app(
        settings(),
        provider=Broken(),
        mcp=FakeMcp({"list_alarms": ALARMS}),  # type: ignore[arg-type]
        retrieval=FakeRetrieval(),
    )
    with TestClient(app) as c:
        conv = c.post("/api/conversations").json()["conversation_id"]
        r = c.post(f"/api/conversations/{conv}/messages", json={"text": "q"})
        again = c.post(f"/api/conversations/{conv}/messages", json={"text": "q"})
    events = sse(r.text)
    kinds = [k for k, _ in events]
    assert kinds[-2:] == ["error", "run_finished"] and events[-1][1]["status"] == "failed"
    assert "boom" not in events[-2][1]["message"]  # internals stay in the logs
    assert again.status_code == 200  # the conversation is not stuck busy


def message_endpoint(app: Any) -> Any:
    from copilot.api.app import MessageIn
    from starlette.requests import Request

    route = next(
        r
        for r in app.routes
        if getattr(r, "path", "") == "/api/conversations/{conversation_id}/messages"
    )
    scope = {"type": "http", "method": "POST", "path": "/", "headers": [], "query_string": b""}

    async def call(conv: str, text: str) -> Any:
        return await route.endpoint(conv, MessageIn(text=text), Request(scope))

    return call


async def test_busy_is_set_before_the_stream_starts() -> None:
    """The window between the handler returning and the stream starting must already be busy."""
    import pytest
    from copilot.api.app import ApiError

    app = create_app(
        settings(),
        provider=GatedProvider(),
        mcp=FakeMcp({"list_alarms": ALARMS}),  # type: ignore[arg-type]
        retrieval=FakeRetrieval(),
    )
    with TestClient(app) as c:
        conv = c.post("/api/conversations").json()["conversation_id"]
    call = message_endpoint(app)
    resp = await call(conv, "a")  # not iterated yet
    with pytest.raises(ApiError) as err:
        await call(conv, "b")
    assert err.value.status == 409
    await resp.body_iterator.__anext__()  # the client starts reading
    await resp.body_iterator.aclose()  # then goes away
    await call(conv, "c")  # released once the first stream is closed


async def test_client_disconnect_cancels_the_run() -> None:
    """Review finding: a run must not keep spending model turns after the client goes away."""
    import asyncio

    prov = GatedProvider()
    app = create_app(
        settings(),
        provider=prov,
        mcp=FakeMcp({"list_alarms": ALARMS}),  # type: ignore[arg-type]
        retrieval=FakeRetrieval(),
    )
    with TestClient(app) as c:
        conv = c.post("/api/conversations").json()["conversation_id"]
    resp = await message_endpoint(app)(conv, "q")
    it = resp.body_iterator
    await it.__anext__()  # run_started arrives
    await asyncio.wait_for(prov.entered.wait(), 5)
    await it.aclose()  # what Starlette does when the client disconnects
    await asyncio.sleep(0.05)
    assert prov.cancelled

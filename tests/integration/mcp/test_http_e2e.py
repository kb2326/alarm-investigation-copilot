"""MCP client -> HTTP -> MCP server -> HTTP -> Alarm API simulator, both in uvicorn."""

import json
import re
from pathlib import Path
from typing import Any

import httpx2
import pytest
from alarm_mcp.settings import Settings
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from tests.integration.mcp.conftest import MCP_TOKEN, SIM_TOKEN

ROOT = Path(__file__).resolve().parents[3]
META = {"trace_id": "e2e-trace-1", "conversation_id": "c-9", "client_id": "backend"}


async def call(url: str, tool: str, args: dict[str, Any], meta: Any = None) -> Any:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {MCP_TOKEN}"}, timeout=30)
    async with Client(streamable_http_client(url, http_client=http)) as c:
        return await c.call_tool(tool, args, meta=meta)


def json_lines(text: str) -> list[dict[str, Any]]:
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


async def test_http_call_propagates_trace_to_simulator(
    e2e: tuple[str, Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    url, _ = e2e
    r = await call(url, "list_alarms", {"asset_id": "BFP-101", "max_items": 5}, META)
    assert not r.is_error and r.structured_content["returned"] == 5
    assert r.meta["trace_id"] == "e2e-trace-1"
    logs = json_lines(capsys.readouterr().out)
    sim = [e for e in logs if e.get("event") == "request" and e.get("path") == "/alarms"]
    assert sim, "simulator logged no /alarms request"
    assert (sim[0]["trace_id"], sim[0]["client_id"], sim[0]["metadata_tag"]) == (
        "e2e-trace-1", "backend", "c-9:list_alarms"
    )  # fmt: skip
    calls = [e for e in logs if e.get("event") == "tool_call"]
    assert calls and calls[0]["trace_id"] == "e2e-trace-1" and calls[0]["outcome"] == "ok"


async def test_http_retry_against_simulator_fault(
    e2e_faulty: tuple[str, Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    url, _ = e2e_faulty
    r = await call(url, "score_alarm_priority", {"alarm_id": "ALM-000001"}, META)
    assert r.is_error
    assert r.content[0].text == ("Alarm API unavailable after 3 attempts (last: HTTP 503). "
                                 "Try later or continue without this data")  # fmt: skip
    assert r.meta["upstream"][0]["attempts"] == 3
    logs = json_lines(capsys.readouterr().out)
    sim_hits = [
        e for e in logs if e.get("event") == "request" and e.get("path") == "/alarms/priority-score"
    ]
    assert len(sim_hits) == 3
    tool = next(e for e in logs if e.get("event") == "tool_call")
    assert (tool["outcome"], tool["error_kind"], tool["attempts"]) == ("error", "unavailable", 3)


async def test_no_secret_in_logs_or_results(
    e2e: tuple[str, Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    url, _ = e2e
    results = [
        await call(url, "search_assets", {"query": "pump"}, META),
        await call(url, "get_alarm", {"alarm_id": "ALM-999999"}, META),
        await call(url, "list_alarms", {"page_size": 500}, META),
        await call(url, "get_operator_recommendations", {"alarm_id": "ALM-000002"}, META),
    ]
    dumped = json.dumps([r.model_dump(mode="json") for r in results]) + capsys.readouterr().out
    for secret in (MCP_TOKEN, SIM_TOKEN, "Bearer"):
        assert secret not in dumped, secret


def test_readme_documents_every_env_var() -> None:
    readme = (ROOT / "mcp-servers" / "alarm-management" / "README.md").read_text(encoding="utf-8")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    env_names = [
        name
        for field in Settings.model_fields.values()
        for name in getattr(field.validation_alias, "choices", [])
        if isinstance(name, str) and re.fullmatch(r"[A-Z_]+", name)
    ]
    assert len(env_names) == 9
    for name in env_names:
        assert name in readme, f"README misses {name}"
        assert f"{name}=" in env_example, f".env.example misses {name}"

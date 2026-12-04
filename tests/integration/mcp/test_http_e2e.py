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


def test_every_stdout_line_is_json_when_run_as_a_process() -> None:
    """Run ``python -m alarm_mcp`` for real: in-process tests can't see stdlib log lines,
    because pytest's logging plugin intercepts them."""
    import os
    import subprocess
    import sys
    import time

    from alarm_api_simulator.app import create_app as create_sim_app
    from alarm_api_simulator.settings import Settings as SimSettings

    from tests.conftest import FIXED_NOW
    from tests.integration.mcp.conftest import free_port, serve

    sim = create_sim_app(SimSettings(sim_now=FIXED_NOW, api_token=SIM_TOKEN))
    for sim_base in serve(sim, health="/health"):
        port = free_port()
        env = {**os.environ, "MCP_SERVER_TOKEN": MCP_TOKEN, "MCP_PORT": str(port),
               "ALARM_API_BASE_URL": sim_base, "ALARM_API_TOKEN": SIM_TOKEN,
               "PYTHONUNBUFFERED": "1"}  # fmt: skip
        cmd = [sys.executable, "-m", "alarm_mcp"]
        proc = subprocess.Popen(  # noqa: S603 - fixed command, our own module
            cmd, env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        )
        try:
            base = f"http://127.0.0.1:{port}"
            for _ in range(100):
                try:
                    if httpx2.get(f"{base}/healthz", timeout=0.5).status_code == 200:
                        break
                except httpx2.TransportError:
                    time.sleep(0.1)
            import asyncio

            asyncio.run(call(f"{base}/mcp", "search_assets", {"query": "pump"}, META))
            asyncio.run(call(f"{base}/mcp", "get_alarm", {"alarm_id": "ALM-999999"}, META))
        finally:
            proc.terminate()
            out, _ = proc.communicate(timeout=10)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        assert any('"tool_call"' in ln for ln in lines), out[-2000:]
        not_json = []
        for ln in lines:
            try:
                json.loads(ln)
            except ValueError:
                not_json.append(ln)
        assert not_json == [], not_json[:5]
        assert MCP_TOKEN not in out and SIM_TOKEN not in out

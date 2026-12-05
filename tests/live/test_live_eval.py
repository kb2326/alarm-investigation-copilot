"""FLOW-04 / CLI-12: real Claude over the real services. Costs API credit, so it is excluded from
the normal run (pyproject addopts) and runs only via `make test-live [Q=<case id>]`.

Each case asserts structure, not wording (scoring in copilot/eval.py). The module writes
docs/evidence/live-eval-<date>-<model>.md with the model, tool paths, tokens and estimated cost.
"""

import asyncio
import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alarm_mcp.settings import Settings
from copilot.api.app import create_app
from copilot.eval import CASES, Case, CaseResult, distinct_paths, render_report, score_case
from copilot.settings import BackendSettings
from fastapi.testclient import TestClient
from toolsources.mcp_source import McpToolSource
from toolsources.retrieval import RetrievalClient

from tests.integration.mcp.conftest import MCP_TOKEN

pytestmark = pytest.mark.live
REPORT_DIR = Path(__file__).resolve().parents[2] / "docs" / "evidence"
RESULTS: list[CaseResult] = []


def live_settings() -> BackendSettings:
    s = BackendSettings()
    if s.llm_api_key is None or not s.llm_api_key.get_secret_value():
        pytest.skip("LLM_API_KEY is not set: the live eval needs a real model")
    return s


@pytest.fixture(scope="module", autouse=True)
def report() -> Iterator[None]:
    yield
    if RESULTS:
        model = BackendSettings().llm_model
        date = datetime.now(UTC).strftime("%Y-%m-%d")
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        out = REPORT_DIR / f"live-eval-{date}-{model}.md"
        out.write_text(render_report(RESULTS, model, date), encoding="utf-8")
        print(f"\nlive eval report: {out}")


def find_alarm(mcp: McpToolSource, asset_id: str, name: str) -> str:
    """The alarm an Investigate click would send, looked up through the MCP server."""
    meta = {"trace_id": uuid.uuid4().hex, "conversation_id": "live-eval", "client_id": "live-eval"}
    outcome = asyncio.run(mcp.call("list_alarms", {"asset_id": asset_id, "max_items": 100}, meta))
    alarms = (outcome.structured or {}).get("alarms", [])
    return str(next(a["alarm_id"] for a in alarms if a["alarm_name"] == name))


def run_case(case: Case, mcp_url: str, retrieval_url: str) -> list[dict[str, Any]]:
    settings = live_settings()
    mcp = McpToolSource(mcp_url, MCP_TOKEN)
    body: dict[str, Any] = {"text": case.question}
    if case.alarm:
        body["alarm_id"] = find_alarm(mcp, *case.alarm)
    app = create_app(settings, mcp=mcp, retrieval=RetrievalClient(retrieval_url))
    with TestClient(app) as c:
        conv = c.post("/api/conversations").json()["conversation_id"]
        r = c.post(f"/api/conversations/{conv}/messages", json=body)
    assert r.status_code == 200, r.text
    return [json.loads(b.split("\n")[1][6:]) for b in r.text.strip().split("\n\n")]


@pytest.mark.parametrize("case", CASES, ids=[c.id for c in CASES])
def test_live_case(case: Case, live_stack: tuple[str, Settings], retrieval_url: str) -> None:
    live_settings()  # skip before starting anything when there is no key
    events = run_case(case, live_stack[0], retrieval_url)
    result = score_case(case, events, model=BackendSettings().llm_model)
    RESULTS.append(result)
    print(
        f"\n[{case.id}] {'PASS' if result.passed else 'FAIL'} path={result.path} "
        f"tokens={result.input_tokens}/{result.output_tokens} cost=${result.cost_usd:.4f}"
    )
    assert result.passed, result.failures


def test_planner_chooses_distinct_paths() -> None:
    """CLI-12: no fixed sequence. Meaningful only when every case ran (no Q filter)."""
    if len(RESULTS) < len(CASES):
        pytest.skip("needs the full live run")
    assert distinct_paths(RESULTS) >= 3

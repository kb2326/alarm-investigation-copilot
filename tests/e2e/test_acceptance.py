"""FLOW-03 / TEST-08: the acceptance scenario end to end over the real services.

"Investigate recurring high-severity alarms for Boiler Feed Pump 101 over the last 90 days,
identify likely contributing factors, retrieve the relevant operating procedure, and provide
recommended actions with source evidence."

The model is scripted (no API key in CI), but every input it sends is read from the real results
it has seen, exactly as a real model would have to. The live eval (tests/live) runs real Claude.
"""

import json
import re
from datetime import timedelta
from typing import Any

import pytest
from alarm_mcp.settings import Settings
from copilot.api.app import create_app
from copilot.llm.scripted import ScriptedProvider, ScriptedTurn
from copilot.settings import BackendSettings
from fastapi.testclient import TestClient
from toolsources.mcp_source import McpToolSource
from toolsources.retrieval import RetrievalClient

from tests.conftest import FIXED_NOW
from tests.integration.mcp.conftest import MCP_TOKEN

QUESTION = (
    "Investigate recurring high-severity alarms for Boiler Feed Pump 101 over the last 90 days, "
    "identify likely contributing factors, retrieve the relevant operating procedure, and provide "
    "recommended actions with source evidence."
)
START = (FIXED_NOW - timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
END = FIXED_NOW.strftime("%Y-%m-%dT%H:%M:%SZ")


def results_text(msgs: list[dict[str, Any]]) -> str:
    """Every tool result the model has seen so far."""
    out = []
    for m in msgs:
        if m["role"] == "user" and isinstance(m["content"], list):
            out += [b["content"] for b in m["content"] if b.get("type") == "tool_result"]
    return "\n".join(out)


def evidence_json(msgs: list[dict[str, Any]], eid: str) -> dict[str, Any]:
    text = results_text(msgs)
    block = text.split(f"evidence_id: {eid}\n", 1)[1]
    body = block.split("\n", 1)[1].split("\nevidence_id:", 1)[0]
    return json.loads(body.strip().split("\n[truncated")[0])


def asset_id(msgs: list[dict[str, Any]]) -> str:
    return str(evidence_json(msgs, "E1")["results"][0]["asset_id"])


def dpl_alarm(msgs: list[dict[str, Any]]) -> str:
    alarms = evidence_json(msgs, "E2")["alarms"]
    return str(next(a["alarm_id"] for a in alarms if a["alarm_name"] == "Discharge Pressure Low"))


def manual_passage(msgs: list[dict[str, Any]]) -> str:
    m = re.search(r'<document id="(D\d+)" chunk_id="MM-BFP-010#', results_text(msgs))
    assert m, "the strainer manual was not retrieved"
    return m.group(1)


def final_answer(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    d = manual_passage(msgs)
    return {
        "status": "complete",
        "question": QUESTION,
        "asset": {
            "asset_id": asset_id(msgs),
            "name": "Boiler Feed Pump 101",
            "site": "EastRefinery",
            "unit": "Unit 2",
        },
        "what_we_saw": (
            "Recurring Discharge Pressure Low on the pump over 90 days [E2]; "
            "suction strainer DP alarms lead them [E4]."
        ),
        "alarm_summary": None,
        "likely_causes": [
            {
                "cause": "Suction strainer fouling lowering suction head",
                "confidence": "high",
                "evidence": ["E4", d],
            }
        ],
        "consequence": {"text": "Loss of feedwater flow to the boiler", "evidence": [d]},
        "recommended_actions": [
            {
                "action": "Inspect and clean the suction strainer before returning to service",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": [d],
            }
        ],
        "consistency": [
            {
                "api_recommendation": "Acknowledge, monitor, notify the supervisor",
                "document_guidance": "Clean the strainer after three recurrences in 24 hours",
                "verdict": "conflict",
                "evidence": ["E5", d],
            }
        ],
        "procedures": [
            {
                "doc_id": "MM-BFP-010",
                "title": "Boiler Feed Pump Maintenance Manual: Suction Strainer",
                "section_path": "Inspection criteria",
            }
        ],
        "gaps": [],
        "clarifying_question": None,
    }


SCRIPT = [
    ScriptedTurn(
        tool_calls=[
            (
                "state_plan",
                {
                    "intent": "Investigate recurring high-severity alarms on the pump",
                    "steps": [
                        "resolve asset",
                        "alarm history",
                        "related evidence",
                        "API recommendations",
                        "procedures",
                        "compare",
                    ],
                },
            )
        ]
    ),
    ScriptedTurn(tool_calls=[("search_assets", {"query": "Boiler Feed Pump 101"})]),
    ScriptedTurn(
        tool_calls=[
            (
                "list_alarms",
                lambda m: {
                    "asset_id": asset_id(m),
                    "severity": ["high", "critical"],
                    "start_time": START,
                    "end_time": END,
                    "max_items": 20,
                },
            )
        ]
    ),
    ScriptedTurn(
        tool_calls=[
            ("get_asset_metadata", lambda m: {"asset_id": asset_id(m)}),
            (
                "correlate_alarms",
                lambda m: {
                    "asset_ids": [asset_id(m)],
                    "start_time": START,
                    "end_time": END,
                    "severity_threshold": "high",
                },
            ),
            ("get_operator_recommendations", lambda m: {"alarm_id": dpl_alarm(m)}),
            (
                "search_procedures",
                lambda m: {
                    "query": "recurring low discharge pressure suction strainer inspection",
                    "asset_id": asset_id(m),
                },
            ),
        ]
    ),
    ScriptedTurn(tool_calls=[("submit_answer", final_answer)]),
]


def test_acceptance_bfp101_90_days(
    mcp_stack: tuple[str, Settings], retrieval_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    mcp_url, _ = mcp_stack
    settings = BackendSettings(llm_provider="scripted", _env_file=None)  # type: ignore[call-arg]
    app = create_app(
        settings,
        provider=ScriptedProvider(SCRIPT),
        mcp=McpToolSource(mcp_url, MCP_TOKEN),
        retrieval=RetrievalClient(retrieval_url),
    )
    with TestClient(app) as c:
        conv = c.post("/api/conversations").json()["conversation_id"]
        r = c.post(f"/api/conversations/{conv}/messages", json={"text": QUESTION})
    assert r.status_code == 200
    events = [
        (b.split("\n")[0][7:], json.loads(b.split("\n")[1][6:]))
        for b in r.text.strip().split("\n\n")
    ]
    by_type: dict[str, list[dict[str, Any]]] = {}
    for t, d in events:
        by_type.setdefault(t, []).append(d)

    # Discovery and plan
    assert (
        len(by_type["tools_discovered"][0]["tools"]) == 15
        and not by_type["tools_discovered"][0]["degraded"]
    )
    assert by_type["plan"][0]["steps"]
    # Asset resolution and an MCP chain of >= 3 tools, outputs passed forward
    finished = {d["tool"]: d for d in by_type["tool_call_finished"]}
    assert "BFP-101" in finished["search_assets"]["result"]
    mcp_tools = [d["tool"] for d in by_type["tool_call_started"] if d["source"] == "mcp"]
    assert len(mcp_tools) >= 3 and all(finished[t]["status"] == "ok" for t in mcp_tools)
    assert (
        finished["list_alarms"]["upstream"][0]["query"]["asset_id"] == "BFP-101"
    )  # output of step 1 used
    # RAG in the same run: the strainer manual retrieved
    passages = by_type["retrieval"][0]["passages"]
    assert any(p["chunk_id"].startswith("MM-BFP-010#") for p in passages)
    # Combined, checked, cited answer with the API-vs-manual conflict
    assert [c["passed"] for c in by_type["checker"]] == [True]
    answer = by_type["answer"][0]
    assert (
        answer["card"]["consistency"][0]["verdict"] == "conflict"
        and answer["checker_warnings"] == []
    )
    cited = {e for c in answer["card"]["likely_causes"] for e in c["evidence"]}
    cited |= {e for a in answer["card"]["recommended_actions"] for e in a["evidence"]}
    cited |= {e for row in answer["card"]["consistency"] for e in row["evidence"]}
    assert {
        c["id"] for c in answer["citations"]
    } == cited  # every citation resolves to real evidence
    assert any(c["kind"] == "document" and c["doc_id"] == "MM-BFP-010" for c in answer["citations"])
    assert by_type["run_finished"][0]["status"] == "complete"

    # One trace id across backend, MCP server, simulator and retrieval logs (OBS-01, MCP-09)
    trace = by_type["run_started"][0]["trace_id"]
    logs = [json.loads(ln) for ln in capsys.readouterr().out.splitlines() if ln.startswith("{")]
    services = {e.get("service") for e in logs if e.get("trace_id") == trace}
    sim_hits = [
        e
        for e in logs
        if e.get("trace_id") == trace
        and e.get("event") == "request"
        and str(e.get("path", "")).startswith(("/alarms", "/assets"))
    ]
    mcp_hits = [
        e
        for e in logs
        if e.get("trace_id") == trace and e.get("event") == "tool_call" and "tool" in e
    ]
    rag_hits = [e for e in logs if e.get("trace_id") == trace and e.get("path") == "/search"]
    backend_hits = [e for e in logs if e.get("trace_id") == trace and e.get("mcp_tool")]
    assert sim_hits and mcp_hits and rag_hits and backend_hits, services

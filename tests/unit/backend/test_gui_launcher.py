"""The GUI test launcher (FLOW-01 test support): the real backend app with fake tool sources and
a scenario-aware scripted model, so browser tests and frontend fixtures cost no API credit."""

import json
from pathlib import Path
from typing import Any

from alarm_mcp.models import AlarmListOut
from fastapi.testclient import TestClient

from tests.gui.capture_fixtures import FIXTURE_DIR, capture
from tests.gui.server import build_app

HAPPY_Q = "Investigate alarm ALM-000101: Discharge Pressure Low on BFP-101"
VOLATILE = {"run_id", "trace_id", "conversation_id", "ts", "duration_ms", "latency_ms"}


def sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def run(c: TestClient, conv: str, text: str, alarm_id: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"text": text}
    if alarm_id:
        body["alarm_id"] = alarm_id
    r = c.post(f"/api/conversations/{conv}/messages", json=body)
    assert r.status_code == 200
    out: dict[str, Any] = {}
    events = sse(r.text)
    for t, d in events:
        out.setdefault(t, []).append(d)
    out["_types"] = [t for t, _ in events]
    return out


def new_conv(c: TestClient) -> str:
    return str(c.post("/api/conversations").json()["conversation_id"])


def test_happy_investigation_streams_a_complete_answer() -> None:
    with TestClient(build_app()) as c:
        ev = run(c, new_conv(c), HAPPY_Q, "ALM-000101")
    assert {"plan", "tool_call_finished", "retrieval", "answer"} <= set(ev["_types"])
    assert ev["run_finished"][0]["status"] == "complete"
    answer = ev["answer"][0]
    assert answer["checker_warnings"] == []
    assert any(r["verdict"] == "conflict" for r in answer["card"]["consistency"])
    card = answer["card"]
    used = {e for x in card["likely_causes"] for e in x["evidence"]}
    used |= {e for x in card["recommended_actions"] for e in x["evidence"]}
    used |= {e for x in card["consistency"] for e in x["evidence"]}
    assert used and used == {cit["id"] for cit in answer["citations"]}
    assert {a["urgency"] for a in card["recommended_actions"]} == {
        "immediate",
        "short_term",
        "follow_up",
    }
    assert card["alarm_summary"] and len(card["procedures"]) == 1
    passages = ev["retrieval"][0]["passages"]
    assert len(passages) == 2 and any(p["suspicious"] for p in passages)


def test_follow_up_cites_the_earlier_run() -> None:
    with TestClient(build_app()) as c:
        conv = new_conv(c)
        run(c, conv, HAPPY_Q, "ALM-000101")
        ev = run(c, conv, "follow up: which procedure?")
    assert ev["run_finished"][0]["status"] == "complete"
    card = ev["answer"][0]["card"]
    cited = {e for x in card["likely_causes"] for e in x["evidence"]}
    cited |= {e for x in card["recommended_actions"] for e in x["evidence"]}
    assert "E1" in cited and any(e.startswith("D") for e in cited)


def test_tool_error_scenario_is_partial_with_retries() -> None:
    with TestClient(build_app()) as c:
        ev = run(c, new_conv(c), "show tool error")
    finished = next(f for f in ev["tool_call_finished"] if f["tool"] == "list_alarms")
    assert finished["status"] == "error" and finished["attempts"] == 3
    assert "503" in finished["result"]
    assert ev["run_finished"][0]["status"] == "partial"
    assert ev["answer"][0]["card"]["gaps"]


def test_two_conversations_do_not_share_script_position() -> None:
    with TestClient(build_app()) as c:
        a, b = new_conv(c), new_conv(c)
        first = run(c, a, HAPPY_Q, "ALM-000101")
        second = run(c, b, HAPPY_Q, "ALM-000101")
        third = run(c, a, "follow up: which procedure?")
    for ev in (first, second, third):
        assert ev["run_finished"][0]["status"] == "complete"


def test_alarm_list_has_four_active_alarms() -> None:
    with TestClient(build_app()) as c:
        body = c.get("/api/alarms").json()
    parsed = AlarmListOut.model_validate(body)
    assert len(parsed.alarms) == 4 and all(a.status == "active" for a in parsed.alarms)
    assert {a.severity for a in parsed.alarms} == {"critical", "high", "medium"}
    assert any(a.alarm_id == "ALM-000101" and a.asset_id == "BFP-101" for a in parsed.alarms)


def _stable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


def test_committed_fixtures_match_a_fresh_capture() -> None:
    fresh = capture()
    assert set(fresh) == {"happy", "follow-up", "tool-error"}
    for name, events in fresh.items():
        committed = json.loads(Path(FIXTURE_DIR, f"{name}.json").read_text(encoding="utf-8"))
        assert _stable(committed) == _stable(events), f"{name}.json is stale: re-run capture"

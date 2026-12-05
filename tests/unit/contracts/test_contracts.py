from datetime import UTC, datetime
from typing import Any

import pytest
from contracts import (
    AnswerCard,
    AnswerEnvelope,
    Citation,
    RunEventAdapter,
    RunFinished,
    ToolCallFinished,
)
from pydantic import ValidationError

CARD: dict[str, Any] = {
    "status": "complete",
    "question": "Investigate BFP-101",
    "asset": {
        "asset_id": "BFP-101",
        "name": "Boiler Feed Pump 101",
        "site": "EastRefinery",
        "unit": "Unit 2",
    },
    "what_we_saw": "21 low discharge pressure alarms in 90 days [E2].",
    "alarm_summary": {
        "window": "2026-09-05T08:00:00Z/2026-12-04T08:00:00Z",
        "total": 27,
        "by_severity": [{"severity": "high", "count": 21}, {"severity": "critical", "count": 6}],
        "top_alarms": [
            {
                "alarm_name": "Discharge Pressure Low",
                "count": 27,
                "last_seen": "2026-12-04T06:00:00Z",
            }
        ],
    },
    "likely_causes": [
        {"cause": "Fouled suction strainer", "confidence": "high", "evidence": ["E3", "D1"]}
    ],
    "consequence": {"text": "Loss of feedwater flow", "evidence": ["D2"]},
    "recommended_actions": [
        {
            "action": "Inspect and clean the suction strainer",
            "urgency": "short_term",
            "basis": "procedure",
            "evidence": ["D1"],
        }
    ],
    "consistency": [
        {
            "api_recommendation": "Acknowledge and monitor",
            "document_guidance": "Clean the strainer after 3 recurrences",
            "verdict": "conflict",
            "evidence": ["E5", "D1"],
        }
    ],
    "procedures": [
        {"doc_id": "MM-BFP-010", "title": "Suction Strainer", "section_path": "Inspection criteria"}
    ],
    "gaps": [],
    "clarifying_question": None,
}


def test_answer_card_round_trip() -> None:
    card = AnswerCard.model_validate(CARD)
    assert AnswerCard.model_validate_json(card.model_dump_json()) == card
    env = AnswerEnvelope(
        card=card,
        citations=[Citation(id="D1", kind="document", label="MM-BFP-010 rev B")],
        checker_warnings=[],
    )
    assert env.citations[0].kind == "document"


def test_cause_and_action_need_evidence_list() -> None:
    bad = {**CARD, "likely_causes": [{"cause": "x", "confidence": "high", "evidence": []}]}
    with pytest.raises(ValidationError):
        AnswerCard.model_validate(bad)
    bad_verdict = {**CARD, "consistency": [{**CARD["consistency"][0], "verdict": "maybe"}]}
    with pytest.raises(ValidationError):
        AnswerCard.model_validate(bad_verdict)


def _objects(schema: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            out.append(schema)
        for v in schema.values():
            out += _objects(v)
    elif isinstance(schema, list):
        for v in schema:
            out += _objects(v)
    return out


def test_answer_card_schema_is_strict_compatible() -> None:
    # Strict tool use needs every object to have fixed properties (no free-form maps).
    for obj in _objects(AnswerCard.model_json_schema()):
        assert obj.get("properties"), obj.get("title")
        assert obj.get("additionalProperties") in (None, False), obj.get("title")


def test_event_types_unique_and_serialise_with_type_tag() -> None:
    ts = datetime(2026, 12, 4, 8, 0, tzinfo=UTC)
    ev = ToolCallFinished(
        run_id="r1",
        trace_id="t1",
        seq=3,
        ts=ts,
        call_id="c1",
        tool="list_alarms",
        status="ok",
        duration_ms=12.0,
        attempts=1,
        evidence_id="E2",
        result="{}",
        upstream=[],
    )
    data = ev.model_dump(mode="json")
    assert data["type"] == "tool_call_finished" and data["ts"].endswith("Z")
    back = RunEventAdapter.validate_python(data)
    assert isinstance(back, ToolCallFinished)
    fin = RunEventAdapter.validate_python(
        {
            "type": "run_finished",
            "run_id": "r1",
            "trace_id": "t1",
            "seq": 9,
            "ts": "2026-12-04T08:00:00Z",
            "status": "partial",
            "duration_ms": 5.0,
        }
    )
    assert isinstance(fin, RunFinished)
    from contracts.events import EVENT_TYPES

    assert len(EVENT_TYPES) == len(set(EVENT_TYPES)) == 11

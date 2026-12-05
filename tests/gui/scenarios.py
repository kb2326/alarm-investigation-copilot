"""Scripted model scenarios for the GUI test launcher.

`ScenarioProvider` picks a script from the user's latest question, so one running backend can
serve the happy path, a follow-up and a tool failure, in any order, with no per-run state.
Inputs are functions of the conversation so far, as in tests/e2e/test_acceptance.py: ids come
from the results the model has seen, not from constants.
"""

import json
import re
from typing import Any

from copilot.agent.loop import LIMIT_NUDGE, SUBMIT_NUDGE
from copilot.llm.base import LLMError, LLMTurn
from copilot.llm.scripted import ScriptedTurn, scripted_turn

OFFLINE_SITE = "OfflineSite"  # a list_alarms call for this site fails (the tool-error scenario)
ASSET = {
    "asset_id": "BFP-101",
    "name": "Boiler Feed Pump 101",
    "site": "EastRefinery",
    "unit": "Unit 2",
}
MANUAL = {
    "doc_id": "MM-BFP-010",
    "title": "Boiler Feed Pump Maintenance Manual: Suction Strainer",
    "section_path": "Inspection criteria",
}
# Fixed, so captured fixtures do not change from day to day.
START = "2026-09-06T09:00:00Z"
END = "2026-12-05T09:00:00Z"


def results_text(msgs: list[dict[str, Any]]) -> str:
    """Every tool result the model has seen so far."""
    out = []
    for m in msgs:
        if m["role"] == "user" and isinstance(m["content"], list):
            out += [b["content"] for b in m["content"] if b.get("type") == "tool_result"]
    return "\n".join(out)


def evidence_json(msgs: list[dict[str, Any]], eid: str) -> dict[str, Any]:
    block = results_text(msgs).split(f"evidence_id: {eid}\n", 1)[1]
    body = block.split("\n", 1)[1].split("\nevidence_id:", 1)[0]
    parsed: dict[str, Any] = json.loads(body.strip())
    return parsed


def asset_id(msgs: list[dict[str, Any]]) -> str:
    return str(evidence_json(msgs, "E1")["results"][0]["asset_id"])


def alarm_named(msgs: list[dict[str, Any]], name: str) -> str:
    alarms = evidence_json(msgs, "E2")["alarms"]
    return str(next(a["alarm_id"] for a in alarms if a["alarm_name"] == name))


def manual_passage(msgs: list[dict[str, Any]]) -> str:
    """The D# of the trusted strainer-manual passage in this run's search results."""
    m = re.search(
        r'<document id="(D\d+)" chunk_id="MM-BFP-010#[^>]*suspicious="false"', results_text(msgs)
    )
    assert m, "the strainer manual was not retrieved"
    return m.group(1)


def investigate_answer(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    d = manual_passage(msgs)
    return {
        "status": "complete",
        "question": "Investigate alarm ALM-000101: Discharge Pressure Low on BFP-101",
        "asset": {**ASSET, "asset_id": asset_id(msgs)},
        "what_we_saw": (
            "Discharge Pressure Low keeps recurring on the pump [E2]; suction strainer "
            "differential pressure alarms come first [E4]."
        ),
        "alarm_summary": {
            "window": f"{START}/{END}",
            "total": 4,
            "by_severity": [
                {"severity": "critical", "count": 1},
                {"severity": "high", "count": 2},
                {"severity": "medium", "count": 1},
            ],
            "top_alarms": [
                {
                    "alarm_name": "Discharge Pressure Low",
                    "count": 2,
                    "last_seen": END,
                },
                {"alarm_name": "Suction Strainer DP High", "count": 1, "last_seen": END},
            ],
        },
        "likely_causes": [
            {
                "cause": "Suction strainer fouling lowering suction head",
                "confidence": "high",
                "evidence": ["E4", d],
            },
            {
                "cause": "Recirculation valve passing, reducing delivered pressure",
                "confidence": "low",
                "evidence": ["E3"],
            },
        ],
        "consequence": {"text": "Loss of feedwater flow to the boiler", "evidence": [d]},
        "recommended_actions": [
            {
                "action": "Acknowledge the alarm and tell the shift supervisor",
                "urgency": "immediate",
                "basis": "api",
                "evidence": ["E5"],
            },
            {
                "action": "Inspect and clean the suction strainer before returning to service",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": [d],
            },
            {
                "action": "Review strainer differential-pressure trends at the next shift handover",
                "urgency": "follow_up",
                "basis": "both",
                "evidence": ["E4", d],
            },
        ],
        "consistency": [
            {
                "api_recommendation": "Acknowledge, monitor, notify the supervisor",
                "document_guidance": "Clean the strainer after three recurrences in 24 hours",
                "verdict": "conflict",
                "evidence": ["E5", d],
            }
        ],
        "procedures": [MANUAL],
        "gaps": [],
        "clarifying_question": None,
    }


def follow_up_answer(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    d = manual_passage(msgs)
    return {
        "status": "complete",
        "question": "follow up: which procedure?",
        "asset": None,
        "what_we_saw": (
            "The strainer manual covers this alarm; the asset was resolved earlier (E1)."
        ),
        "alarm_summary": None,
        "likely_causes": [
            {
                "cause": "Suction strainer fouling, as found in the earlier run",
                "confidence": "medium",
                "evidence": ["E1", d],
            }
        ],
        "consequence": None,
        "recommended_actions": [
            {
                "action": "Follow the strainer inspection criteria in the maintenance manual",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": [d],
            }
        ],
        "consistency": [],
        "procedures": [MANUAL],
        "gaps": [],
        "clarifying_question": None,
    }


def tool_error_answer(msgs: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "status": "partial",
        "question": "show tool error",
        "asset": None,
        "what_we_saw": "The alarm list could not be read, so nothing can be said about recurrence.",
        "alarm_summary": None,
        "likely_causes": [],
        "consequence": None,
        "recommended_actions": [],
        "consistency": [],
        "procedures": [],
        "gaps": ["list_alarms failed after 3 attempts (upstream 503); alarm history is missing"],
        "clarifying_question": None,
    }


PLAN = ScriptedTurn(
    tool_calls=[
        (
            "state_plan",
            {
                "intent": "Investigate the alarm on the pump",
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
)

SCENARIOS: dict[str, list[ScriptedTurn]] = {
    "tool error": [
        ScriptedTurn(
            tool_calls=[
                (
                    "state_plan",
                    {"intent": "Read the alarm list", "steps": ["list alarms", "report"]},
                )
            ]
        ),
        ScriptedTurn(
            tool_calls=[
                (
                    "list_alarms",
                    {"asset_id": "BFP-101", "site": OFFLINE_SITE, "max_items": 20},
                )
            ]
        ),
        ScriptedTurn(tool_calls=[("submit_answer", tool_error_answer)]),
    ],
    "follow": [
        ScriptedTurn(
            tool_calls=[
                (
                    "search_procedures",
                    lambda m: {
                        "query": "suction strainer inspection procedure",
                        "asset_id": "BFP-101",
                    },
                )
            ]
        ),
        ScriptedTurn(tool_calls=[("submit_answer", follow_up_answer)]),
    ],
    "investigate": [
        PLAN,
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
                (
                    "get_operator_recommendations",
                    lambda m: {"alarm_id": alarm_named(m, "Discharge Pressure Low")},
                ),
                (
                    "search_procedures",
                    lambda m: {
                        "query": "recurring low discharge pressure suction strainer inspection",
                        "asset_id": asset_id(m),
                    },
                ),
            ]
        ),
        ScriptedTurn(tool_calls=[("submit_answer", investigate_answer)]),
    ],
}


class ScenarioProvider:
    """Replays the scenario that matches the latest question. Stateless: the position in the
    script is the number of assistant turns since that question, so conversations that run
    one after the other (or interleaved) never share a position."""

    name = "scenario"

    def __init__(self, scenarios: dict[str, list[ScriptedTurn]], default: str) -> None:
        if default not in scenarios:
            raise ValueError(f"default scenario {default!r} is not defined")
        self._scenarios = scenarios
        self._default = default

    @staticmethod
    def _is_question(m: dict[str, Any]) -> bool:
        c = m.get("content")
        return (
            m.get("role") == "user"
            and isinstance(c, str)
            and not c.startswith((SUBMIT_NUDGE, LIMIT_NUDGE))
        )

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMTurn:
        at = max(i for i, m in enumerate(messages) if self._is_question(m))
        question = str(messages[at]["content"]).lower()
        step = sum(1 for m in messages[at + 1 :] if m.get("role") == "assistant")
        key = next((k for k in self._scenarios if k.lower() in question), self._default)
        script = self._scenarios[key]
        if step >= len(script):
            raise LLMError(
                f"scenario {key!r}: script exhausted after {len(script)} turns", retryable=False
            )
        return scripted_turn(script[step], step + 1, messages)

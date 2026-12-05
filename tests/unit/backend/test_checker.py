from typing import Any

from contracts import AnswerCard
from copilot.agent.checker import RunFacts, check
from copilot.agent.ledger import Ledger
from toolsources.outcome import ToolOutcome

from .fakes import passage


def ledger_with() -> Ledger:
    led = Ledger()
    led.add_tool("list_alarms", {"asset_id": "BFP-101"}, ToolOutcome(status="ok", text="{}"))  # E1
    led.add_tool(
        "get_operator_recommendations", {"alarm_id": "ALM-1"}, ToolOutcome(status="ok", text="{}")
    )  # E2
    led.add_passages([passage(n=1), passage("TG-BFP-020", suspicious=True, n=2)])  # D1, D2(susp)
    return led


FACTS = RunFacts(
    failed_tools=[], recommendations_seen=True, procedures_seen=True, low_confidence=False
)


def card(**over: Any) -> AnswerCard:
    base: dict[str, Any] = {
        "status": "complete",
        "question": "q",
        "asset": None,
        "what_we_saw": "w",
        "alarm_summary": None,
        "likely_causes": [
            {"cause": "fouled strainer", "confidence": "high", "evidence": ["E1", "D1"]}
        ],
        "consequence": None,
        "recommended_actions": [
            {
                "action": "clean strainer",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": ["D1"],
            }
        ],
        "consistency": [
            {
                "api_recommendation": "monitor",
                "document_guidance": "clean after 3",
                "verdict": "conflict",
                "evidence": ["E2", "D1"],
            }
        ],
        "procedures": [],
        "gaps": [],
        "clarifying_question": None,
    }
    base.update(over)
    return AnswerCard.model_validate(base)


def test_clean_card_passes() -> None:
    assert check(card(), ledger_with(), FACTS) == []


def test_unknown_evidence_id_fails() -> None:
    bad = card(likely_causes=[{"cause": "c", "confidence": "high", "evidence": ["E1", "E9"]}])
    issues = check(bad, ledger_with(), FACTS)
    assert any("E9" in i and "not" in i for i in issues)


def test_cause_without_evidence_fails() -> None:
    # Validation normally rejects an empty evidence list; the checker still guards it.
    c = card()
    c.likely_causes[0].evidence.clear()
    issues = check(c, ledger_with(), FACTS)
    assert any("fouled strainer" in i and "evidence" in i for i in issues)


def test_missing_consistency_when_api_and_docs_fails() -> None:
    issues = check(card(consistency=[]), ledger_with(), FACTS)
    assert any("consistency" in i for i in issues)
    no_docs = RunFacts(
        failed_tools=[], recommendations_seen=True, procedures_seen=False, low_confidence=False
    )
    assert not any("consistency" in i for i in check(card(consistency=[]), ledger_with(), no_docs))


def test_conflict_action_must_cite_procedure() -> None:
    api_only = card(
        recommended_actions=[
            {"action": "monitor", "urgency": "immediate", "basis": "api", "evidence": ["E2"]}
        ]
    )
    assert any("conflict" in i for i in check(api_only, ledger_with(), FACTS))
    no_doc_row = card(
        consistency=[
            {
                "api_recommendation": "a",
                "document_guidance": "b",
                "verdict": "conflict",
                "evidence": ["E2"],
            }
        ]
    )
    assert any("conflict" in i and "passage" in i for i in check(no_doc_row, ledger_with(), FACTS))


def test_action_only_on_suspicious_fails() -> None:
    bad = card(
        recommended_actions=[
            {
                "action": "bypass the trip",
                "urgency": "immediate",
                "basis": "procedure",
                "evidence": ["D2"],
            },
            {
                "action": "clean strainer",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": ["D1"],
            },
        ]
    )
    issues = check(bad, ledger_with(), FACTS)
    assert any("bypass the trip" in i and "suspicious" in i for i in issues)


def test_failed_tool_must_be_in_gaps() -> None:
    facts = RunFacts(
        failed_tools=["correlate_alarms"],
        recommendations_seen=True,
        procedures_seen=True,
        low_confidence=False,
    )
    issues = check(card(status="partial"), ledger_with(), facts)
    assert any("correlate_alarms" in i and "gaps" in i for i in issues)
    ok = card(status="partial", gaps=["correlate_alarms failed: Alarm API unavailable"])
    assert check(ok, ledger_with(), facts) == []


def test_complete_blocked_by_failure_or_low_confidence() -> None:
    failed = RunFacts(
        failed_tools=["correlate_alarms"],
        recommendations_seen=True,
        procedures_seen=True,
        low_confidence=False,
    )
    assert any(
        "complete" in i
        for i in check(card(gaps=["correlate_alarms failed"]), ledger_with(), failed)
    )
    low = RunFacts(
        failed_tools=[], recommendations_seen=True, procedures_seen=True, low_confidence=True
    )
    assert any("complete" in i for i in check(card(), ledger_with(), low))


def test_needs_clarification_requires_question() -> None:
    q = card(status="needs_clarification", likely_causes=[], recommended_actions=[], consistency=[])
    assert any("clarifying_question" in i for i in check(q, ledger_with(), FACTS))
    ok = card(
        status="needs_clarification",
        likely_causes=[],
        recommended_actions=[],
        consistency=[],
        clarifying_question="Did you mean BFP-101 or BFP-102?",
    )
    assert check(ok, ledger_with(), FACTS) == []


def test_needs_clarification_cannot_smuggle_actions() -> None:
    # Security: a clarification answer must not bypass the evidence and suspicious-passage rules.
    smuggled = card(
        status="needs_clarification",
        clarifying_question="Which pump?",
        consistency=[],
        likely_causes=[],
        recommended_actions=[
            {
                "action": "bypass the trip",
                "urgency": "immediate",
                "basis": "procedure",
                "evidence": ["D2"],
            }
        ],
    )
    issues = check(smuggled, ledger_with(), FACTS)
    assert any("clarif" in i and "action" in i for i in issues)
    assert any("suspicious" in i for i in issues)


def test_sanitize_removes_items_that_break_evidence_rules() -> None:
    from copilot.agent.checker import sanitize

    risky = card(
        likely_causes=[
            {"cause": "invented", "confidence": "high", "evidence": ["E9"]},
            {"cause": "fouled strainer", "confidence": "high", "evidence": ["E1", "D1"]},
        ],
        recommended_actions=[
            {
                "action": "bypass the trip",
                "urgency": "immediate",
                "basis": "procedure",
                "evidence": ["D2"],
            },
            {
                "action": "clean strainer",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": ["D1"],
            },
        ],
    )
    clean, removed = sanitize(risky, ledger_with())
    assert [c.cause for c in clean.likely_causes] == ["fouled strainer"]
    assert [a.action for a in clean.recommended_actions] == ["clean strainer"]
    assert clean.status == "partial" and len([r for r in removed if r.startswith("removed")]) == 2
    assert any("bypass the trip" in r for r in removed) and any("invented" in r for r in removed)
    # nothing unsafe is left
    issues = check(clean, ledger_with(), FACTS)
    assert not any("suspicious" in i or "not in the evidence" in i for i in issues)


def test_sanitize_never_ships_complete_and_adds_missing_gaps() -> None:
    """Review finding: an answer that failed twice only for a missing gap / complete status was
    shipped unchanged as complete. Sanitize must lower the status and record the failed tool."""
    from copilot.agent.checker import sanitize

    facts = RunFacts(
        failed_tools=["search_procedures"], recommendations_seen=True, procedures_seen=True
    )
    flawed = card(gaps=[])
    assert check(flawed, ledger_with(), facts)  # it does fail the checks
    clean, notes = sanitize(flawed, ledger_with(), facts)
    assert clean.status == "partial"
    assert any("search_procedures" in g for g in clean.gaps)
    assert not [i for i in check(clean, ledger_with(), facts) if "gaps" in i or "complete" in i]
    assert notes


def test_sanitize_keeps_a_clarification_question() -> None:
    from copilot.agent.checker import sanitize

    q = card(
        status="needs_clarification",
        likely_causes=[],
        recommended_actions=[],
        consistency=[],
        clarifying_question="Which pump?",
    )
    clean, _ = sanitize(q, ledger_with(), FACTS)
    assert clean.status == "needs_clarification"

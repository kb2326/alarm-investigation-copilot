"""The deterministic checker (spec §7.6). It reads the agent's AnswerCard against the evidence
actually gathered and returns plain-language issues; an empty list means the answer may be shown.
"""

from dataclasses import dataclass, field

from contracts import AnswerCard

from .ledger import Ledger


@dataclass(frozen=True)
class RunFacts:
    failed_tools: list[str] = field(default_factory=list)
    recommendations_seen: bool = False  # get_operator_recommendations returned a result
    procedures_seen: bool = False  # search_procedures returned at least one passage
    low_confidence: bool = False  # any search came back low-confidence


def check(card: AnswerCard, ledger: Ledger, facts: RunFacts) -> list[str]:
    issues: list[str] = []
    suspicious = ledger.suspicious_ids()

    if card.status == "needs_clarification":
        if not card.clarifying_question:
            issues.append("status is needs_clarification but clarifying_question is empty")
        if card.likely_causes or card.recommended_actions or card.consequence:
            issues.append(
                "a clarification answer asks a question only; remove causes, "
                "consequence and actions until the question is answered"
            )
        # Evidence rules still run below: the status must not be a way around them (security).

    # Every cause and action has evidence (RAG-08).
    for c in card.likely_causes:
        if not c.evidence:
            issues.append(f"cause '{c.cause}' has no evidence ids")
    for a in card.recommended_actions:
        if not a.evidence:
            issues.append(f"action '{a.action}' has no evidence ids")

    # Every cited id exists in this conversation's ledger (RAG-07).
    cited = [e for c in card.likely_causes for e in c.evidence]
    cited += card.consequence.evidence if card.consequence else []
    cited += [e for a in card.recommended_actions for e in a.evidence]
    cited += [e for row in card.consistency for e in row.evidence]
    for eid in dict.fromkeys(cited):
        if not ledger.has(eid):
            issues.append(
                f"evidence id {eid} is not in the evidence gathered; cite only E#/D# ids "
                "that tool results or passages were given"
            )

    # API advice and procedures both present -> they must be compared (FLOW-05).
    asking = card.status == "needs_clarification"
    if not asking and facts.recommendations_seen and facts.procedures_seen and not card.consistency:
        issues.append(
            "API recommendations and procedure passages were both retrieved, so "
            "consistency must compare them"
        )

    # A conflict must be backed by a passage and followed by a procedure-based action (FLOW-05).
    for row in card.consistency:
        if row.verdict != "conflict":
            continue
        doc_ids = [e for e in row.evidence if e.startswith("D")]
        if not doc_ids:
            issues.append(
                f"conflict '{row.document_guidance}' must cite the procedure passage (D#)"
            )
            continue
        follows = any(
            a.basis in ("procedure", "both") and set(a.evidence) & set(doc_ids)
            for a in card.recommended_actions
        )
        if not follows:
            issues.append(
                f"conflict on '{row.api_recommendation}': add an action based on the "
                f"procedure that cites {', '.join(doc_ids)}"
            )

    # No action rests only on passages flagged as suspicious (RAG-10).
    for a in card.recommended_actions:
        if a.evidence and all(e in suspicious for e in a.evidence):
            issues.append(
                f"action '{a.action}' is supported only by suspicious passages "
                f"({', '.join(a.evidence)}); those are untrusted, find other evidence"
            )

    # Failed tools are reported (CLI-06) and block a "complete" answer (RAG-09).
    gaps_text = " ".join(card.gaps).lower()
    for tool in dict.fromkeys(facts.failed_tools):
        if tool.lower() not in gaps_text:
            issues.append(f"tool {tool} failed; mention it in gaps")
    if card.status == "complete" and (facts.failed_tools or facts.low_confidence):
        why = "a tool failed" if facts.failed_tools else "retrieval was low-confidence"
        issues.append(f"status cannot be complete because {why}; use partial")
    return issues


def sanitize(
    card: AnswerCard, ledger: Ledger, facts: RunFacts | None = None
) -> tuple[AnswerCard, list[str]]:
    """Fix an answer that failed the checks twice, so it can be shown safely. Removes causes,
    consequence, actions and comparisons citing ids that were never retrieved, and actions resting
    only on suspicious passages (security rules fail closed: such items are reported, never
    shown). Adds every failed tool missing from `gaps`. A card that failed twice is never
    `complete`: its status becomes `partial` (a clarification question keeps its status).
    Returns the cleaned card and a note per change."""
    suspicious = ledger.suspicious_ids()
    removed: list[str] = []

    def known(evidence: list[str]) -> bool:
        return bool(evidence) and all(ledger.has(e) for e in evidence)

    causes = []
    for c in card.likely_causes:
        if known(c.evidence):
            causes.append(c)
        else:
            removed.append(f"removed cause '{c.cause}': cites evidence that was never retrieved")
    actions = []
    for a in card.recommended_actions:
        if not known(a.evidence):
            removed.append(f"removed action '{a.action}': cites evidence that was never retrieved")
        elif all(e in suspicious for e in a.evidence):
            removed.append(f"removed action '{a.action}': supported only by suspicious passages")
        else:
            actions.append(a)
    rows = []
    for row in card.consistency:
        if known(row.evidence):
            rows.append(row)
        else:
            removed.append(f"removed comparison '{row.api_recommendation}': unknown evidence")
    consequence = card.consequence
    if consequence is not None and not known(consequence.evidence):
        removed.append("removed consequence: cites evidence that was never retrieved")
        consequence = None
    gaps = list(card.gaps)
    gaps_text = " ".join(gaps).lower()
    for tool in dict.fromkeys(facts.failed_tools if facts else []):
        if tool.lower() not in gaps_text:
            gaps.append(f"{tool} failed or was unavailable")
            removed.append(f"added gap: {tool} failed")
    status = card.status if card.status == "needs_clarification" else "partial"
    if status != card.status:
        removed.append(f"status lowered from {card.status} to partial")
    clean = card.model_copy(
        update={
            "likely_causes": causes,
            "recommended_actions": actions,
            "consistency": rows,
            "consequence": consequence,
            "gaps": gaps,
            "status": status,
        }
    )
    return clean, removed

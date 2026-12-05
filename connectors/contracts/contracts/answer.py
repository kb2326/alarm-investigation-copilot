"""The structured answer the agent hands in (spec §7.5), and the citations the backend adds.

Every object has fixed fields (no free-form maps), so the schema works with strict tool use.
Optional parts are nullable but always present, which strict mode requires.
"""

from typing import Literal

from pydantic import BaseModel, Field

EvidenceIds = list[str]


class AssetRef(BaseModel):
    asset_id: str
    name: str
    site: str
    unit: str


class SeverityCount(BaseModel):
    severity: Literal["medium", "high", "critical"]
    count: int


class TopAlarm(BaseModel):
    alarm_name: str
    count: int
    last_seen: str = Field(description="ISO-8601 UTC time of the latest occurrence")


class AlarmSummary(BaseModel):
    window: str = Field(description="ISO-8601 interval start/end")
    total: int
    by_severity: list[SeverityCount]
    top_alarms: list[TopAlarm]


class Cause(BaseModel):
    cause: str
    confidence: Literal["high", "medium", "low"]
    evidence: EvidenceIds = Field(min_length=1, description="Evidence ids (E#, D#) that support it")


class Consequence(BaseModel):
    text: str
    evidence: EvidenceIds = Field(min_length=1)


class Action(BaseModel):
    action: str
    urgency: Literal["immediate", "short_term", "follow_up"]
    basis: Literal["api", "procedure", "both"]
    evidence: EvidenceIds = Field(min_length=1)


class Consistency(BaseModel):
    api_recommendation: str
    document_guidance: str
    verdict: Literal["consistent", "conflict", "not_covered"]
    evidence: EvidenceIds = Field(min_length=1)


class ProcedureRef(BaseModel):
    doc_id: str
    title: str
    section_path: str


class AnswerCard(BaseModel):
    status: Literal["complete", "partial", "needs_clarification"]
    question: str
    asset: AssetRef | None
    what_we_saw: str
    alarm_summary: AlarmSummary | None
    likely_causes: list[Cause]
    consequence: Consequence | None
    recommended_actions: list[Action]
    consistency: list[Consistency]
    procedures: list[ProcedureRef]
    gaps: list[str] = Field(description="Missing data and failed tools")
    clarifying_question: str | None


class PlanInput(BaseModel):
    """What the agent records with state_plan (CLI-08)."""

    intent: str
    steps: list[str]


class Citation(BaseModel):
    """Resolved by the backend from the evidence ledger; never written by the model."""

    id: str
    kind: Literal["tool", "document"]
    label: str
    tool: str | None = None
    chunk_id: str | None = None
    doc_id: str | None = None
    title: str | None = None
    section_path: str | None = None
    revision: str | None = None
    excerpt: str | None = None


class AnswerEnvelope(BaseModel):
    card: AnswerCard
    citations: list[Citation]
    checker_warnings: list[str]

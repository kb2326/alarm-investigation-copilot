"""Run events streamed to the GUI over SSE (spec §8.1). Each carries run_id, trace_id, seq, ts."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, PlainSerializer, TypeAdapter

from .answer import AnswerCard, Citation

UtcTime = Annotated[
    datetime,
    PlainSerializer(lambda t: t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), return_type=str),
]


class RunEvent(BaseModel):
    run_id: str
    trace_id: str
    seq: int
    ts: UtcTime


class ToolBrief(BaseModel):
    name: str
    source: Literal["mcp", "rag", "agent"]


class PassageBrief(BaseModel):
    d_id: str
    chunk_id: str
    doc_id: str
    title: str
    section_path: str
    revision: str
    excerpt: str
    score: float
    suspicious: bool


class RunStarted(RunEvent):
    type: Literal["run_started"] = "run_started"
    conversation_id: str
    question: str


class ToolsDiscovered(RunEvent):
    type: Literal["tools_discovered"] = "tools_discovered"
    tools: list[ToolBrief]
    degraded: bool = False
    message: str | None = None


class Plan(RunEvent):
    type: Literal["plan"] = "plan"
    intent: str
    steps: list[str]


class ToolCallStarted(RunEvent):
    type: Literal["tool_call_started"] = "tool_call_started"
    call_id: str
    tool: str
    source: Literal["mcp", "rag", "agent"]
    args: dict[str, Any]


class ToolCallFinished(RunEvent):
    type: Literal["tool_call_finished"] = "tool_call_finished"
    call_id: str
    tool: str
    status: Literal["ok", "error"]
    duration_ms: float
    attempts: int
    evidence_id: str | None
    result: str = Field(description="Result text, truncated at 8 KB")
    upstream: list[dict[str, Any]] = Field(description="Raw Alarm API request/response records")


class Retrieval(RunEvent):
    type: Literal["retrieval"] = "retrieval"
    call_id: str
    query: str
    filters: dict[str, Any]
    passages: list[PassageBrief]
    low_confidence: bool


class ModelTurn(RunEvent):
    type: Literal["model_turn"] = "model_turn"
    turn: int
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    stop_reason: str | None


class CheckerResult(RunEvent):
    type: Literal["checker"] = "checker"
    passed: bool
    issues: list[str]
    attempt: int


class Answer(RunEvent):
    type: Literal["answer"] = "answer"
    card: AnswerCard
    citations: list[Citation]
    checker_warnings: list[str]


class ErrorEvent(RunEvent):
    type: Literal["error"] = "error"
    message: str
    retryable: bool


class RunFinished(RunEvent):
    type: Literal["run_finished"] = "run_finished"
    status: Literal["complete", "partial", "failed"]
    duration_ms: float


AnyRunEvent = Annotated[
    RunStarted | ToolsDiscovered | Plan | ToolCallStarted | ToolCallFinished | Retrieval
    | ModelTurn | CheckerResult | Answer | ErrorEvent | RunFinished,
    Field(discriminator="type"),
]  # fmt: skip
RunEventAdapter: TypeAdapter[AnyRunEvent] = TypeAdapter(AnyRunEvent)
EVENT_TYPES = [
    "run_started", "tools_discovered", "plan", "tool_call_started", "tool_call_finished",
    "retrieval", "model_turn", "checker", "answer", "error", "run_finished",
]  # fmt: skip

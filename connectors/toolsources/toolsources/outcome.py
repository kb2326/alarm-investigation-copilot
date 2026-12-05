"""What every tool source returns: a tool definition and a call outcome."""

from typing import Any, Literal

from pydantic import BaseModel

ToolSourceKind = Literal["mcp", "rag", "agent"]


class SourceUnavailable(Exception):
    """The source (MCP server, retrieval service) could not be reached or refused us."""


class ToolDef(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool
    source: ToolSourceKind


class ToolOutcome(BaseModel):
    status: Literal["ok", "error"]
    text: str  # what the model reads
    structured: Any = None
    upstream: list[dict[str, Any]] = []  # raw Alarm API request/response records (GUI-06)
    duration_ms: float = 0.0
    attempts: int = 0
    api_status: int | None = None

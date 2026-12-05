"""The provider-neutral LLM interface (CLI-13). The agent loop only ever talks to this."""

from dataclasses import dataclass, field
from typing import Any, Protocol

UNUSABLE_STOPS = frozenset({"max_tokens", "refusal"})


@dataclass(frozen=True)
class ToolUse:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class LLMTurn:
    content: list[dict[str, Any]]  # assistant content blocks, sent back unchanged next turn
    tool_uses: list[ToolUse]
    text: str
    stop_reason: str | None
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def usable(self) -> bool:
        """A truncated or refused turn must never have its tool calls executed."""
        return self.stop_reason not in UNUSABLE_STOPS


class LLMError(Exception):
    def __init__(self, message: str, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMProvider(Protocol):
    name: str

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMTurn: ...

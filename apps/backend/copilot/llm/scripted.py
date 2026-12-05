"""A scripted stand-in for the model, for deterministic tests (DD-03). Each turn replays tool
calls; an input may be a function of the conversation so far (to use ids from earlier results)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .base import LLMError, LLMTurn, ToolUse

ToolInput = dict[str, Any] | Callable[[list[dict[str, Any]]], dict[str, Any]]


@dataclass
class ScriptedTurn:
    tool_calls: list[tuple[str, ToolInput]] = field(default_factory=list)
    text: str = ""
    stop_reason: str | None = None


def scripted_turn(step: ScriptedTurn, n: int, messages: list[dict[str, Any]]) -> LLMTurn:
    """Build the model turn a scripted step stands for. `n` numbers the turn in tool-use ids;
    function inputs are called with the conversation so far."""
    uses = [
        ToolUse(f"toolu_s{n}_{i}", name, inp(messages) if callable(inp) else dict(inp))
        for i, (name, inp) in enumerate(step.tool_calls)
    ]
    content: list[dict[str, Any]] = [{"type": "text", "text": step.text}] if step.text else []
    content += [{"type": "tool_use", "id": u.id, "name": u.name, "input": u.input} for u in uses]
    stop = step.stop_reason or ("tool_use" if uses else "end_turn")
    return LLMTurn(
        content=content,
        tool_uses=uses,
        text=step.text,
        stop_reason=stop,
        latency_ms=1.0,
        input_tokens=100,
        output_tokens=20,
    )


class ScriptedProvider:
    name = "scripted"

    def __init__(self, turns: list[ScriptedTurn]) -> None:
        self._turns = list(turns)
        self.received: list[dict[str, Any]] = []

    async def turn(
        self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> LLMTurn:
        self.received.append({"system": system, "messages": list(messages), "tools": tools})
        n = len(self.received)
        if n > len(self._turns):
            raise LLMError(
                f"scripted provider: script exhausted after {len(self._turns)} turns",
                retryable=False,
            )
        return scripted_turn(self._turns[n - 1], n, messages)

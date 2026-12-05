"""One registry over every tool the agent can call: the MCP tools discovered at runtime and the
local tools. It validates arguments against each tool's JSON Schema before calling anything
(CLI-04), answers unknown names helpfully (CLI-05), refuses writes without confirmation
(SEC-06) and is the only route to alarm data, through the MCP client (CLI-07)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from jsonschema import Draft202012Validator
from toolsources.outcome import SourceUnavailable, ToolDef, ToolOutcome

# Strict (grammar-constrained) only where the schema is small: the AnswerCard grammar is over
# the API's size limit ("compiled grammar is too large"), so submit_answer is validated by
# Pydantic and the checker hand-back instead.
STRICT_TOOLS = frozenset({"state_plan"})


@dataclass(frozen=True)
class RunContext:
    trace_id: str
    conversation_id: str
    client_id: str = "backend"
    confirmed_tools: frozenset[str] = field(default_factory=frozenset)

    def meta(self) -> dict[str, str]:
        """Trace context sent in every MCP request's _meta (MCP-09)."""
        return {
            "trace_id": self.trace_id,
            "conversation_id": self.conversation_id,
            "client_id": self.client_id,
        }

    def headers(self, tool: str) -> dict[str, str]:
        """Trace headers for HTTP services (the retrieval service)."""
        return {
            "trace_id": self.trace_id,
            "x-client-id": self.client_id,
            "x-metadata-tag": f"{self.conversation_id}:{tool}",
        }


class McpLike(Protocol):
    async def call(self, name: str, args: dict[str, Any], meta: dict[str, str]) -> ToolOutcome: ...


LocalHandler = Callable[[dict[str, Any], RunContext], Awaitable[ToolOutcome]]


@dataclass(frozen=True)
class LocalTool:
    definition: ToolDef
    handler: LocalHandler


def _error(text: str) -> ToolOutcome:
    return ToolOutcome(status="error", text=text)


class Registry:
    def __init__(
        self, tools: dict[str, ToolDef], mcp: McpLike | None, handlers: dict[str, LocalHandler]
    ) -> None:
        self._tools = tools
        self._mcp = mcp
        self._handlers = handlers
        self._validators = {n: Draft202012Validator(t.input_schema) for n, t in tools.items()}

    @classmethod
    def build(
        cls, mcp_tools: list[ToolDef], mcp: McpLike | None, local: list[LocalTool]
    ) -> "Registry":
        tools = {t.name: t for t in mcp_tools}
        for lt in local:
            tools[lt.definition.name] = lt.definition
        return cls(tools, mcp, {lt.definition.name: lt.handler for lt in local})

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> ToolDef | None:
        return self._tools.get(name)

    def tool_defs(self) -> list[dict[str, Any]]:
        """Claude tool definitions, sorted by name so the cached prompt prefix is stable; the last
        one carries cache_control, which caches every tool definition before it."""
        defs: list[dict[str, Any]] = []
        for name in self.names:
            t = self._tools[name]
            d: dict[str, Any] = {
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
            }
            if name in STRICT_TOOLS:
                d["strict"] = True
            defs.append(d)
        if defs:
            defs[-1]["cache_control"] = {"type": "ephemeral"}
        return defs

    async def invoke(self, name: str, args: dict[str, Any], ctx: RunContext) -> ToolOutcome:
        tool = self._tools.get(name)
        if tool is None:
            return _error(f"Tool '{name}' is not available. Available: {', '.join(self.names)}")
        problems = sorted(self._validators[name].iter_errors(args), key=lambda e: list(e.path))
        if problems:
            detail = "; ".join(
                f"{'.'.join(map(str, p.path)) or '(arguments)'}: {p.message}" for p in problems[:5]
            )
            return _error(f"Invalid arguments for {name}: {detail}")
        if not tool.read_only and name not in ctx.confirmed_tools:
            return _error(
                f"confirmation_required: {name} changes plant data and needs explicit "
                "user confirmation before it runs."
            )
        if name in self._handlers:
            return await self._handlers[name](args, ctx)
        if self._mcp is None:
            return _error(f"Tool '{name}' is unavailable: the MCP server is not connected.")
        try:
            return await self._mcp.call(name, args, ctx.meta())
        except SourceUnavailable as exc:
            return _error(f"{exc}. Continue without this data and list it as a gap.")

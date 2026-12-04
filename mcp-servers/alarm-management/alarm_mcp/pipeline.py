"""The one path every tool takes: trace -> upstream -> error mapping -> output check -> result.

Upstream failures come back as ``is_error`` results that keep ``_meta.upstream`` (so the raw
request/response inspector shows failed and retried calls too). Bad arguments found before any
upstream call raise ``ToolError``.
"""

import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Protocol

import anyio
import structlog
from mcp import types
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ValidationError

from .trace import TraceContext
from .upstream import AlarmApiClient, UpstreamError, UpstreamRecord

log = structlog.get_logger("alarm_mcp")

WINDOW_EXPECTED = "ISO-8601 times with start_time before end_time, e.g. 2026-09-05T08:00:00Z"
# Upper bound on one tool call, retries and pages included, so no argument or slow upstream can
# hold a call open indefinitely (SEC-02, MCP-08).
TOOL_DEADLINE_S = 60.0
CREDENTIALS_MESSAGE = (
    "Alarm API rejected the server's credentials (configuration problem, not retryable)"
)

NotFound = tuple[str, str, str]  # (kind word, id, tool that finds valid ids)


class Caller(Protocol):
    async def __call__(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any: ...


def as_utc(value: datetime) -> datetime:
    """Naive times are UTC, as everywhere in this project."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def check_window(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    start, end = as_utc(start), as_utc(end)
    if start >= end:
        raise ToolError(
            f"Invalid request: start_time must be before end_time. Expected: {WINDOW_EXPECTED}"
        )
    return start, end


def error_message(
    err: UpstreamError, *, tool: str, expected: str, not_found: NotFound | None
) -> str:
    if err.kind == "invalid":
        return f"Invalid request: {err.detail.rstrip('.')}. Expected: {expected}"
    if err.kind == "auth":
        return CREDENTIALS_MESSAGE
    if err.kind == "not_found":
        if not_found is not None:
            word, ident, hint = not_found
            return f"No {word} with id {ident}. Use {hint} to find valid ids"
        return f"Not found: {err.detail}"
    if err.kind == "unavailable":
        last = f"HTTP {err.status}" if err.status is not None else err.detail
        return (
            f"Alarm API unavailable after {err.attempts} attempts (last: {last}). "
            "Try later or continue without this data"
        )
    return f"Alarm API returned an unexpected response for {tool}"


def _meta_of(ctx: Context) -> dict[str, Any]:
    # The SDK hands over a model or a plain mapping depending on the transport path.
    meta: Any = ctx.request_context.meta
    if meta is None:
        return {}
    if isinstance(meta, BaseModel):
        return meta.model_dump()
    return dict(meta)


def _result(
    text: str, records: list[UpstreamRecord], trace: TraceContext, *,
    structured: dict[str, Any] | None = None, is_error: bool = False,
) -> types.CallToolResult:  # fmt: skip
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)],
        structured_content=structured,
        is_error=is_error,
        meta={
            "upstream": [r.model_dump(mode="json") for r in records],
            "trace_id": trace.trace_id,
        },
    )


async def run_tool_many(
    ctx: Context,
    api: AlarmApiClient,
    *,
    tool: str,
    out_model: type[BaseModel],
    expected: str,
    calls: Callable[[Caller], Awaitable[Any]],
    not_found: NotFound | None = None,
) -> types.CallToolResult:
    """Run ``calls`` (one or more upstream requests) and turn the outcome into a tool result."""
    trace = TraceContext.from_request(_meta_of(ctx), ctx.headers)
    headers = trace.upstream_headers(tool)
    records: list[UpstreamRecord] = []
    started = time.perf_counter()

    async def call(
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        try:
            res = await api.request(method, path, params=params, json=json, headers=headers)
        except UpstreamError as e:
            records.append(e.record)
            raise
        records.append(res.record)
        return res.body

    def done(outcome: str, error_kind: str | None) -> None:
        log.info(
            "tool_call",
            tool=tool,
            trace_id=trace.trace_id,
            client_id=trace.client_id,
            conversation_id=trace.conversation_id,
            outcome=outcome,
            error_kind=error_kind,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            attempts=sum(r.attempts for r in records),
            upstream_status=records[-1].status if records else None,
        )

    with structlog.contextvars.bound_contextvars(
        trace_id=trace.trace_id, client_id=trace.client_id, metadata_tag=headers["x-metadata-tag"]
    ):
        try:
            with anyio.fail_after(TOOL_DEADLINE_S):
                body = await calls(call)
        except TimeoutError:
            done("error", "deadline")
            msg = (
                f"Alarm API did not finish within {TOOL_DEADLINE_S:g} s for {tool}. "
                "Try later or continue without this data"
            )
            return _result(msg, records, trace, is_error=True)
        except ValidationError:  # an intermediate upstream body (e.g. a page) had the wrong shape
            done("error", "bad_response")
            msg = f"Alarm API returned an unexpected response for {tool}"
            return _result(msg, records, trace, is_error=True)
        except UpstreamError as e:
            done("error", e.kind)
            msg = error_message(e, tool=tool, expected=expected, not_found=not_found)
            return _result(msg, records, trace, is_error=True)
        except Exception:  # a bug or an unforeseen upstream shape: still a logged, traced result
            log.exception("tool_failed", tool=tool)
            done("error", "internal")
            msg = f"Internal error in {tool}; see server logs (trace_id {trace.trace_id})"
            return _result(msg, records, trace, is_error=True)
        try:
            out = out_model.model_validate(body)
        except ValidationError:
            done("error", "bad_response")
            msg = f"Alarm API returned an unexpected response for {tool}"
            return _result(msg, records, trace, is_error=True)
        done("ok", None)
        return _result(out.model_dump_json(), records, trace,
                       structured=out.model_dump(mode="json"))  # fmt: skip


async def run_tool(
    ctx: Context,
    api: AlarmApiClient,
    *,
    tool: str,
    method: str,
    path: str,
    out_model: type[BaseModel],
    expected: str,
    params: Mapping[str, Any] | None = None,
    json: dict[str, Any] | None = None,
    not_found: NotFound | None = None,
    shape: Callable[[Any], Any] = lambda body: body,
) -> types.CallToolResult:
    """The common single-request case of ``run_tool_many``."""

    async def calls(call: Caller) -> Any:
        return shape(await call(method, path, params=params, json=json))

    return await run_tool_many(ctx, api, tool=tool, out_model=out_model, expected=expected,
                               calls=calls, not_found=not_found)  # fmt: skip

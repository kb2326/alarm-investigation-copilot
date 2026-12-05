"""Chat API (spec §8): health, tool discovery, the alarm list (through MCP, no model) and
conversations whose messages stream the agent's run events as server-sent events."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from obs import configure_logging
from obs.asgi import TraceMiddleware
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from starlette.exceptions import HTTPException as StarletteHTTPException
from toolsources.mcp_source import McpToolSource
from toolsources.outcome import SourceUnavailable
from toolsources.retrieval import RetrievalClient

from ..agent.conversation import ConversationStore
from ..agent.local_tools import local_tools
from ..agent.loop import Agent
from ..agent.registry import McpLike, Registry, RunContext
from ..llm.base import LLMProvider
from ..llm.factory import make_provider
from ..settings import BackendSettings


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    alarm_id: str | None = Field(None, pattern=r"^ALM-[0-9]{6}$")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _envelope(
    request: Request, status: int, code: str, message: str, details: Any = None
) -> JSONResponse:
    trace_id = request.scope.get("state", {}).get("trace_id", "")
    body = {"error": {"code": code, "message": message, "trace_id": trace_id, "details": details}}
    return JSONResponse(status_code=status, content=body)


def _trace_id(request: Request) -> str:
    return str(request.scope.get("state", {}).get("trace_id", ""))


def create_app(
    settings: BackendSettings | None = None,
    provider: LLMProvider | None = None,
    mcp: McpLike | None = None,
    retrieval: Any = None,
) -> FastAPI:
    settings = settings or BackendSettings()
    configure_logging("backend", settings.log_level)
    mcp_source: Any = mcp or McpToolSource(
        settings.mcp_server_url, settings.mcp_server_token.get_secret_value()
    )
    retrieval_client: Any = retrieval or RetrievalClient(settings.retrieval_url)
    llm = provider if provider is not None else make_provider(settings)
    store = ConversationStore()
    busy: set[str] = set()

    async def tools_for(ctx: RunContext) -> tuple[Registry, str | None]:
        """Discover MCP tools at the start of every run (CLI-01); degrade to local tools."""
        local = local_tools(retrieval_client)
        try:
            return Registry.build(await mcp_source.discover(), mcp_source, local), None
        except SourceUnavailable as exc:
            return Registry.build([], None, local), str(exc)

    app = FastAPI(title="Alarm Investigation Copilot API", version="0.1.0")
    app.add_middleware(TraceMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["trace_id"],
    )

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return _envelope(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", "")} for e in exc.errors()]
        return _envelope(request, 422, "validation_error", "Invalid request", {"errors": errors})

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        return _envelope(request, exc.status_code, code, str(exc.detail))

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        try:
            tools = await mcp_source.discover()
            mcp_ok, n = True, len(tools)
        except SourceUnavailable:
            mcp_ok, n = False, 0
        ready = False
        if isinstance(retrieval_client, RetrievalClient):
            try:
                async with httpx2.AsyncClient(timeout=3) as http:
                    ready = (
                        await http.get(f"{retrieval_client.base_url}/health")
                    ).status_code == 200
            except httpx2.HTTPError:
                ready = False
        else:
            ready = True  # injected test double
        return {
            "status": "ok",
            "llm": {
                "provider": settings.llm_provider,
                "model": settings.llm_model,
                "configured": llm is not None,
            },
            "mcp": {"reachable": mcp_ok, "tools": n},
            "retrieval": {"ready": ready},
        }

    @app.get("/api/tools")
    async def tools() -> dict[str, Any]:
        """The discovery view (GUI-05): every tool the agent can call, with its schema."""
        registry, degraded = await tools_for(RunContext(trace_id="discovery", conversation_id="-"))
        listed = []
        for name in registry.names:
            t = registry.get(name)
            if t is None:  # names come from the registry itself
                continue
            listed.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "source": t.source,
                    "read_only": t.read_only,
                    "input_schema": t.input_schema,
                }
            )
        return {"tools": listed, "degraded": degraded}

    @app.get("/api/alarms")
    async def alarms(
        request: Request,
        site: str | None = None,
        severity: str | None = None,
        status: str | None = "active",
        asset_id: str | None = None,
        max_items: int = 100,
    ) -> Any:
        """The alarm panel: list_alarms through the MCP client, no model involved (CLI-07)."""
        args: dict[str, Any] = {
            "status": status,
            "site": site,
            "asset_id": asset_id,
            "max_items": max(1, min(max_items, 200)),
            "sort_by": "priority",
        }
        if severity:
            args["severity"] = [s.strip() for s in severity.split(",") if s.strip()]
        args = {k: v for k, v in args.items() if v is not None}
        meta = {
            "trace_id": _trace_id(request),
            "conversation_id": "alarm-panel",
            "client_id": "gui",
        }
        try:
            outcome = await mcp_source.call("list_alarms", args, meta)
        except SourceUnavailable as exc:
            raise ApiError(503, "unavailable", str(exc)) from None
        if outcome.status != "ok":
            raise ApiError(502, "upstream_error", outcome.text)
        return outcome.structured

    @app.post("/api/conversations")
    async def create_conversation() -> dict[str, str]:
        return {"conversation_id": store.create().id}

    @app.post("/api/conversations/{conversation_id}/messages")
    async def message(conversation_id: str, body: MessageIn, request: Request) -> StreamingResponse:
        conv = store.get(conversation_id)
        if conv is None:
            raise ApiError(404, "not_found", f"No conversation {conversation_id!r}")
        if llm is None:
            raise ApiError(
                503,
                "llm_not_configured",
                "The LLM provider is not configured: set LLM_API_KEY (and LLM_PROVIDER=anthropic).",
            )
        if conversation_id in busy:
            raise ApiError(
                409, "busy", "This conversation is still answering the previous message."
            )
        agent = Agent(llm, tools_for, settings)
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        # Busy from now on, before the response starts: a double-click gets 409, not a second run.
        busy.add(conversation_id)

        async def emit(event: Any) -> None:
            data = json.dumps(event.model_dump(mode="json"))
            await queue.put(f"event: {event.type}\ndata: {data}\n\n")

        async def run() -> None:
            try:
                await agent.run(conv, body.text, emit, alarm_id=body.alarm_id, client_id="gui")
            finally:
                await queue.put(None)

        async def stream() -> AsyncIterator[str]:
            task = asyncio.create_task(run())
            try:
                while (item := await queue.get()) is not None:
                    yield item
                await task
            finally:
                # Client gone (or done): stop the run so it spends no more model turns.
                task.cancel()
                busy.discard(conversation_id)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            background=BackgroundTask(busy.discard, conversation_id),  # if never iterated
        )

    return app

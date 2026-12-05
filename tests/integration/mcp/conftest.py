"""Fixtures for MCP server tests: a uvicorn-hosted server on a free port."""

import socket
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from typing import Any

import httpx2
import pytest
import uvicorn
from alarm_api_simulator.app import create_app as create_sim_app
from alarm_api_simulator.settings import Settings as SimSettings
from alarm_mcp.app import create_app
from alarm_mcp.server import build_server
from alarm_mcp.settings import Settings
from mcp.client import Client

from tests.conftest import FIXED_NOW

MCP_TOKEN = "test-mcp-token"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


def serve(app: Any, health: str = "/healthz") -> Iterator[str]:
    """Run an ASGI app with uvicorn in a thread; yield its base URL."""
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx2.get(f"{base}{health}", timeout=0.5).status_code == 200:
                break
        except httpx2.TransportError:
            time.sleep(0.05)
    yield base
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def mcp_settings() -> Settings:
    return Settings(mcp_server_token=MCP_TOKEN, _env_file=None)  # type: ignore[call-arg]


@pytest.fixture
def mcp_http(mcp_settings: Settings) -> Iterator[str]:
    yield from serve(create_app(mcp_settings))


def sim_http_client(**sim_kw: Any) -> httpx2.AsyncClient:
    """An HTTP client whose requests go straight into an in-process simulator."""
    sim = create_sim_app(SimSettings(sim_now=FIXED_NOW, **sim_kw))
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=sim), base_url="http://sim")


class McpCalls:
    """Opens an in-memory MCP client per call.

    pytest-asyncio sets up and tears down async fixtures in different tasks, which anyio's
    cancel scopes (inside ``Client``) reject; a client per call stays within one task.
    """

    def __init__(self, server: Any) -> None:
        self.server = server

    async def call_tool(
        self, name: str, args: dict[str, Any] | None = None, meta: Any = None
    ) -> Any:
        async with Client(self.server) as c:
            return await c.call_tool(name, args or {}, meta=meta)

    async def list_tools(self) -> Any:
        async with Client(self.server) as c:
            return await c.list_tools()


@pytest.fixture
def mcp_client(mcp_settings: Settings) -> McpCalls:
    """MCP client -> MCP server -> in-process simulator (pinned SIM_NOW), all in memory."""
    return McpCalls(build_server(mcp_settings, http_client=sim_http_client()))


SIM_TOKEN = "sim-secret-token-123"


def e2e_stack(
    sim_faults: str = "", sim_now: datetime = FIXED_NOW
) -> Iterator[tuple[str, Settings]]:
    """Simulator and MCP server, each in uvicorn on a free port; yields (mcp_url, mcp_settings)."""
    sim = create_sim_app(SimSettings(sim_now=sim_now, api_token=SIM_TOKEN, faults=sim_faults))
    for sim_base in serve(sim, health="/health"):
        settings = Settings(  # type: ignore[call-arg]
            mcp_server_token=MCP_TOKEN,
            alarm_api_base_url=sim_base,
            alarm_api_token=SIM_TOKEN,
            _env_file=None,
        )
        for mcp_base in serve(create_app(settings)):
            yield f"{mcp_base}/mcp", settings


@pytest.fixture
def e2e() -> Iterator[tuple[str, Settings]]:
    yield from e2e_stack()


@pytest.fixture
def e2e_faulty() -> Iterator[tuple[str, Settings]]:
    yield from e2e_stack(sim_faults="priority:503")

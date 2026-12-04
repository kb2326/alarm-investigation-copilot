"""Fixtures for MCP server tests: a uvicorn-hosted server on a free port."""

import socket
import threading
import time
from collections.abc import Iterator
from typing import Any

import httpx2
import pytest
import uvicorn
from alarm_mcp.app import create_app
from alarm_mcp.settings import Settings

MCP_TOKEN = "test-mcp-token"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


def serve(app: Any) -> Iterator[str]:
    """Run an ASGI app with uvicorn in a thread; yield its base URL."""
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx2.get(f"{base}/healthz", timeout=0.5).status_code < 500:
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

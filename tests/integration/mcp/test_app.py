import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from tests.integration.mcp.conftest import MCP_TOKEN


def test_healthz_needs_no_token(mcp_http: str) -> None:
    r = httpx2.get(f"{mcp_http}/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_mcp_without_token_is_401(mcp_http: str) -> None:
    r = httpx2.post(f"{mcp_http}/mcp", json={})
    assert r.status_code == 401 and r.json() == {"error": "unauthorized"}


def test_mcp_with_wrong_or_non_ascii_token_is_401(mcp_http: str) -> None:
    for value in (
        b"Bearer wrong",
        b"Bearer \xe9",
        b"Basic " + MCP_TOKEN.encode(),
        MCP_TOKEN.encode(),
    ):
        r = httpx2.post(f"{mcp_http}/mcp", json={}, headers={b"Authorization": value})
        assert r.status_code == 401, value


async def test_mcp_with_token_lists_tools(mcp_http: str) -> None:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {MCP_TOKEN}"})
    async with Client(streamable_http_client(f"{mcp_http}/mcp", http_client=http)) as c:
        tools = await c.list_tools()
    assert "search_assets" in {t.name for t in tools.tools}

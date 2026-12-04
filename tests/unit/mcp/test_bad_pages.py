"""A malformed upstream page maps to bad_response, never to a crash."""

from typing import Any

import httpx2
from alarm_mcp.server import build_server
from alarm_mcp.settings import Settings
from mcp.client import Client

from ._http import Script, ok


async def test_page_without_pagination_keys_is_bad_response() -> None:
    script = Script([ok({"data": [], "pagination": {}})])
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(script), base_url="http://api")
    server = build_server(Settings(mcp_server_token="x", _env_file=None), http_client=http)  # type: ignore[call-arg]
    async with Client(server) as c:
        r: Any = await c.call_tool("list_alarms", {})
    assert (
        r.is_error
        and r.content[0].text == "Alarm API returned an unexpected response for list_alarms"
    )
    assert r.meta["upstream"][0]["path"] == "/alarms"

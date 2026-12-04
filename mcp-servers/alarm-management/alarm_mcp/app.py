"""HTTP app: the SDK's streamable-HTTP app behind a bearer-token check, plus /healthz."""

import secrets

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from obs import configure_logging
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .server import build_server
from .settings import Settings

PUBLIC_PATHS = frozenset({"/healthz"})


class BearerAuth:
    """Require ``Authorization: Bearer <MCP_SERVER_TOKEN>`` on every path except /healthz."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] not in PUBLIC_PATHS:
            given = dict(scope["headers"]).get(b"authorization", b"")
            # Compare bytes: compare_digest raises on non-ASCII str (a 500 instead of a 401).
            if not secrets.compare_digest(given, self._expected):
                await JSONResponse({"error": "unauthorized"}, status_code=401)(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def healthz(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def create_app(settings: Settings, server: MCPServer | None = None) -> ASGIApp:
    configure_logging("alarm-mcp", settings.log_level)
    server = server or build_server(settings)
    server.custom_route("/healthz", methods=["GET"])(healthz)
    inner = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=settings.mcp_allowed_hosts
        ),
    )
    return BearerAuth(inner, settings.mcp_server_token.get_secret_value())

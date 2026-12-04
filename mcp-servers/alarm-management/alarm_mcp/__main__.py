"""Run the MCP server on its own: ``python -m alarm_mcp`` (endpoint /mcp, health /healthz)."""

import uvicorn

from .app import create_app
from .settings import Settings


def main() -> None:
    settings = Settings()  # values come from the environment (MCP_SERVER_TOKEN is required)
    uvicorn.run(
        create_app(settings), host=settings.mcp_host, port=settings.mcp_port, log_config=None
    )


if __name__ == "__main__":
    main()

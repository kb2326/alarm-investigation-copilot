"""``python -m copilot``: run the chat API (port 8080)."""

import uvicorn

from .api.app import create_app
from .settings import BackendSettings


def main() -> None:
    settings = BackendSettings()
    # log_config=None: keep the JSON logging that create_app configured.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_config=None)


if __name__ == "__main__":
    main()

"""``python -m rag.retrieval``: run the retrieval service (builds the index on first start)."""

import uvicorn

from ..settings import RagSettings
from .app import create_app


def main() -> None:
    settings = RagSettings()
    # log_config=None: keep the JSON logging that create_app configured.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_config=None)


if __name__ == "__main__":
    main()

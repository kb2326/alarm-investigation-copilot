"""Real services for the tool-source tests: simulator + MCP server, and the retrieval service."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alarm_mcp.settings import Settings

from rag.ingestion.index import build_index
from rag.retrieval.app import create_app as create_rag_app
from rag.settings import RagSettings
from rag.tests.conftest import DOCS, MODELS, FakeEmbedder
from tests.integration.mcp.conftest import e2e_stack, serve


@pytest.fixture
def mcp_stack() -> Iterator[tuple[str, Settings]]:
    yield from e2e_stack()


@pytest.fixture(scope="module")
def retrieval_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    index_dir: Path = tmp_path_factory.mktemp("rag-idx")
    fake = FakeEmbedder()
    build_index(DOCS, index_dir, fake)
    settings = RagSettings(docs_dir=DOCS, index_dir=index_dir, model_cache=MODELS, _env_file=None)  # type: ignore[call-arg]
    yield from serve(create_rag_app(settings, embedder=fake), health="/health")

"""All real services for the acceptance test: simulator + MCP server (pinned SIM_NOW) and the
retrieval service over the real corpus with the real embedding model."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alarm_mcp.settings import Settings

from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import build_index
from rag.retrieval.app import create_app as create_rag_app
from rag.settings import RagSettings
from rag.tests.conftest import DOCS, MODELS
from tests.integration.mcp.conftest import e2e_stack, serve


@pytest.fixture
def mcp_stack() -> Iterator[tuple[str, Settings]]:
    yield from e2e_stack()


@pytest.fixture(scope="module")
def retrieval_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    s = RagSettings(_env_file=None)  # type: ignore[call-arg]
    embedder = FastEmbedder(s.embed_model, MODELS, s.query_prefix)
    index_dir: Path = tmp_path_factory.mktemp("rag-e2e")
    build_index(DOCS, index_dir, embedder)
    settings = RagSettings(docs_dir=DOCS, index_dir=index_dir, model_cache=MODELS, _env_file=None)  # type: ignore[call-arg]
    yield from serve(create_rag_app(settings, embedder=embedder), health="/health")

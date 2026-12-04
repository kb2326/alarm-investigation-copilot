"""Shared RAG fixtures: one real embedder and one index built from the real corpus per session."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import Manifest, build_index
from rag.settings import RagSettings

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "rag" / "documents"
MODELS = ROOT / "var" / "models"


class FakeEmbedder:
    """Deterministic stand-in where the vectors don't matter (e.g. rebuild triggers)."""

    def __init__(self, name: str = "fake-model", dim: int = 384) -> None:
        self.name, self.dim = name, dim

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(len(t) % 7 + 1)] + [0.0] * (self.dim - 1) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0] + [0.0] * (self.dim - 1)


@pytest.fixture(scope="session")
def embedder() -> FastEmbedder:
    s = RagSettings(_env_file=None)  # type: ignore[call-arg]
    return FastEmbedder(s.embed_model, MODELS, s.query_prefix)


@pytest.fixture(scope="session")
def built_index(
    tmp_path_factory: pytest.TempPathFactory, embedder: FastEmbedder
) -> tuple[Path, Manifest]:
    index_dir = tmp_path_factory.mktemp("rag-index")
    return index_dir, build_index(DOCS, index_dir, embedder)

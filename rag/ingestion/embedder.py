"""Text embeddings with fastembed (ONNX on CPU, no torch, no API key)."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol


class Embedder(Protocol):
    name: str

    @property
    def dim(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedder:
    """fastembed model; ``query_prefix`` (BGE's retrieval instruction) goes on queries only,
    because fastembed's own ``query_embed`` passes text through unchanged."""

    def __init__(self, model_name: str, cache_dir: Path, query_prefix: str = "") -> None:
        self.name = model_name
        self._cache_dir = cache_dir
        self._query_prefix = query_prefix
        self._model: Any = None
        self._dim: int | None = None

    def _load(self) -> Any:
        if self._model is None:
            from fastembed import TextEmbedding  # imported lazily: loading the model is slow

            self._cache_dir.mkdir(parents=True, exist_ok=True)
            self._model = TextEmbedding(self.name, cache_dir=str(self._cache_dir))
        return self._model

    @property
    def dim(self) -> int:
        if self._dim is None:
            self._dim = len(self.embed_documents(["dimension probe"])[0])
        return self._dim

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(x) for x in v] for v in self._load().embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([f"{self._query_prefix}{text}"])[0]

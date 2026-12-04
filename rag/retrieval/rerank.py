"""Optional second stage: a cross-encoder reads the query and each candidate together and
reorders the fused candidates. Enabled with RAG_RERANKER=cross-encoder; whether it is on by
default is decided by the eval set (docs/rag-design.md)."""

from dataclasses import replace
from pathlib import Path
from typing import Any

from ..settings import RagSettings
from .search import Hit, Reranker


class CrossEncoderReranker:
    def __init__(self, model_name: str, cache_dir: Path) -> None:
        self.name = model_name
        self._cache_dir = cache_dir
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder  # slow import

            self._cache_dir.mkdir(parents=True, exist_ok=True)
            self._model = TextCrossEncoder(self.name, cache_dir=str(self._cache_dir))
        return self._model

    def rerank(self, query: str, hits: list[Hit]) -> list[Hit]:
        if not hits:
            return hits
        scores = list(self._load().rerank(query, [h.row["text"] for h in hits]))
        scored = [replace(h, rerank=float(s)) for h, s in zip(hits, scores, strict=True)]
        return sorted(scored, key=lambda h: h.rerank or 0.0, reverse=True)


def make_reranker(settings: RagSettings) -> Reranker | None:
    if settings.reranker == "none":
        return None
    if settings.reranker == "cross-encoder":
        return CrossEncoderReranker(settings.rerank_model, settings.model_cache)
    raise ValueError(f"RAG_RERANKER must be 'none' or 'cross-encoder', not {settings.reranker!r}")

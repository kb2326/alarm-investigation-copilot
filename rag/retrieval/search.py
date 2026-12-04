"""Hybrid retrieval: BM25 + vector search fused with RRF (k=60), metadata prefilters,
optional reranking, an asset boost, a relevance cut and a confidence flag."""

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Protocol

from lancedb.rerankers import RRFReranker

from ..ingestion.embedder import Embedder
from ..ingestion.index import open_index_table
from ..settings import RagSettings
from .injection import find_injection
from .models import Passage, Scores, SearchFilters, SearchRequest, SearchResponse

RRF_K = 60  # Cormack et al. 2009; LanceDB, Elasticsearch and Azure default
CANDIDATES = 20  # fused candidates considered before the cut / rerank
ASSET_BOOST = 0.001  # tie-break for passages that name the requested asset
NO_MATCH = "no passage matched the query closely enough"
NO_DOCS = "no documents match the filters"


@dataclass(frozen=True)
class Hit:
    row: dict[str, Any]
    relevance: float
    distance: float | None
    bm25: float | None
    rerank: float | None = None


class Reranker(Protocol):
    name: str

    def rerank(self, query: str, hits: list[Hit]) -> list[Hit]: ...


def _quote(value: str) -> str:
    # Values are pattern-validated before they get here; doubling quotes is a second guard.
    return "'" + value.replace("'", "''") + "'"


def where_clause(f: SearchFilters, types_of: dict[str, set[str]] | None = None) -> str | None:
    """SQL prefilter. An asset filter matches the asset's id, its type(s) and plant-wide
    (``general``) documents (spec §6.3). With only an id, the types come from ``types_of``,
    learned from the documents that name that asset."""
    parts = []
    if f.doc_types:
        parts.append(f"doc_type IN ({', '.join(_quote(t) for t in f.doc_types)})")
    if f.asset_id or f.asset_type:
        types = {f.asset_type} if f.asset_type else set()
        if f.asset_id and not f.asset_type:
            types |= (types_of or {}).get(f.asset_id, set())
        scope = ["array_has(asset_types, 'general')"]
        if f.asset_id:
            scope.append(f"array_has(asset_ids, {_quote(f.asset_id)})")
        scope += [f"array_has(asset_types, {_quote(t)})" for t in sorted(types)]
        parts.append("(" + " OR ".join(scope) + ")")
    return " AND ".join(parts) or None


def asset_types_by_id(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    """Map each asset id to the asset types of the documents that name it."""
    out: dict[str, set[str]] = {}
    for r in rows:
        for asset_id in r["asset_ids"]:
            out.setdefault(asset_id, set()).update(t for t in r["asset_types"] if t != "general")
    return out


def fts_text(query: str) -> str:
    """Keyword-search text without query-syntax characters (quotes, colons, operators)."""
    return re.sub(r"[^\w\s-]", " ", query).strip() or query


def is_relevant(hit: Hit, settings: RagSettings) -> bool:
    """Close in meaning, or a strong keyword match.

    A stray shared word ("team") gives a weak BM25 score, so keyword evidence alone needs
    ``min_keyword_score``; exact alarm names and asset ids score well above it.
    """
    close = hit.distance is not None and hit.distance <= settings.max_distance
    strong_keywords = hit.bm25 is not None and hit.bm25 >= settings.min_keyword_score
    return close or strong_keywords


def is_low_confidence(top: Hit, settings: RagSettings) -> bool:
    """Confident only if the top passage is close in meaning or a strong keyword match.
    (A weak stray keyword hit is not evidence; the spec's "no BM25 hit" wording let it pass.)"""
    close = top.distance is not None and top.distance <= settings.confident_distance
    strong_keywords = top.bm25 is not None and top.bm25 >= settings.min_keyword_score
    return not (close or strong_keywords)


class Searcher:
    def __init__(
        self,
        index_dir: Path,
        embedder: Embedder,
        settings: RagSettings,
        reranker: Reranker | None = None,
    ) -> None:
        self._table = open_index_table(index_dir)
        rows = self._table.to_arrow().select(["asset_ids", "asset_types"]).to_pylist()
        self._types_of = asset_types_by_id(rows)
        self._embedder = embedder
        self._settings = settings
        self._reranker = reranker

    def candidates(self, req: SearchRequest) -> list[Hit]:
        # search(query_type="hybrid") returns a hybrid builder; its static type is the base class.
        builder: Any = self._table.search(
            query_type="hybrid", vector_column_name="vector", fts_columns="index_text"
        )
        query: Any = (
            builder.vector(self._embedder.embed_query(req.query))
            .text(fts_text(req.query))
            .distance_type("cosine")
            .rerank(RRFReranker(K=RRF_K, return_score="all"))
        )
        where = where_clause(req.filters, self._types_of)
        if where:
            query = query.where(where, prefilter=True)
        rows = query.limit(max(req.k, CANDIDATES)).to_list()
        return [Hit(row=r, relevance=float(r["_relevance_score"]), distance=r.get("_distance"),
                    bm25=r.get("_score")) for r in rows]  # fmt: skip

    def search(self, req: SearchRequest) -> SearchResponse:
        hits = self.candidates(req)
        if not hits:
            where = where_clause(req.filters, self._types_of)
            empty_scope = where is not None and self._table.count_rows(where) == 0
            return SearchResponse(results=[], low_confidence=True,
                                  reason=NO_DOCS if empty_scope else NO_MATCH)  # fmt: skip
        if self._reranker is not None:
            hits = self._reranker.rerank(req.query, hits)
        elif req.filters.asset_id:
            boosted = [replace(h, relevance=h.relevance + ASSET_BOOST)
                       if req.filters.asset_id in h.row["text"] else h for h in hits]  # fmt: skip
            hits = sorted(boosted, key=lambda h: h.relevance, reverse=True)
        relevant = [h for h in hits if is_relevant(h, self._settings)][: req.k]
        if not relevant:
            return SearchResponse(results=[], low_confidence=True, reason=NO_MATCH)
        return SearchResponse(
            results=[self._passage(h) for h in relevant],
            low_confidence=is_low_confidence(relevant[0], self._settings),
        )

    @staticmethod
    def _passage(h: Hit) -> Passage:
        r = h.row
        # Re-screen at query time (defence in depth): the stored flag came from ingestion.
        suspicious = bool(r["suspicious"]) or bool(
            find_injection(f"{r['section_path']}\n{r['text']}")
        )
        return Passage(
            chunk_id=r["chunk_id"], source=r["source"], doc_id=r["doc_id"], title=r["title"],
            doc_type=r["doc_type"], section_path=r["section_path"], revision=r["revision"],
            effective_date=r["effective_date"], asset_types=list(r["asset_types"]),
            asset_ids=list(r["asset_ids"]), text=r["text"], score=h.relevance,
            scores=Scores(relevance=h.relevance, distance=h.distance, bm25=h.bm25, rerank=h.rerank),
            suspicious=suspicious,
        )  # fmt: skip

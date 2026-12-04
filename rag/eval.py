"""Retrieval evaluation: document-level Recall@k and MRR over the labelled query set.

``python -m rag.eval`` prints the metrics for the current settings, plus per-query ranks and the
top distance and keyword score, which is what the thresholds are calibrated from.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .retrieval.models import SearchFilters, SearchRequest
from .retrieval.search import Searcher


@dataclass(frozen=True)
class QueryResult:
    query: str
    relevant: tuple[str, ...]
    rank: int | None  # 1-based rank of the first relevant document; None if not returned
    returned: int
    top_distance: float | None
    top_bm25: float | None


@dataclass(frozen=True)
class EvalReport:
    recall_at_5: float
    recall_at_10: float
    mrr: float
    per_query: list[QueryResult]


def load_queries(path: Path) -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def evaluate(searcher: Searcher, queries: list[dict[str, Any]], k: int = 10) -> EvalReport:
    results = []
    for q in queries:
        req = SearchRequest(query=q["query"], k=k, filters=SearchFilters(**q.get("filters", {})))
        resp = searcher.search(req)
        # Rank by distinct documents, in result order.
        docs: list[str] = []
        for p in resp.results:
            if p.doc_id not in docs:
                docs.append(p.doc_id)
        relevant = tuple(q["relevant_doc_ids"])
        rank = next((i + 1 for i, d in enumerate(docs) if d in relevant), None)
        top = resp.results[0].scores if resp.results else None
        results.append(
            QueryResult(
                query=q["query"],
                relevant=relevant,
                rank=rank,
                returned=len(resp.results),
                top_distance=top.distance if top else None,
                top_bm25=top.bm25 if top else None,
            )
        )
    scored = [r for r in results if r.relevant]
    n = len(scored) or 1
    return EvalReport(
        recall_at_5=sum(1 for r in scored if r.rank is not None and r.rank <= 5) / n,
        recall_at_10=sum(1 for r in scored if r.rank is not None and r.rank <= 10) / n,
        mrr=sum(1 / r.rank for r in scored if r.rank is not None) / n,
        per_query=results,
    )


def heldout_flag_rate(searcher: Searcher, queries: list[dict[str, Any]]) -> float:
    """Share of held-out (unsupported) queries answered with no results or low_confidence."""
    flagged = 0
    for q in queries:
        resp = searcher.search(SearchRequest(query=q["query"]))
        flagged += not resp.results or resp.low_confidence
    return flagged / (len(queries) or 1)


def main() -> None:
    import time

    from .ingestion.embedder import FastEmbedder
    from .ingestion.index import ensure_index
    from .retrieval.rerank import make_reranker
    from .settings import RagSettings

    settings = RagSettings()
    embedder = FastEmbedder(settings.embed_model, settings.model_cache, settings.query_prefix)
    ensure_index(settings, embedder)
    queries = load_queries(Path("rag/tests/eval/queries.yaml"))
    for label in ("none", "cross-encoder"):
        reranker = make_reranker(settings.model_copy(update={"reranker": label}))
        searcher = Searcher(settings.index_dir, embedder, settings, reranker)
        searcher.search(SearchRequest(query="warm up"))  # load models before timing
        started = time.perf_counter()
        rep = evaluate(searcher, queries)
        ms = (time.perf_counter() - started) * 1000 / len(queries)
        print(
            f"[reranker={label}] Recall@5 {rep.recall_at_5:.3f}  MRR {rep.mrr:.3f}  "
            f"{ms:.0f} ms/query"
        )
    heldout = load_queries(Path("rag/tests/eval/heldout.yaml"))
    rate = heldout_flag_rate(Searcher(settings.index_dir, embedder, settings), heldout)
    print(f"held-out (never used for calibration): {rate:.0%} flagged empty/low_confidence")
    report = evaluate(Searcher(settings.index_dir, embedder, settings),
                      load_queries(Path("rag/tests/eval/queries.yaml")))  # fmt: skip
    print(
        f"Recall@5 {report.recall_at_5:.3f}  "
        f"Recall@10 {report.recall_at_10:.3f}  MRR {report.mrr:.3f}"
    )
    for r in report.per_query:
        dist = f"{r.top_distance:.3f}" if r.top_distance is not None else "  -  "
        bm25 = f"{r.top_bm25:.2f}" if r.top_bm25 is not None else "  -  "
        print(f"rank={r.rank!s:>4}  n={r.returned:>2}  dist={dist}  bm25={bm25}  {r.query}")


if __name__ == "__main__":
    main()

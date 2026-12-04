"""Retrieval quality gates over the labelled eval set (written before the corpus)."""

from pathlib import Path

import pytest

from rag.eval import evaluate, load_queries
from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import Manifest
from rag.retrieval.search import Searcher
from rag.settings import RagSettings

from .conftest import ROOT


@pytest.fixture(scope="module")
def report(built_index: tuple[Path, Manifest], embedder: FastEmbedder):  # type: ignore[no-untyped-def]
    searcher = Searcher(built_index[0], embedder, RagSettings(_env_file=None))  # type: ignore[call-arg]
    return evaluate(searcher, load_queries(ROOT / "rag/tests/eval/queries.yaml"))


def test_eval_gates(report) -> None:  # type: ignore[no-untyped-def]
    misses = [
        q.query for q in report.per_query if (q.relevant and q.rank is None) or (q.rank or 99) > 5
    ]
    assert report.recall_at_5 >= 0.90, misses
    assert report.mrr >= 0.75, misses


def test_off_topic_queries_return_nothing(report) -> None:  # type: ignore[no-untyped-def]
    off = [q for q in report.per_query if not q.relevant]
    assert len(off) >= 3 and all(q.returned == 0 for q in off), [(q.query, q.returned) for q in off]


def test_heldout_unsupported_queries_are_mostly_flagged(
    built_index: tuple[Path, Manifest], embedder: FastEmbedder
) -> None:
    """Held-out set, never used for calibration. Measured untuned at 10/12 flagged (empty or
    low_confidence); misses are near-domain questions ("turbine overspeed trip test"). This is
    a regression guard, not a target to tune for."""
    from rag.eval import heldout_flag_rate

    searcher = Searcher(built_index[0], embedder, RagSettings(_env_file=None))  # type: ignore[call-arg]
    rate = heldout_flag_rate(searcher, load_queries(ROOT / "rag/tests/eval/heldout.yaml"))
    assert rate >= 0.75, rate

"""docs/rag-examples.md (RAG-12) must show what the index really returns for its queries."""

import re
from pathlib import Path

from rag.examples import EXAMPLES
from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import Manifest
from rag.retrieval.search import Searcher
from rag.settings import RagSettings

from .conftest import ROOT


def test_examples_doc_matches_index(
    built_index: tuple[Path, Manifest], embedder: FastEmbedder
) -> None:
    doc = (ROOT / "docs" / "rag-examples.md").read_text(encoding="utf-8")
    sections = re.split(r"^### Example \d+", doc, flags=re.MULTILINE)[1:]
    assert len(sections) == len(EXAMPLES)
    searcher = Searcher(built_index[0], embedder, RagSettings(_env_file=None))  # type: ignore[call-arg]
    for section, example in zip(sections, EXAMPLES, strict=True):
        assert example.query in section
        got = [p.chunk_id for p in searcher.search(example).results]
        shown = re.findall(r"`([A-Z]{2,3}-[A-Z]{2,4}-\d{3}#[a-z0-9-]+)`", section)
        assert shown == got, (example.query, shown, got)


def test_render_produces_every_example_with_citation(
    built_index: tuple[Path, Manifest], embedder: FastEmbedder
) -> None:
    from rag.examples import render

    searcher = Searcher(built_index[0], embedder, RagSettings(_env_file=None))  # type: ignore[call-arg]
    out = render(searcher)
    assert out.count("### Example") == len(EXAMPLES)
    assert "Citation: `[OP-BFP-003 rev C" in out or "Citation: `[MM-BFP-010 rev B" in out
    assert "No passages returned" in out  # the off-topic example
    assert "| True |" in out  # the planted passage is shown as suspicious

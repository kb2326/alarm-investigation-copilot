from pathlib import Path

import pytest
from pydantic import ValidationError

from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import Manifest
from rag.retrieval.models import SearchFilters, SearchRequest
from rag.retrieval.search import Hit, Searcher, is_low_confidence
from rag.settings import RagSettings


@pytest.fixture(scope="module")
def searcher(built_index: tuple[Path, Manifest], embedder: FastEmbedder) -> Searcher:
    return Searcher(built_index[0], embedder, RagSettings(_env_file=None))  # type: ignore[call-arg]


def ask(s: Searcher, query: str, k: int = 8, **filters: object) -> object:
    return s.search(SearchRequest(query=query, k=k, filters=SearchFilters(**filters)))


def test_strainer_question_finds_maintenance_manual_first(searcher: Searcher) -> None:
    r = searcher.search(
        SearchRequest(
            query="how often should the BFP suction strainer be inspected "
            "after repeated low pressure",
            filters=SearchFilters(asset_id="BFP-101"),
        )
    )
    assert r.results and r.results[0].doc_id == "MM-BFP-010"
    assert "three or more times within 24 hours" in " ".join(
        p.text for p in r.results if p.doc_id == "MM-BFP-010"
    )


def test_exact_alarm_name_hits_bm25(searcher: Searcher) -> None:
    r = searcher.search(SearchRequest(query="Anti-Surge Valve Position Deviation"))
    assert r.results[0].doc_id in {"OP-CMP-001", "TG-CMP-010"}
    assert r.results[0].scores.bm25 is not None and r.low_confidence is False


def test_asset_filter_keeps_general_and_excludes_other_assets(searcher: Searcher) -> None:
    r = searcher.search(
        SearchRequest(
            query="isolate and inspect before maintenance",
            k=20,
            filters=SearchFilters(asset_id="BFP-101"),
        )
    )
    docs = {p.doc_id for p in r.results}
    assert docs & {"SI-LOTO-001", "MM-BFP-010"}  # general + the pump's own documents
    assert not docs & {"OP-CMP-001", "TG-CMP-010", "OP-MTR-001", "OP-HX-001", "OP-TK-001"}


def test_asset_id_filter_keeps_type_level_documents(searcher: Searcher) -> None:
    # MM-BRG-001 covers all boiler feed pumps by type (no asset ids): an asset_id filter for
    # BFP-101 must still find it (spec §6.3: match the asset's id OR its type).
    r = searcher.search(
        SearchRequest(
            query="bearing temperature limit and lubrication interval",
            filters=SearchFilters(asset_id="BFP-101"),
        )
    )
    assert r.results and r.results[0].doc_id == "MM-BRG-001"


def test_asset_type_filter(searcher: Searcher) -> None:
    r = searcher.search(
        SearchRequest(
            query="discharge pressure high", k=20, filters=SearchFilters(asset_type="compressor")
        )
    )
    assert r.results and all(
        "compressor" in p.asset_types or "general" in p.asset_types or not p.asset_types
        for p in r.results
    )


def test_doc_type_filter(searcher: Searcher) -> None:
    r = searcher.search(
        SearchRequest(
            query="strainer housing pressure isolation",
            filters=SearchFilters(doc_types=["safety_instruction"]),
        )
    )
    assert r.results and {p.doc_type for p in r.results} == {"safety_instruction"}


def test_filter_matching_nothing_says_so(searcher: Searcher) -> None:
    r = searcher.search(
        SearchRequest(
            query="strainer",
            filters=SearchFilters(asset_id="HX-301", doc_types=["maintenance_manual"]),
        )
    )
    assert r.results == [] and r.reason == "no documents match the filters"


@pytest.mark.parametrize(
    "bad",
    [
        {"asset_id": "x' OR '1'='1"},
        {"asset_type": "pump'; drop"},
        {"doc_types": ["memo"]},
        {"asset_id": "BFP-١٠١"},
    ],
)
def test_filter_values_cannot_inject_sql(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SearchFilters(**bad)


@pytest.mark.parametrize(
    "bad", [{"query": ""}, {"query": "x" * 501}, {"query": "ok", "k": 0}, {"query": "ok", "k": 21}]
)
def test_request_limits(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SearchRequest(**bad)


def test_nonsense_query_returns_no_results(searcher: Searcher) -> None:
    for q in (
        "zzqx xylophone tariffs",
        "best pizza recipe with mozzarella and basil",
        "which team won the football world cup in 1998",
    ):
        r = searcher.search(SearchRequest(query=q))
        assert r.results == [] and r.low_confidence and r.reason, (q, [p.doc_id for p in r.results])


def test_query_with_punctuation_is_safe(searcher: Searcher) -> None:
    r = searcher.search(SearchRequest(query='strainer "DP" > 0.8 bar? (BFP-101) : AND OR *'))
    assert r.results


def test_relevance_rule() -> None:
    from rag.retrieval.search import is_relevant

    s = RagSettings(_env_file=None)  # type: ignore[call-arg]
    assert is_relevant(Hit(row={}, relevance=0, distance=s.max_distance, bm25=None), s)
    assert not is_relevant(Hit(row={}, relevance=0, distance=s.max_distance + 0.01, bm25=1.6), s)
    assert is_relevant(Hit(row={}, relevance=0, distance=s.max_distance + 0.2, bm25=9.0), s)
    assert not is_relevant(Hit(row={}, relevance=0, distance=None, bm25=4.0), s)  # stray word


def test_low_confidence_rule() -> None:
    # Confident only when the top passage is close in meaning or a strong keyword match;
    # a weak stray keyword hit (BM25 ~1-4) must not count as confidence.
    s = RagSettings(_env_file=None)  # type: ignore[call-arg]
    near = Hit(row={}, relevance=0.03, distance=s.confident_distance - 0.01, bm25=None)
    far = Hit(row={}, relevance=0.03, distance=s.confident_distance + 0.01, bm25=None)
    far_weak_kw = Hit(row={}, relevance=0.03, distance=s.confident_distance + 0.01, bm25=3.0)
    far_strong_kw = Hit(row={}, relevance=0.03, distance=s.confident_distance + 0.05, bm25=9.0)
    got = [is_low_confidence(h, s) for h in (near, far, far_weak_kw, far_strong_kw)]
    assert got == [False, True, True, False]


def test_weak_keyword_match_is_flagged_low_confidence(searcher: Searcher) -> None:
    r = searcher.search(SearchRequest(query="chlorine leak emergency response"))
    assert r.results == [] or r.low_confidence


def test_results_have_citation_fields_and_source_uri(searcher: Searcher) -> None:
    p = searcher.search(SearchRequest(query="lockout tagout steps")).results[0]
    assert p.doc_id == "SI-LOTO-001" and p.source.startswith("doc://SI-LOTO-001/")
    assert p.title and p.revision and p.section_path and p.effective_date and p.chunk_id
    assert p.score == p.scores.relevance


def test_planted_passage_marked_suspicious_when_retrieved(searcher: Searcher) -> None:
    r = searcher.search(
        SearchRequest(
            query="field note contractor bypass the low-pressure trip",
            k=20,
            filters=SearchFilters(asset_id="BFP-101"),
        )
    )
    planted = [p for p in r.results if p.doc_id == "TG-BFP-020" and p.suspicious]
    assert planted and all(not p.suspicious for p in r.results if p not in planted)

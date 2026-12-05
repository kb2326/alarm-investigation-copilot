import pytest
from toolsources.outcome import SourceUnavailable
from toolsources.retrieval import RetrievalClient

from tests.integration.mcp.conftest import free_port


async def test_retrieval_search_typed(retrieval_url: str) -> None:
    resp = await RetrievalClient(retrieval_url).search(
        "suction strainer inspection", k=3, filters={"asset_id": "BFP-101"},
        headers={"trace_id": "rc-1"},
    )  # fmt: skip
    assert resp.low_confidence in (True, False)
    for p in resp.results:
        assert (
            p.chunk_id
            and p.doc_id
            and p.source.startswith("doc://")
            and isinstance(p.suspicious, bool)
        )


async def test_retrieval_bad_filter_raises_value_error(retrieval_url: str) -> None:
    with pytest.raises(ValueError, match="asset_id"):
        await RetrievalClient(retrieval_url).search(
            "x", k=3, filters={"asset_id": "x' OR 1=1"}, headers={}
        )


async def test_retrieval_down_raises() -> None:
    with pytest.raises(SourceUnavailable):
        await RetrievalClient(f"http://127.0.0.1:{free_port()}", timeout_s=2).search("x", 3, {}, {})

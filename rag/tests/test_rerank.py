from rag.retrieval.rerank import CrossEncoderReranker, make_reranker
from rag.retrieval.search import Hit
from rag.settings import RagSettings

from .conftest import MODELS


def test_reranker_orders_by_cross_encoder_score() -> None:
    r = CrossEncoderReranker("Xenova/ms-marco-MiniLM-L-6-v2", MODELS)
    distractor = Hit(
        row={"text": "The cooling tower fan vibration alarm chatters near its limit."},
        relevance=0.033,
        distance=0.3,
        bm25=None,
    )
    answer = Hit(
        row={
            "text": "If low discharge pressure recurs three or more times within 24 hours, "
            "inspect and clean the suction strainer."
        },
        relevance=0.016,
        distance=0.3,
        bm25=None,
    )
    out = r.rerank("when must the suction strainer be cleaned", [distractor, answer])
    assert out[0] is not distractor and out[0].row is answer.row
    assert out[0].rerank is not None and out[0].rerank > (out[1].rerank or 0)


def test_none_setting_returns_no_reranker() -> None:
    assert make_reranker(RagSettings(reranker="none", _env_file=None)) is None  # type: ignore[call-arg]
    made = make_reranker(RagSettings(reranker="cross-encoder", model_cache=MODELS, _env_file=None))  # type: ignore[call-arg]
    assert isinstance(made, CrossEncoderReranker)


def test_default_is_no_reranker_as_measured() -> None:
    # Measured on the eval set (docs/rag-design.md): none -> MRR 0.913 at 38 ms/query;
    # cross-encoder -> MRR 0.869 at ~2.2 s/query. The default follows the numbers.
    assert RagSettings(_env_file=None).reranker == "none"  # type: ignore[call-arg]

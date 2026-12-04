import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rag.ingestion.embedder import FastEmbedder
from rag.ingestion.index import Manifest, build_index, read_manifest
from rag.retrieval.app import create_app
from rag.settings import RagSettings

from .conftest import DOCS, MODELS, FakeEmbedder


def settings_for(index_dir: Path) -> RagSettings:
    return RagSettings(docs_dir=DOCS, index_dir=index_dir, model_cache=MODELS, _env_file=None)  # type: ignore[call-arg]


@pytest.fixture(scope="module")
def client(built_index: tuple[Path, Manifest], embedder: FastEmbedder) -> Iterator[TestClient]:
    with TestClient(create_app(settings_for(built_index[0]), embedder=embedder)) as c:
        yield c


def test_health_reports_index(client: TestClient, built_index: tuple[Path, Manifest]) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["docs"] == 16
    assert body["chunks"] == built_index[1].chunk_count
    assert body["embed_model"] == "BAAI/bge-small-en-v1.5" and body["reranker"] == "none"


def test_search_endpoint_shape(client: TestClient) -> None:
    r = client.post(
        "/search",
        json={
            "query": "when must the suction strainer be cleaned",
            "k": 3,
            "filters": {"asset_id": "BFP-101"},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"results", "low_confidence", "reason"} and len(body["results"]) <= 3
    p = body["results"][0]
    assert p["doc_id"] == "MM-BFP-010" and p["source"].startswith("doc://MM-BFP-010/")
    assert set(p["scores"]) == {"relevance", "distance", "bm25", "rerank"}


def test_bad_filter_is_422(client: TestClient) -> None:
    r = client.post("/search", json={"query": "x", "filters": {"asset_id": "x' OR '1'='1"}})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    "body", [{"query": ""}, {"query": "x" * 501}, {"query": "ok", "k": 99}, {}]
)
def test_empty_or_long_query_is_422(client: TestClient, body: dict[str, object]) -> None:
    assert client.post("/search", json=body).status_code == 422


def test_trace_header_logged_and_echoed(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    r = client.post(
        "/search",
        json={"query": "lockout tagout"},
        headers={"trace_id": "rag-trace-1", "x-client-id": "backend"},
    )
    assert r.headers["trace_id"] == "rag-trace-1"
    lines = [json.loads(ln) for ln in capsys.readouterr().out.splitlines() if ln.startswith("{")]
    req = [e for e in lines if e.get("event") == "request" and e.get("path") == "/search"]
    assert req and req[-1]["trace_id"] == "rag-trace-1" and req[-1]["client_id"] == "backend"


def test_service_rebuilds_stale_index_on_start(tmp_path: Path) -> None:
    build_index(DOCS, tmp_path, FakeEmbedder("old-model"))
    with TestClient(create_app(settings_for(tmp_path), embedder=FakeEmbedder("new-model"))) as c:
        assert c.get("/health").json()["embed_model"] == "new-model"
    manifest = read_manifest(tmp_path)
    assert manifest is not None and manifest.embed_model == "new-model"

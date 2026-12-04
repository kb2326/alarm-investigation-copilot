"""Retrieval service: GET /health and POST /search (port 8100)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from obs import configure_logging
from obs.asgi import TraceMiddleware

from ..ingestion.embedder import Embedder, FastEmbedder
from ..ingestion.index import ensure_index
from ..settings import RagSettings
from .models import SearchRequest, SearchResponse
from .rerank import make_reranker
from .search import Reranker, Searcher

log = structlog.get_logger("rag")


def create_app(
    settings: RagSettings | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
) -> FastAPI:
    settings = settings or RagSettings()
    configure_logging("retrieval", settings.log_level)
    embedder = embedder or FastEmbedder(settings.embed_model, settings.model_cache,
                                        settings.query_prefix)  # fmt: skip
    reranker = reranker if reranker is not None else make_reranker(settings)
    state: dict[str, Any] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        manifest, rebuilt = ensure_index(settings, embedder)
        log.info("index_ready", rebuilt=rebuilt, chunks=manifest.chunk_count,
                 corpus_hash=manifest.corpus_hash, embed_model=manifest.embed_model)  # fmt: skip
        state["manifest"] = manifest
        state["searcher"] = Searcher(settings.index_dir, embedder, settings, reranker)
        yield

    app = FastAPI(title="Procedure retrieval service", version="0.1.0", lifespan=lifespan)
    app.add_middleware(TraceMiddleware)

    @app.exception_handler(RequestValidationError)
    async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", "")} for e in exc.errors()]
        body = {"error": {"code": "validation_error", "message": "Invalid request",
                          "details": {"errors": errors}}}  # fmt: skip
        return JSONResponse(status_code=422, content=body)

    @app.get("/health")
    def health() -> JSONResponse:
        manifest = state.get("manifest")
        if manifest is None:
            return JSONResponse(status_code=503, content={"status": "starting"})
        return JSONResponse({
            "status": "ok",
            "docs": manifest.doc_count,
            "chunks": manifest.chunk_count,
            "corpus_hash": manifest.corpus_hash,
            "embed_model": manifest.embed_model,
            "reranker": reranker.name if reranker is not None else "none",
        })  # fmt: skip

    @app.post("/search")
    def search(req: SearchRequest) -> SearchResponse:
        searcher: Searcher = state["searcher"]
        return searcher.search(req)

    return app

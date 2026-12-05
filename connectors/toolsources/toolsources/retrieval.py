"""Client for the retrieval service (POST /search). Keeps its own copy of the response
contract (docs/rag-design.md) so the backend doesn't depend on the RAG package."""

from typing import Any

import httpx2
from pydantic import BaseModel

from .outcome import SourceUnavailable


class PassageOut(BaseModel):
    chunk_id: str
    source: str
    doc_id: str
    title: str
    doc_type: str
    section_path: str
    revision: str
    effective_date: str
    asset_types: list[str]
    asset_ids: list[str]
    text: str
    score: float
    scores: dict[str, float | None]
    suspicious: bool


class RetrievalResponse(BaseModel):
    results: list[PassageOut]
    low_confidence: bool
    reason: str | None = None


class RetrievalClient:
    def __init__(self, base_url: str, timeout_s: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._timeout = timeout_s

    async def search(
        self, query: str, k: int, filters: dict[str, Any], headers: dict[str, str]
    ) -> RetrievalResponse:
        body = {"query": query, "k": k, "filters": {k2: v for k2, v in filters.items() if v}}
        try:
            async with httpx2.AsyncClient(timeout=self._timeout) as http:
                r = await http.post(f"{self.base_url}/search", json=body, headers=headers)
        except httpx2.HTTPError as exc:
            raise SourceUnavailable(f"retrieval service unavailable: {type(exc).__name__}") from exc
        if r.status_code == 422:
            errors = r.json().get("error", {}).get("details", {}).get("errors", [])
            detail = "; ".join(
                f"{'.'.join(map(str, e.get('loc', [])))}: {e.get('msg')}" for e in errors
            )
            raise ValueError(f"invalid search request: {detail or r.text}")
        if r.status_code >= 400:
            raise SourceUnavailable(f"retrieval service error HTTP {r.status_code}")
        return RetrievalResponse.model_validate(r.json())

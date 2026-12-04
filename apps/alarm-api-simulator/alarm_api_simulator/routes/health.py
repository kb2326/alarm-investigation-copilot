"""Liveness endpoint. The only route that needs no bearer token."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "alarm-api-simulator"}

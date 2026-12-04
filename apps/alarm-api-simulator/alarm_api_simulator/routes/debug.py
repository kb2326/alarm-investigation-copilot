"""Test-only probe routes (enabled by Settings.debug_routes) for cross-cutting behaviour."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..auth import require_bearer
from ..faults import fault
from ..timeutil import TimeRange

router = APIRouter(dependencies=[Depends(require_bearer)])


class RangeBody(BaseModel):
    time_range: TimeRange


@router.get("/_probe", dependencies=[Depends(fault("probe"))])
def probe() -> dict[str, bool]:
    return {"ok": True}


@router.post("/_probe/range")
def probe_range(body: RangeBody) -> RangeBody:
    return body

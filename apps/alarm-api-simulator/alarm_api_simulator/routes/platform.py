"""Calculation code and KPI definitions."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request

from ..analytics.calculations import TEMPLATES, calculation_id, run
from ..analytics.kpis import KPI_DEFINITIONS
from ..auth import require_bearer
from ..data.catalog import ASSETS
from ..data.store import AlarmFilter
from ..errors import ApiError
from ..faults import fault
from ..models import (
    CalcExecuteRequest,
    CalcExecuteResponse,
    CalcGenerateRequest,
    CalcGenerateResponse,
    CalcResultOut,
    KpiDefinition,
    KpiDefinitionsResponse,
)
from .common import get_store

router = APIRouter(dependencies=[Depends(require_bearer)])


@router.post("/calculation-code/generate", dependencies=[Depends(fault("calc_generate"))])
def generate(request: Request, body: CalcGenerateRequest) -> CalcGenerateResponse:
    calc_id = calculation_id(
        body.calculation_type, body.filters.model_dump(mode="json", exclude_none=True)
    )
    out = CalcGenerateResponse(
        calculation_id=calc_id,
        calculation_type=body.calculation_type,
        code=TEMPLATES[body.calculation_type],
        filters=body.filters,
    )
    request.app.state.calculations[calc_id] = out
    return out


@router.post("/calculation-code/execute", dependencies=[Depends(fault("calc_execute"))])
def execute(request: Request, body: CalcExecuteRequest) -> CalcExecuteResponse:
    stored: CalcGenerateResponse | None = request.app.state.calculations.get(body.calculation_id)
    if stored is None:
        raise ApiError(404, "not_found", f"No calculation with id {body.calculation_id!r}")
    f = body.filters or stored.filters
    alarms = get_store(request).query(
        AlarmFilter(start=f.start_time, end=f.end_time, unit=f.unit, site=f.site)
    )
    asset_count = sum(
        (f.unit is None or a.unit == f.unit) and (f.site is None or a.site == f.site)
        for a in ASSETS.values()
    )
    result = run(stored.calculation_type, alarms, asset_count, f.start_time, f.end_time)
    return CalcExecuteResponse(
        calculation_id=stored.calculation_id,
        calculation_type=stored.calculation_type,
        result=CalcResultOut(value=result.value, unit=result.unit, details=result.details),
        computed_at=datetime.now(UTC),
    )


@router.get("/analytics/kpi-definitions", dependencies=[Depends(fault("kpis"))])
def kpi_definitions() -> KpiDefinitionsResponse:
    return KpiDefinitionsResponse(kpis=[KpiDefinition(**k) for k in KPI_DEFINITIONS])

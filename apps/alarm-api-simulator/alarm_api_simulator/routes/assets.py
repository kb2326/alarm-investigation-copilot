"""Asset search and metadata."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from ..auth import require_bearer
from ..data.catalog import ASSETS, search_assets
from ..errors import ApiError
from ..faults import fault
from ..models import (
    AssetMetadata,
    AssetSearchResponse,
    AssetSearchResult,
    MaintenanceRecord,
    RelatedAsset,
)

router = APIRouter(dependencies=[Depends(require_bearer)])


@router.get("/assets/search", dependencies=[Depends(fault("assets_search"))])
def search(
    query: Annotated[str, Query(min_length=1)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    unit: str | None = None,
    site: str | None = None,
) -> AssetSearchResponse:
    return AssetSearchResponse(
        results=[
            AssetSearchResult(
                asset_id=a.asset_id,
                name=a.name,
                asset_type=a.asset_type,
                site=a.site,
                unit=a.unit,
                criticality=a.criticality,
                match_score=score,
            )
            for a, score in search_assets(query, unit, site, limit)
        ]
    )


@router.get("/assets/{asset_id}/metadata", dependencies=[Depends(fault("asset_metadata"))])
def metadata(asset_id: str) -> AssetMetadata:
    asset = ASSETS.get(asset_id)
    if asset is None:
        raise ApiError(404, "not_found", f"No asset with id {asset_id!r}")
    return AssetMetadata(
        asset_id=asset.asset_id,
        name=asset.name,
        asset_type=asset.asset_type,
        site=asset.site,
        unit=asset.unit,
        manufacturer=asset.manufacturer,
        model=asset.model,
        install_date=asset.install_date,
        criticality=asset.criticality,
        operating_limits=asset.operating_limits,
        related_assets=[
            RelatedAsset(asset_id=rid, name=ASSETS[rid].name, relation=rel)
            for rid, rel in asset.related
        ],
        maintenance_history=[
            MaintenanceRecord(date=d, work_order=wo, description=desc)
            for d, wo, desc in asset.maintenance
        ],
    )

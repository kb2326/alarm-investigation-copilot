"""Asset tools: search_assets, get_asset_metadata."""

from typing import Annotated

from mcp import types
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from pydantic import Field

from ..models import AssetMetadataOut, AssetSearchOut
from ..pipeline import run_tool
from ..upstream import AlarmApiClient
from . import ASSET_ID_PATTERN, READ_ONLY

Query = Annotated[
    str, Field(min_length=1, max_length=100, description="Name, type or id to look for")
]
Unit = Annotated[str | None, Field(description="Only this unit, e.g. 'Unit 2'")]
Site = Annotated[str | None, Field(description="Only this site, e.g. 'EastRefinery'")]
Limit = Annotated[int, Field(ge=1, le=50, description="Maximum matches (1-50)")]
AssetId = Annotated[str, Field(pattern=ASSET_ID_PATTERN, description="Asset id, e.g. BFP-101")]


def register_asset_tools(mcp: MCPServer, api: AlarmApiClient) -> None:
    @mcp.tool(
        title="Search assets",
        description=(
            "Find assets by name, type or id (for example 'Boiler Feed Pump 101' or 'compressor'). "
            "Returns matches best first with asset_id, name, type, site, unit, criticality and "
            "match_score (1.0 = exact). The asset_id is what the other asset and alarm tools take."
        ),
        annotations=READ_ONLY,
    )
    async def search_assets(
        ctx: Context,
        query: Query,
        unit: Unit = None,
        site: Site = None,
        limit: Limit = 10,
    ) -> Annotated[types.CallToolResult, AssetSearchOut]:
        return await run_tool(
            ctx, api, tool="search_assets", method="GET", path="/assets/search",
            params={"query": query, "unit": unit, "site": site, "limit": limit},
            out_model=AssetSearchOut, expected="query of 1-100 characters, limit 1-50",
        )  # fmt: skip

    @mcp.tool(
        title="Get asset metadata",
        description=(
            "Details for one asset: manufacturer, model, install date, criticality, operating "
            "limits, related assets (with how they are related, e.g. 'suction source') and "
            "maintenance history. For finding an asset by name, see search_assets."
        ),
        annotations=READ_ONLY,
    )
    async def get_asset_metadata(
        ctx: Context, asset_id: AssetId
    ) -> Annotated[types.CallToolResult, AssetMetadataOut]:
        return await run_tool(
            ctx, api, tool="get_asset_metadata", method="GET", path=f"/assets/{asset_id}/metadata",
            out_model=AssetMetadataOut, expected="an asset id such as BFP-101",
            not_found=("asset", asset_id, "search_assets"),
        )  # fmt: skip

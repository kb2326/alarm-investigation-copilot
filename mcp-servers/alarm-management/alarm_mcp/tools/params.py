"""Parameter types shared by the analysis tools (each carries the description the model sees)."""

from datetime import datetime
from typing import Annotated

from pydantic import Field

from ..models import AlarmType, Severity
from . import ALARM_ID_PATTERN, ASSET_ID_PATTERN, TIME_HELP

AlarmId = Annotated[str, Field(pattern=ALARM_ID_PATTERN, description="Alarm id, e.g. ALM-000123")]
AssetIdItem = Annotated[str, Field(pattern=ASSET_ID_PATTERN)]
OptAssetIds = Annotated[
    list[AssetIdItem] | None, Field(description="Only these assets, e.g. ['BFP-101']")
]
Site = Annotated[str | None, Field(description="Only this site, e.g. 'EastRefinery'")]
Unit = Annotated[str | None, Field(description="Only this unit, e.g. 'Unit 2'")]
Severities = Annotated[list[Severity] | None, Field(description="Any of these severities")]
AlarmTypes = Annotated[list[AlarmType] | None, Field(description="Any of these alarm types")]
WindowStart = Annotated[datetime, Field(description=f"Window start (inclusive). {TIME_HELP}")]
WindowEnd = Annotated[datetime, Field(description=f"Window end (exclusive). {TIME_HELP}")]

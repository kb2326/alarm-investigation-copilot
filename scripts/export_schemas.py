"""Export the backend contracts as one JSON Schema; the GUI generates its TypeScript types from it.

Run `uv run python scripts/export_schemas.py` after changing an event, the answer card or the
alarm models. A unit test fails when the committed file is stale; the frontend's `check:types`
fails when contracts.ts is not what the schema generates (GUI-09).
"""

import json
from pathlib import Path
from typing import Any, Literal

from alarm_mcp.models import AlarmListOut
from contracts.answer import AnswerCard, Citation
from contracts.events import RunEventAdapter
from pydantic import BaseModel, TypeAdapter

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "apps/frontend/src/api/contracts.schema.json"


class ToolInfo(BaseModel):
    name: str
    description: str
    source: Literal["mcp", "rag", "agent"]
    read_only: bool
    input_schema: dict[str, Any]


class ToolsResponse(BaseModel):
    """The /api/tools shape (apps/backend/copilot/api/app.py: tools())."""

    tools: list[ToolInfo]
    degraded: str | None


def _for_typescript(schema: dict[str, Any]) -> dict[str, Any]:
    """Shape a definition for json-schema-to-typescript.

    Everything the backend serializes is present on the wire, defaults included, so every property
    is required. Property titles are dropped: otherwise each becomes its own alias (Ts1, Type1).
    """
    out = dict(schema)
    props = out.get("properties")
    if props:
        out["properties"] = {
            key: {k: v for k, v in value.items() if k != "title"} for key, value in props.items()
        }
        out["required"] = sorted(props)
    return out


def _merge(defs: dict[str, Any], name: str, schema: dict[str, Any]) -> None:
    schema = {**_for_typescript(schema), "title": name}
    if name in defs and defs[name] != schema:
        raise ValueError(f"two different schemas are both named {name}")
    defs[name] = schema


def build_schema() -> dict[str, Any]:
    defs: dict[str, Any] = {}
    # Serialization mode: these are outputs, so fields with defaults (like `type`) are required.
    union = RunEventAdapter.json_schema(mode="serialization")
    for name, schema in union.pop("$defs", {}).items():
        _merge(defs, name, schema)
    _merge(defs, "AnyRunEvent", union)
    for model in (AnswerCard, Citation, AlarmListOut, ToolsResponse):
        schema = TypeAdapter(model).json_schema(mode="serialization")
        for name, nested in schema.pop("$defs", {}).items():
            _merge(defs, name, nested)
        _merge(defs, model.__name__, schema)
    # json-schema-to-typescript only emits types reachable from the root, so the root names
    # every definition.
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Contracts",
        "anyOf": [{"$ref": f"#/$defs/{name}"} for name in sorted(defs)],
        "$defs": defs,
    }


def main() -> None:
    text = json.dumps(build_schema(), indent=2, sort_keys=True) + "\n"
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {SCHEMA_PATH}")


if __name__ == "__main__":
    main()

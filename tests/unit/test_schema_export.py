"""The GUI types are generated from one committed JSON Schema, which must match the models."""

import json

from scripts.export_schemas import SCHEMA_PATH, build_schema


def test_committed_schema_is_current() -> None:
    assert json.loads(SCHEMA_PATH.read_text(encoding="utf-8")) == build_schema()
    defs = set(build_schema()["$defs"])
    assert {"RunStarted", "Answer", "AnswerCard", "AlarmListOut", "ToolsResponse"} <= defs


def test_every_def_is_reachable_from_the_root_and_titled() -> None:
    schema = build_schema()
    defs = schema["$defs"]
    referenced = {ref["$ref"].rsplit("/", 1)[-1] for ref in schema["anyOf"]}
    assert referenced == set(defs)
    assert all(d["title"] == name for name, d in defs.items())

from pathlib import Path

from copilot.agent.local_tools import ANSWER_TOOL, PLAN_TOOL, SEARCH_TOOL, local_tools
from copilot.agent.registry import Registry, RunContext

from .fakes import FakeMcp, FakeRetrieval, tool_def

CTX = RunContext(trace_id="a" * 32, conversation_id="conv-1", client_id="backend")


def registry(
    mcp: FakeMcp | None = None, retrieval: FakeRetrieval | None = None, extra: list | None = None
) -> Registry:
    mcp_tools = [tool_def("search_assets"), tool_def("list_alarms")] + (extra or [])
    return Registry.build(mcp_tools, mcp or FakeMcp(), local_tools(retrieval or FakeRetrieval()))


def test_tool_defs_sorted_with_cache_control_on_last() -> None:
    defs = registry().tool_defs()
    names = [d["name"] for d in defs]
    assert names == sorted(names) and {"state_plan", "submit_answer", "search_procedures"} <= set(
        names
    )
    assert defs[-1]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in d for d in defs[:-1])


def _closed(schema: object) -> bool:
    if isinstance(schema, dict):
        if schema.get("type") == "object" and schema.get("additionalProperties") is not False:
            return False
        return all(_closed(v) for v in schema.values())
    if isinstance(schema, list):
        return all(_closed(v) for v in schema)
    return True


def test_strict_only_on_plan_answer_schema_still_closed() -> None:
    """The AnswerCard grammar is too large for strict mode (live 400: "compiled grammar is too
    large"), so submit_answer is validated by Pydantic + the checker hand-back instead."""
    defs = {d["name"]: d for d in registry().tool_defs()}
    assert defs["state_plan"]["strict"] is True and _closed(defs["state_plan"]["input_schema"])
    assert "strict" not in defs["submit_answer"] and _closed(defs["submit_answer"]["input_schema"])
    assert "strict" not in defs["search_assets"]
    assert set(defs["submit_answer"]["input_schema"]["required"]) >= {
        "status",
        "likely_causes",
        "gaps",
    }
    assert PLAN_TOOL.source == ANSWER_TOOL.source == "agent" and SEARCH_TOOL.source == "rag"


async def test_unknown_tool_lists_available() -> None:
    out = await registry().invoke("delete_everything", {}, CTX)
    assert out.status == "error" and out.text.startswith(
        "Tool 'delete_everything' is not available. Available:"
    )
    assert "search_assets" in out.text


async def test_invalid_args_rejected_before_call() -> None:
    mcp = FakeMcp()
    out = await registry(mcp).invoke("search_assets", {"asset_id": 7}, CTX)
    assert (
        out.status == "error"
        and "Invalid arguments for search_assets" in out.text
        and "asset_id" in out.text
    )
    assert mcp.calls == []


async def test_valid_call_passes_trace_meta() -> None:
    mcp = FakeMcp()
    await registry(mcp).invoke("list_alarms", {"asset_id": "BFP-101"}, CTX)
    assert mcp.calls == [
        (
            "list_alarms",
            {"asset_id": "BFP-101"},
            {"trace_id": "a" * 32, "conversation_id": "conv-1", "client_id": "backend"},
        )
    ]


async def test_write_tool_requires_confirmation() -> None:
    mcp = FakeMcp()
    reg = registry(mcp, extra=[tool_def("acknowledge_alarm", read_only=False)])
    out = await reg.invoke("acknowledge_alarm", {"asset_id": "BFP-101"}, CTX)
    assert (
        out.status == "error" and out.text.startswith("confirmation_required") and mcp.calls == []
    )
    confirmed = RunContext(
        trace_id=CTX.trace_id,
        conversation_id="conv-1",
        confirmed_tools=frozenset({"acknowledge_alarm"}),
    )
    assert (
        await reg.invoke("acknowledge_alarm", {"asset_id": "BFP-101"}, confirmed)
    ).status == "ok"


async def test_mcp_unavailable_call_becomes_error_outcome() -> None:
    out = await registry(FakeMcp(down=True)).invoke("list_alarms", {"asset_id": "BFP-101"}, CTX)
    assert out.status == "error" and "unavailable" in out.text


async def test_search_procedures_calls_retrieval_with_trace_headers() -> None:
    retrieval = FakeRetrieval()
    out = await registry(retrieval=retrieval).invoke(
        "search_procedures", {"query": "strainer", "asset_id": "BFP-101", "k": 5}, CTX
    )
    assert out.status == "ok" and out.structured["results"][0]["doc_id"] == "MM-BFP-010"
    query, k, filters, headers = retrieval.calls[0]
    assert (query, k, filters["asset_id"]) == ("strainer", 5, "BFP-101")
    assert (
        headers["trace_id"] == "a" * 32 and headers["x-metadata-tag"] == "conv-1:search_procedures"
    )


async def test_search_procedures_down_is_error_outcome() -> None:
    out = await registry(retrieval=FakeRetrieval(down=True)).invoke(
        "search_procedures", {"query": "x"}, CTX
    )
    assert out.status == "error" and "unavailable" in out.text


def test_backend_never_references_alarm_api() -> None:
    root = Path(__file__).resolve().parents[3] / "apps" / "backend"
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for banned in (
            "ALARM_API_BASE_URL",
            "alarm_api_simulator",
            "localhost:8000",
            "127.0.0.1:8000",
        ):
            assert banned not in text, (path, banned)

import json
from typing import Any

import httpx2
import pytest
from copilot.llm.anthropic_provider import AnthropicProvider
from copilot.llm.base import LLMError
from copilot.llm.scripted import ScriptedProvider, ScriptedTurn
from copilot.settings import BackendSettings

SETTINGS = BackendSettings(
    llm_api_key="sk-ant-test", llm_model="claude-sonnet-5-5", llm_effort="medium", _env_file=None
)  # type: ignore[call-arg]
TOOLS = [
    {
        "name": "search_assets",
        "description": "d",
        "input_schema": {"type": "object", "properties": {}},
        "cache_control": {"type": "ephemeral"},
    }
]


def message(content: list[dict[str, Any]], stop: str) -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-5",
        "content": content,
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 1200, "output_tokens": 80, "cache_read_input_tokens": 1000},
    }


def provider(responses: list[httpx2.Response]) -> tuple[AnthropicProvider, list[dict[str, Any]]]:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return responses[min(len(sent) - 1, len(responses) - 1)]

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return AnthropicProvider(SETTINGS, http_client=http, max_retries=2), sent


THINK_AND_TOOL = [
    {"type": "thinking", "thinking": "Resolve the asset first.", "signature": "sig-abc"},
    {"type": "text", "text": "Looking up the pump."},
    {
        "type": "tool_use",
        "id": "toolu_1",
        "name": "search_assets",
        "input": {"query": "Boiler Feed Pump 101"},
    },
]


async def test_request_has_model_thinking_effort_tools_and_cache_control() -> None:
    p, sent = provider([httpx2.Response(200, json=message(THINK_AND_TOOL, "tool_use"))])
    await p.turn("SYSTEM PROMPT", [{"role": "user", "content": "investigate"}], TOOLS)
    body = sent[0]
    assert body["model"] == "claude-sonnet-5-5" and body["thinking"] == {"type": "adaptive"}
    assert body["output_config"]["effort"] == "medium" and body["tool_choice"] == {"type": "auto"}
    assert body["system"] == [
        {"type": "text", "text": "SYSTEM PROMPT", "cache_control": {"type": "ephemeral"}}
    ]
    assert body["tools"] == TOOLS and body["max_tokens"] == SETTINGS.llm_max_tokens


async def test_tool_use_turn_parsed() -> None:
    p, _ = provider([httpx2.Response(200, json=message(THINK_AND_TOOL, "tool_use"))])
    turn = await p.turn("s", [{"role": "user", "content": "q"}], TOOLS)
    assert turn.usable and turn.stop_reason == "tool_use"
    assert [(u.id, u.name, u.input) for u in turn.tool_uses] == [
        ("toolu_1", "search_assets", {"query": "Boiler Feed Pump 101"})
    ]
    assert turn.text == "Looking up the pump."
    assert (
        turn.content[0]["type"] == "thinking" and turn.content[0]["signature"] == "sig-abc"
    )  # kept unchanged
    assert (turn.input_tokens, turn.output_tokens, turn.cache_read_tokens) == (1200, 80, 1000)
    assert turn.latency_ms >= 0


async def test_max_tokens_turn_runs_no_tools() -> None:
    p, _ = provider([httpx2.Response(200, json=message(THINK_AND_TOOL, "max_tokens"))])
    turn = await p.turn("s", [{"role": "user", "content": "q"}], TOOLS)
    assert not turn.usable and turn.stop_reason == "max_tokens"


async def test_refusal_marked() -> None:
    p, _ = provider([httpx2.Response(200, json=message([{"type": "text", "text": ""}], "refusal"))])
    turn = await p.turn("s", [{"role": "user", "content": "q"}], TOOLS)
    assert not turn.usable and turn.stop_reason == "refusal"


async def test_api_error_raises_llm_error_after_sdk_retries() -> None:
    err = {"type": "error", "error": {"type": "api_error", "message": "overloaded"}}
    p, sent = provider([httpx2.Response(500, json=err)])
    with pytest.raises(LLMError) as e:
        await p.turn("s", [{"role": "user", "content": "q"}], TOOLS)
    assert e.value.retryable and len(sent) == 3  # first try + 2 SDK retries


async def test_auth_error_not_retryable() -> None:
    err = {
        "type": "error",
        "error": {"type": "authentication_error", "message": "invalid x-api-key"},
    }
    p, sent = provider([httpx2.Response(401, json=err)])
    with pytest.raises(LLMError) as e:
        await p.turn("s", [{"role": "user", "content": "q"}], TOOLS)
    assert not e.value.retryable and len(sent) == 1 and "sk-ant-test" not in str(e.value)


async def test_scripted_replays_in_order() -> None:
    s = ScriptedProvider(
        [
            ScriptedTurn(tool_calls=[("search_assets", {"query": "BFP"})]),
            ScriptedTurn(
                tool_calls=[
                    ("list_alarms", lambda msgs: {"asset_id": f"from-{len(msgs)}-messages"})
                ]
            ),
            ScriptedTurn(text="done"),
        ]
    )
    t1 = await s.turn("sys", [{"role": "user", "content": "q"}], TOOLS)
    t2 = await s.turn("sys", [{}, {}, {}], TOOLS)
    t3 = await s.turn("sys", [], TOOLS)
    assert t1.tool_uses[0].name == "search_assets" and t1.stop_reason == "tool_use"
    assert t2.tool_uses[0].input == {"asset_id": "from-3-messages"}
    assert t3.tool_uses == [] and t3.stop_reason == "end_turn" and t3.text == "done"
    assert len(s.received) == 3 and s.received[0]["system"] == "sys"
    with pytest.raises(LLMError, match="script"):
        await s.turn("sys", [], TOOLS)


async def test_bad_request_reports_the_api_reason() -> None:
    """A 400 is our bug (bad schema or parameter): the API's reason must reach the logs."""
    err = {
        "type": "error",
        "error": {"type": "invalid_request_error", "message": "tools.3.input_schema: bad keyword"},
    }
    p, _ = provider([httpx2.Response(400, json=err)])
    with pytest.raises(LLMError) as e:
        await p.turn("s", [{"role": "user", "content": "q"}], TOOLS)
    assert "tools.3.input_schema: bad keyword" in str(e.value) and not e.value.retryable

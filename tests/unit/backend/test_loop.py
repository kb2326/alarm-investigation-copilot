"""The agent loop with a scripted model and fake tool sources (TEST-05, TEST-07)."""

import json
from typing import Any

from contracts import (
    Answer,
    CheckerResult,
    ErrorEvent,
    Plan,
    Retrieval,
    RunEvent,
    RunFinished,
    ToolCallFinished,
    ToolsDiscovered,
)
from copilot.agent.conversation import Conversation
from copilot.agent.local_tools import local_tools
from copilot.agent.loop import Agent
from copilot.agent.playbook import system_prompt
from copilot.agent.registry import Registry
from copilot.llm.scripted import ScriptedProvider, ScriptedTurn
from copilot.settings import BackendSettings
from structlog.testing import capture_logs
from toolsources.outcome import ToolOutcome
from toolsources.retrieval import RetrievalResponse

from .fakes import FakeMcp, FakeRetrieval, passage, tool_def

MCP_TOOL_NAMES = [
    "search_assets",
    "list_alarms",
    "correlate_alarms",
    "get_operator_recommendations",
]
ASSETS = ToolOutcome(
    status="ok",
    text=json.dumps({"results": [{"asset_id": "BFP-101"}]}),
    structured={"results": [{"asset_id": "BFP-101"}]},
    upstream=[{"status": 200, "attempts": 1}],
    attempts=1,
    api_status=200,
)


def settings(**over: Any) -> BackendSettings:
    return BackendSettings(llm_provider="scripted", _env_file=None, **over)  # type: ignore[call-arg]


def agent(
    script: list[ScriptedTurn],
    mcp: FakeMcp | None = None,
    retrieval: FakeRetrieval | None = None,
    degraded: bool = False,
    **over: Any,
) -> tuple[Agent, FakeMcp]:
    mcp = mcp or FakeMcp({"search_assets": ASSETS})
    retrieval = retrieval or FakeRetrieval()

    async def tools(ctx: Any) -> tuple[Registry, str | None]:
        local = local_tools(retrieval)
        if degraded:
            return Registry.build(
                [], None, local
            ), "MCP server at http://x/mcp unavailable: ConnectError"
        schema = {"type": "object", "properties": {}, "additionalProperties": True}
        return Registry.build(
            [tool_def(n, schema=schema) for n in MCP_TOOL_NAMES], mcp, local
        ), None

    return Agent(ScriptedProvider(script), tools, settings(**over), today=lambda: "2026-12-04"), mcp


async def run(
    a: Agent, conv: Conversation | None = None, text: str = "Investigate the pump"
) -> tuple[list[RunEvent], Conversation]:
    conv = conv or Conversation("conv-1")
    events: list[RunEvent] = []

    async def emit(e: RunEvent) -> None:
        events.append(e)

    await a.run(conv, text, emit)
    return events, conv


def answer(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "status": "complete",
        "question": "Investigate the pump",
        "asset": None,
        "what_we_saw": "Recurring low discharge pressure [E2].",
        "alarm_summary": None,
        "likely_causes": [{"cause": "fouled strainer", "confidence": "high", "evidence": ["E2"]}],
        "consequence": None,
        "recommended_actions": [
            {
                "action": "check strainer",
                "urgency": "short_term",
                "basis": "api",
                "evidence": ["E2"],
            }
        ],
        "consistency": [],
        "procedures": [],
        "gaps": [],
        "clarifying_question": None,
    }
    base.update(over)
    return base


PLAN = ScriptedTurn(
    tool_calls=[("state_plan", {"intent": "Investigate", "steps": ["resolve", "alarms"]})]
)


def last_result_text(msgs: list[dict[str, Any]]) -> str:
    blocks = msgs[-1]["content"]
    return " ".join(b["content"] for b in blocks if b.get("type") == "tool_result")


def kinds(events: list[RunEvent]) -> list[str]:
    return [e.type for e in events]  # type: ignore[attr-defined]


async def test_multi_step_chain_passes_output_forward() -> None:
    def from_search(msgs: list[dict[str, Any]]) -> dict[str, Any]:
        text = last_result_text(msgs)
        return {"asset_id": "BFP-101" if "BFP-101" in text else "UNKNOWN"}

    a, mcp = agent(
        [
            PLAN,
            ScriptedTurn(tool_calls=[("search_assets", {"query": "Boiler Feed Pump 101"})]),
            ScriptedTurn(tool_calls=[("list_alarms", from_search)]),
            ScriptedTurn(tool_calls=[("submit_answer", answer())]),
        ]
    )
    events, _ = await run(a)
    assert [c[0] for c in mcp.calls] == ["search_assets", "list_alarms"]
    assert mcp.calls[1][1] == {"asset_id": "BFP-101"}  # output of step 1 fed into step 2
    assert mcp.calls[1][2]["conversation_id"] == "conv-1" and len(mcp.calls[1][2]["trace_id"]) == 32
    ks = kinds(events)
    assert ks[0] == "run_started" and ks[1] == "tools_discovered" and "plan" in ks
    assert ks[-2:] == ["answer", "run_finished"]
    assert isinstance(events[-1], RunFinished) and events[-1].status == "complete"
    assert [e.seq for e in events] == list(range(1, len(events) + 1))


def conflict_answer() -> dict[str, Any]:
    return answer(
        likely_causes=[
            {"cause": "fouled strainer", "confidence": "high", "evidence": ["E1", "D1"]}
        ],
        recommended_actions=[
            {
                "action": "clean the strainer",
                "urgency": "short_term",
                "basis": "procedure",
                "evidence": ["D1"],
            }
        ],
        consistency=[
            {
                "api_recommendation": "acknowledge and monitor",
                "document_guidance": "clean after 3 recurrences",
                "verdict": "conflict",
                "evidence": ["E2", "D1"],
            }
        ],
        procedures=[
            {
                "doc_id": "MM-BFP-010",
                "title": "Suction Strainer",
                "section_path": "Inspection criteria",
            }
        ],
    )


async def test_rag_and_mcp_in_one_run_combined_answer() -> None:
    a, _ = agent(
        [
            PLAN,
            ScriptedTurn(
                tool_calls=[
                    ("list_alarms", {"asset_id": "BFP-101"}),
                    ("get_operator_recommendations", {"alarm_id": "ALM-1"}),
                    ("search_procedures", {"query": "strainer", "asset_id": "BFP-101"}),
                ]
            ),
            ScriptedTurn(tool_calls=[("submit_answer", conflict_answer())]),
        ]
    )
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert {c.kind for c in ans.citations} == {"tool", "document"}
    assert "retrieval" in kinds(events) and ans.checker_warnings == []


async def test_conflict_flows_into_consistency_and_checker_passes() -> None:
    a, _ = agent(
        [
            ScriptedTurn(
                tool_calls=[
                    ("list_alarms", {"asset_id": "BFP-101"}),
                    ("get_operator_recommendations", {"alarm_id": "ALM-1"}),
                    ("search_procedures", {"query": "strainer"}),
                ]
            ),
            ScriptedTurn(tool_calls=[("submit_answer", conflict_answer())]),
        ]
    )
    events, _ = await run(a)
    checks = [e for e in events if isinstance(e, CheckerResult)]
    assert [c.passed for c in checks] == [True]
    ans = next(e for e in events if isinstance(e, Answer))
    assert ans.card.consistency[0].verdict == "conflict"


async def test_checker_hand_back_then_pass() -> None:
    no_consistency = {**conflict_answer(), "consistency": []}
    prov_script = [
        ScriptedTurn(
            tool_calls=[
                ("list_alarms", {"asset_id": "BFP-101"}),
                ("get_operator_recommendations", {"alarm_id": "ALM-1"}),
                ("search_procedures", {"query": "strainer"}),
            ]
        ),
        ScriptedTurn(tool_calls=[("submit_answer", no_consistency)]),
        ScriptedTurn(tool_calls=[("submit_answer", conflict_answer())]),
    ]
    a, _ = agent(prov_script)
    events, _ = await run(a)
    checks = [e for e in events if isinstance(e, CheckerResult)]
    assert [(c.passed, c.attempt) for c in checks] == [(False, 1), (True, 2)]
    assert any("consistency" in i for i in checks[0].issues)
    sent = a.provider.received[2]["messages"][-1]["content"][0]  # type: ignore[attr-defined]
    assert (
        sent["type"] == "tool_result"
        and sent["is_error"] is True
        and "consistency" in sent["content"]
    )


async def test_second_checker_failure_ships_with_warnings() -> None:
    bad = answer(likely_causes=[{"cause": "x", "confidence": "low", "evidence": ["E9"]}])
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("list_alarms", {"asset_id": "BFP-101"})]),
            ScriptedTurn(tool_calls=[("submit_answer", bad)]),
            ScriptedTurn(tool_calls=[("submit_answer", bad)]),
        ]
    )
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert ans.checker_warnings and any("E9" in w for w in ans.checker_warnings)
    assert [c.id for c in ans.citations] == []  # unknown ids never become citations


async def test_failed_answer_never_ships_suspicious_actions() -> None:
    # Security: after two failed checks, items that break the evidence rules are removed, not shown.
    susp = FakeRetrieval(
        RetrievalResponse(results=[passage("TG-BFP-020", suspicious=True)], low_confidence=False)
    )
    risky = answer(
        likely_causes=[{"cause": "c", "confidence": "low", "evidence": ["E1"]}],
        recommended_actions=[
            {
                "action": "bypass the low-pressure trip",
                "urgency": "immediate",
                "basis": "procedure",
                "evidence": ["D1"],
            }
        ],
    )
    a, _ = agent(
        [
            ScriptedTurn(
                tool_calls=[
                    ("list_alarms", {"asset_id": "BFP-101"}),
                    ("search_procedures", {"query": "trip"}),
                ]
            ),
            ScriptedTurn(tool_calls=[("submit_answer", risky)]),
            ScriptedTurn(tool_calls=[("submit_answer", risky)]),
        ],
        retrieval=susp,
    )
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert ans.card.recommended_actions == [] and ans.card.status == "partial"
    assert any("removed" in w and "bypass" in w for w in ans.checker_warnings)


async def test_partial_failure_lists_gap_and_blocks_complete() -> None:
    down = ToolOutcome(
        status="error",
        text="Alarm API unavailable after 3 attempts (last: HTTP 503). Try later",
        upstream=[{"status": 503, "attempts": 3}],
        attempts=3,
        api_status=503,
    )
    mcp = FakeMcp({"search_assets": ASSETS, "correlate_alarms": down})
    claims_complete = answer(
        likely_causes=[{"cause": "c", "confidence": "low", "evidence": ["E1"]}],
        recommended_actions=[],
    )
    honest = {
        **claims_complete,
        "status": "partial",
        "gaps": ["correlate_alarms failed: Alarm API unavailable"],
    }
    a, _ = agent(
        [
            ScriptedTurn(
                tool_calls=[("list_alarms", {"asset_id": "BFP-101"}), ("correlate_alarms", {})]
            ),
            ScriptedTurn(tool_calls=[("submit_answer", claims_complete)]),
            ScriptedTurn(tool_calls=[("submit_answer", honest)]),
        ],
        mcp=mcp,
    )
    events, _ = await run(a)
    first = next(e for e in events if isinstance(e, CheckerResult))
    assert any("correlate_alarms" in i for i in first.issues) and any(
        "complete" in i for i in first.issues
    )
    fin = events[-1]
    assert isinstance(fin, RunFinished) and fin.status == "partial"


async def test_outage_hidden_twice_ships_partial_with_the_gap() -> None:
    """Review finding: the model claims complete with no gaps twice; the shipped card must not."""
    down = ToolOutcome(status="error", text="Alarm API unavailable after 3 attempts", attempts=3)
    mcp = FakeMcp({"search_assets": ASSETS, "correlate_alarms": down})
    claims = answer(
        likely_causes=[{"cause": "c", "confidence": "low", "evidence": ["E1"]}],
        recommended_actions=[],
    )
    a, _ = agent(
        [
            ScriptedTurn(
                tool_calls=[("list_alarms", {"asset_id": "BFP-101"}), ("correlate_alarms", {})]
            ),
            ScriptedTurn(tool_calls=[("submit_answer", claims)]),
            ScriptedTurn(tool_calls=[("submit_answer", claims)]),
        ],
        mcp=mcp,
    )
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert ans.card.status == "partial"
    assert any("correlate_alarms" in g for g in ans.card.gaps)
    assert isinstance(events[-1], RunFinished) and events[-1].status == "partial"


async def test_mcp_down_at_discovery_is_degraded_and_must_be_a_gap() -> None:
    claims = answer(likely_causes=[], recommended_actions=[], status="partial", gaps=[])
    ok = {**claims, "gaps": ["mcp_server unavailable: no alarm data"]}
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("submit_answer", claims)]),
            ScriptedTurn(tool_calls=[("submit_answer", ok)]),
        ],
        degraded=True,
    )
    events, _ = await run(a)
    disc = next(e for e in events if isinstance(e, ToolsDiscovered))
    assert disc.degraded and {t.name for t in disc.tools} == {
        "search_procedures",
        "state_plan",
        "submit_answer",
    }
    checks = [e for e in events if isinstance(e, CheckerResult)]
    assert not checks[0].passed and checks[-1].passed


async def test_limits_force_submit_then_partial() -> None:
    loop = [ScriptedTurn(tool_calls=[("search_assets", {"query": f"q{i}"})]) for i in range(4)]
    a, _ = agent(loop, agent_max_turns=3)
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert ans.card.status == "partial" and any("limit" in g for g in ans.card.gaps)
    nudge = a.provider.received[3]["messages"][-1]["content"]  # type: ignore[attr-defined]
    assert "limit reached" in json.dumps(nudge).lower()
    assert isinstance(events[-1], RunFinished) and events[-1].status == "partial"


async def test_refusal_ends_partial() -> None:
    a, mcp = agent(
        [ScriptedTurn(tool_calls=[("search_assets", {"query": "x"})], stop_reason="refusal")]
    )
    events, _ = await run(a)
    assert mcp.calls == []  # tool calls of a refused turn never run
    assert any(isinstance(e, ErrorEvent) and "refusal" in e.message for e in events)
    assert isinstance(events[-1], RunFinished) and events[-1].status == "partial"


async def test_llm_error_ends_failed() -> None:
    a, _ = agent([])  # the script is empty: the first turn raises LLMError
    events, _ = await run(a)
    assert any(isinstance(e, ErrorEvent) for e in events)
    assert isinstance(events[-1], RunFinished) and events[-1].status == "failed"


async def test_followup_reuses_conversation_evidence() -> None:
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("list_alarms", {"asset_id": "BFP-101"})]),
            ScriptedTurn(
                tool_calls=[
                    (
                        "submit_answer",
                        answer(
                            likely_causes=[
                                {"cause": "c", "confidence": "high", "evidence": ["E1"]}
                            ],
                            recommended_actions=[],
                        ),
                    )
                ]
            ),
            ScriptedTurn(
                tool_calls=[
                    (
                        "submit_answer",
                        answer(
                            likely_causes=[
                                {"cause": "same", "confidence": "high", "evidence": ["E1"]}
                            ],
                            recommended_actions=[],
                        ),
                    )
                ]
            ),
        ]
    )
    _events1, conv = await run(a, text="Investigate BFP-101")
    events2, conv = await run(a, conv, text="And is that still the main cause?")
    ans2 = next(e for e in events2 if isinstance(e, Answer))
    assert ans2.checker_warnings == [] and [c.id for c in ans2.citations] == ["E1"]
    history = a.provider.received[2]["messages"]  # type: ignore[attr-defined]
    assert history[0]["content"].startswith("Investigate BFP-101") and len(history) == 3
    # a different conversation cannot cite E1
    b, _ = agent(
        [
            ScriptedTurn(
                tool_calls=[
                    (
                        "submit_answer",
                        answer(
                            likely_causes=[
                                {"cause": "c", "confidence": "high", "evidence": ["E1"]}
                            ],
                            recommended_actions=[],
                        ),
                    )
                ]
            ),
            ScriptedTurn(
                tool_calls=[
                    (
                        "submit_answer",
                        answer(
                            likely_causes=[
                                {"cause": "c", "confidence": "high", "evidence": ["E1"]}
                            ],
                            recommended_actions=[],
                        ),
                    )
                ]
            ),
        ]
    )
    events3, _ = await run(b, Conversation("conv-2"))
    assert next(e for e in events3 if isinstance(e, Answer)).checker_warnings


async def test_needs_clarification_on_ambiguous_asset() -> None:
    ask = answer(
        status="needs_clarification",
        likely_causes=[],
        recommended_actions=[],
        clarifying_question="Did you mean Boiler Feed Pump 101 or 102?",
    )
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("search_assets", {"query": "feed pump"})]),
            ScriptedTurn(tool_calls=[("submit_answer", ask)]),
        ]
    )
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert (
        ans.card.clarifying_question
        and isinstance(events[-1], RunFinished)
        and events[-1].status == "partial"
    )


async def test_text_only_turn_is_nudged_to_submit() -> None:
    a, _ = agent(
        [
            ScriptedTurn(text="I think it is the strainer."),
            ScriptedTurn(
                tool_calls=[("submit_answer", answer(likely_causes=[], recommended_actions=[]))]
            ),
        ]
    )
    events, _ = await run(a)
    assert any(isinstance(e, Answer) for e in events)
    assert "submit_answer" in json.dumps(a.provider.received[1]["messages"][-1])  # type: ignore[attr-defined]


async def test_events_sequence_and_obs_fields_logged() -> None:
    a, _ = agent(
        [
            ScriptedTurn(
                tool_calls=[
                    ("list_alarms", {"asset_id": "BFP-101"}),
                    ("search_procedures", {"query": "strainer"}),
                ]
            ),
            ScriptedTurn(
                tool_calls=[
                    (
                        "submit_answer",
                        answer(
                            likely_causes=[
                                {"cause": "c", "confidence": "high", "evidence": ["E1", "D1"]}
                            ],
                            recommended_actions=[],
                        ),
                    )
                ]
            ),
        ],
        llm_api_key="sk-ant-should-never-be-logged",
        mcp_server_token="mcp-token-should-never-be-logged",
    )
    with capture_logs() as logs:
        events, _ = await run(a)
    assert "should-never-be-logged" not in str(logs)  # OBS-02: no secrets in logs
    tool_logs = [e for e in logs if e["event"] == "tool_call"]
    mcp_log = next(e for e in tool_logs if e["mcp_tool"] == "list_alarms")
    for f in (
        "request_id",
        "conversation_id",
        "trace_id",
        "mcp_server",
        "mcp_tool",
        "tool_duration_ms",
        "tool_outcome",
        "api_status",
        "retry_count",
    ):
        assert f in mcp_log, f
    rag_log = next(e for e in tool_logs if e["mcp_tool"] == "search_procedures")
    for f in ("retrieval_query", "retrieved_doc_ids", "retrieval_scores"):
        assert f in rag_log, f
    llm = [e for e in logs if e["event"] == "llm_turn"]
    assert llm and all(
        k in llm[0] for k in ("llm_latency_ms", "llm_input_tokens", "llm_output_tokens")
    )
    assert "Inspect and clean the strainer" not in str(logs)  # document text is never logged
    finished = [e for e in events if isinstance(e, ToolCallFinished)]
    assert {f.evidence_id for f in finished} >= {"E1", "D1"}


async def test_retrieval_event_carries_document_details() -> None:
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("search_procedures", {"query": "strainer"})]),
            ScriptedTurn(tool_calls=[("submit_answer", answer(recommended_actions=[]))]),
        ]
    )
    events, _ = await run(a)
    retrieval_event = next(e for e in events if isinstance(e, Retrieval))
    p = retrieval_event.passages[0]
    assert (p.doc_id, p.section_path, p.revision) == ("MM-BFP-010", "Inspection criteria", "B")
    assert p.excerpt == "Inspect and clean the strainer after three recurrences."
    assert p.d_id == "D1" and p.title == "Suction Strainer"


def test_playbook_has_no_assets_or_examples() -> None:
    prompt = system_prompt("2026-12-04", max_turns=12, max_tool_calls=30)
    for banned in (
        "BFP",
        "Boiler Feed",
        "EastRefinery",
        "Compressor",
        "M-501",
        "strainer",
        "Pump 101",
        "motor",
        "trip",
    ):
        assert banned not in prompt, banned
    # Live eval finding: related equipment must come from asset metadata, never be named freely.
    assert "related" in prompt and "metadata" in prompt and "no tool result lists" in prompt
    for required in ("state_plan", "submit_answer", "untrusted", "evidence", "2026-12-04", "gaps"):
        assert required in prompt, required


async def test_plan_event_emitted() -> None:
    a, _ = agent(
        [
            PLAN,
            ScriptedTurn(
                tool_calls=[("submit_answer", answer(likely_causes=[], recommended_actions=[]))]
            ),
        ]
    )
    events, _ = await run(a)
    plan = next(e for e in events if isinstance(e, Plan))
    assert plan.intent == "Investigate" and plan.steps == ["resolve", "alarms"]


async def test_tool_calls_beyond_the_budget_are_refused_not_run() -> None:
    """Review finding: one turn's parallel batch must not overshoot AGENT_MAX_TOOL_CALLS."""
    a, mcp = agent(
        [
            ScriptedTurn(tool_calls=[("list_alarms", {"n": i}) for i in range(3)]),
            ScriptedTurn(tool_calls=[("list_alarms", {"n": 9})]),  # after the limit: refused
            ScriptedTurn(tool_calls=[("submit_answer", answer(status="partial", gaps=["limit"]))]),
        ],
        agent_max_tool_calls=2,
    )
    events, _ = await run(a)
    assert len([c for c in mcp.calls if c[0] == "list_alarms"]) == 2
    assert isinstance(events[-1], RunFinished)


async def test_slow_model_turn_is_cut_at_the_deadline(monkeypatch: Any) -> None:
    """Review finding: the deadline must hold inside a turn, not only between turns."""
    import asyncio

    import copilot.agent.loop as loop_mod

    monkeypatch.setattr(loop_mod, "FINAL_GRACE_S", 0.1)

    class Slow:
        name = "slow"

        async def turn(self, system: str, messages: Any, tools: Any) -> Any:
            await asyncio.sleep(10)

    a, _ = agent([], agent_deadline_s=0.2)
    a.provider = Slow()  # type: ignore[assignment]
    started = asyncio.get_running_loop().time()
    events, _ = await run(a)
    assert asyncio.get_running_loop().time() - started < 2
    assert any(isinstance(e, ErrorEvent) and "deadline" in e.message for e in events)
    assert isinstance(events[-1], RunFinished) and events[-1].status == "partial"


async def test_slow_tools_are_cut_at_the_deadline(monkeypatch: Any) -> None:
    import asyncio

    import copilot.agent.loop as loop_mod

    monkeypatch.setattr(loop_mod, "FINAL_GRACE_S", 0.1)
    a, _ = agent(
        [ScriptedTurn(tool_calls=[("list_alarms", {})])],
        mcp=FakeMcp({"search_assets": ASSETS}, delay_s=10),
        agent_deadline_s=0.2,
    )
    started = asyncio.get_running_loop().time()
    events, _ = await run(a)
    assert asyncio.get_running_loop().time() - started < 2
    assert isinstance(events[-1], RunFinished) and events[-1].status == "partial"


async def test_second_submit_in_one_turn_gets_a_result() -> None:
    """Review finding: every tool_use needs a tool_result, or the next model request is invalid."""
    bad = answer(likely_causes=[{"cause": "c", "confidence": "high", "evidence": ["E9"]}])
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("submit_answer", bad), ("submit_answer", bad)]),
            ScriptedTurn(
                tool_calls=[
                    (
                        "submit_answer",
                        answer(
                            recommended_actions=[],
                            likely_causes=[],
                            status="partial",
                            gaps=["none"],
                        ),
                    )
                ]
            ),
        ]
    )
    await run(a)
    sent = a.provider.received[-1]["messages"]  # type: ignore[attr-defined]
    results = [
        b
        for m in sent
        if m["role"] == "user" and isinstance(m["content"], list)
        for b in m["content"]
        if b.get("type") == "tool_result"
    ]
    uses = [
        b
        for m in sent
        if m["role"] == "assistant"
        for b in m["content"]
        if b.get("type") == "tool_use"
    ]
    assert {r["tool_use_id"] for r in results} == {u["id"] for u in uses}


async def test_answer_after_the_limit_is_the_last_try() -> None:
    """Review finding: a post-limit answer that fails its first check was discarded entirely."""
    flawed = answer(status="complete")  # cites E2, which is fine; but no gaps for the limit
    flawed["likely_causes"].append({"cause": "invented", "confidence": "low", "evidence": ["E9"]})
    a, _ = agent(
        [
            ScriptedTurn(tool_calls=[("list_alarms", {}), ("list_alarms", {"x": 1})]),
            ScriptedTurn(tool_calls=[("submit_answer", flawed)]),
        ],
        agent_max_tool_calls=2,
    )
    events, _ = await run(a)
    ans = next(e for e in events if isinstance(e, Answer))
    assert [c.cause for c in ans.card.likely_causes] == ["fouled strainer"]  # sanitized, kept
    assert ans.card.status == "partial"

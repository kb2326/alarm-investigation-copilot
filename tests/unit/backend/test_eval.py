"""The live eval's scoring and report logic, tested offline (free)."""

from typing import Any

from copilot.eval import (
    CASES,
    CaseResult,
    distinct_paths,
    estimate_cost_usd,
    render_report,
    score_case,
)


def events(
    tools: list[str],
    *,
    passed: bool = True,
    warnings: list[str] | None = None,
    consistency: list[dict[str, Any]] | None = None,
    cited: list[str] | None = None,
    citations: list[str] | None = None,
    status: str = "complete",
) -> list[dict[str, Any]]:
    evs: list[dict[str, Any]] = [
        {"type": "tool_call_started", "tool": t, "source": "mcp"} for t in tools
    ]
    evs.append(
        {"type": "model_turn", "input_tokens": 10000, "output_tokens": 2000, "latency_ms": 900.0}
    )
    evs.append({"type": "checker", "passed": passed, "issues": [], "attempt": 1})
    card = {
        "status": status,
        "likely_causes": [{"cause": "c", "confidence": "high", "evidence": cited or ["E1"]}],
        "recommended_actions": [],
        "consistency": consistency or [],
        "consequence": None,
    }
    evs.append(
        {
            "type": "answer",
            "card": card,
            "checker_warnings": warnings or [],
            "citations": [
                {"id": c} for c in (citations if citations is not None else (cited or ["E1"]))
            ],
        }
    )
    evs.append({"type": "run_finished", "status": status, "duration_ms": 1234.0})
    return evs


def case(case_id: str) -> Any:
    return next(c for c in CASES if c.id == case_id)


def test_seven_cases_cover_acceptance_and_six_questions() -> None:
    assert CASES[0].id == "acceptance" and len(CASES) == 7
    assert sum(1 for c in CASES if c.id.startswith("q")) == 6


def test_acceptance_passes_with_expected_tools_and_conflict() -> None:
    tools = [
        "state_plan",
        "search_assets",
        "list_alarms",
        "correlate_alarms",
        "get_operator_recommendations",
        "search_procedures",
        "submit_answer",
    ]
    conflict = [{"verdict": "conflict", "evidence": ["E5", "D1"]}]
    r = score_case(
        case("acceptance"),
        events(tools, consistency=conflict, citations=["E1", "E5", "D1"]),
        model="claude-sonnet-5-5",
    )
    assert r.passed, r.failures
    assert r.path == [
        "search_assets",
        "list_alarms",
        "correlate_alarms",
        "get_operator_recommendations",
        "search_procedures",
    ]


def test_missing_tool_group_and_missing_conflict_fail() -> None:
    r = score_case(
        case("acceptance"), events(["search_assets", "list_alarms"]), model="claude-sonnet-5-5"
    )
    assert not r.passed
    assert any("search_procedures" in f for f in r.failures) and any(
        "conflict" in f for f in r.failures
    )


def test_checker_warnings_or_unresolved_citations_fail() -> None:
    tools = ["list_alarms", "score_alarm_priority"]
    assert not score_case(case("q3_priority"), events(tools, warnings=["x"]), model="m").passed
    assert not score_case(
        case("q3_priority"), events(tools, cited=["E1", "E2"], citations=["E1"]), model="m"
    ).passed
    assert score_case(case("q3_priority"), events(tools), model="m").passed


def test_cost_estimate_uses_official_prices() -> None:
    # Sonnet 5.5: $2 / $10 per MTok -> 10k in + 2k out = 0.02 + 0.02
    assert round(estimate_cost_usd("claude-sonnet-5-5", 10000, 2000, 0), 4) == 0.04
    # Opus 5.5: $4 / $20, cache reads $0.20
    assert round(estimate_cost_usd("claude-opus-5-5", 10000, 2000, 50000), 4) == round(
        0.04 + 0.04 + 0.01, 4
    )


def test_distinct_paths_and_report() -> None:
    a = CaseResult(
        "acceptance", "q", ["search_assets", "list_alarms"], [], 0.1, 10, 2, 1.0, "complete"
    )
    b = CaseResult(
        "q3_priority", "q", ["list_alarms", "score_alarm_priority"], [], 0.1, 10, 2, 1.0, "complete"
    )
    c = CaseResult(
        "q5_procedure",
        "q",
        ["get_alarm", "search_procedures"],
        ["no conflict"],
        0.1,
        10,
        2,
        1.0,
        "partial",
    )
    assert distinct_paths([a, b, c]) == 3
    report = render_report([a, b, c], model="claude-sonnet-5-5", date="2026-12-05")
    assert "| acceptance | PASS |" in report and "| q5_procedure | FAIL |" in report
    assert "Distinct tool paths: 3" in report and "claude-sonnet-5-5" in report and "$" in report


def test_cache_writes_are_priced_and_tokens_include_cache() -> None:
    # Sonnet 5.5 cache writes: 1.25 x $2 = $2.50 per MTok
    assert round(estimate_cost_usd("claude-sonnet-5-5", 0, 0, 0, 100000), 4) == 0.25
    evs = events(["list_alarms", "score_alarm_priority"])
    evs[2]["cache_read_tokens"] = 5000
    r = score_case(case("q3_priority"), evs, model="claude-sonnet-5-5")
    assert r.input_tokens == 15000


def test_unknown_model_is_priced_as_opus() -> None:
    assert estimate_cost_usd("other", 1000, 0, 0) == estimate_cost_usd(
        "claude-opus-5-5", 1000, 0, 0
    )


def test_motor_trip_accepts_either_source_of_related_assets() -> None:
    """Live finding: recommendations carry related_assets, so metadata is not the only source."""
    for source in ("get_asset_metadata", "get_operator_recommendations"):
        r = score_case(
            case("q4_motor_trip"), events(["get_alarm", source, "search_procedures"]), "m"
        )
        assert r.passed, (source, r.failures)
    r = score_case(case("q4_motor_trip"), events(["get_alarm", "search_procedures"]), "m")
    assert not r.passed

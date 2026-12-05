"""Live eval scoring (FLOW-04, CLI-12): the acceptance scenario plus the six example questions,
scored on structure, not wording. The live test (tests/live) runs real Claude over the real
services and feeds the run events here; this module is pure, so it is unit tested offline.

What a case checks:
- the checker passed and the answer shipped without checker warnings;
- every evidence id the card cites resolves to a shown citation;
- the story's tools were used: each group in `tool_groups` needs at least one of its tools
  (the spec's question→story table, §4.3); the model picks the order and the arguments;
- the acceptance run flags the API-vs-procedure conflict; the consistency question compares.
Across all cases, at least 3 distinct tool paths show the planner is not a fixed sequence.
"""

from dataclasses import dataclass, field
from typing import Any

# Official prices, USD per million tokens: input, output, cache read, cache write (5-minute
# cache writes cost 1.25x input). Source: Claude API pricing, checked 2026-12-05.
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
AGENT_TOOLS = {"state_plan", "submit_answer"}  # the agent's own tools are not part of the path


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    tool_groups: list[frozenset[str]]
    needs_conflict: bool = False
    needs_consistency: bool = False
    alarm: tuple[str, str] | None = None  # (asset_id, alarm_name): sent as an Investigate click


def _g(*tools: str) -> frozenset[str]:
    return frozenset(tools)


CASES: list[Case] = [
    Case(
        "acceptance",
        "Investigate recurring high-severity alarms for Boiler Feed Pump 101 over the last 90 "
        "days, identify likely contributing factors, retrieve the relevant operating procedure, "
        "and provide recommended actions with source evidence.",
        [
            _g("search_assets"),
            _g("list_alarms", "summarize_alarms"),
            _g("correlate_alarms"),
            _g("get_operator_recommendations"),
            _g("search_procedures"),
        ],
        needs_conflict=True,
    ),
    Case(
        "q1_active_critical",
        "Show active critical alarms for Boiler Feed Pump 102 and recommend immediate actions.",
        [_g("list_alarms"), _g("get_operator_recommendations", "search_procedures")],
    ),
    Case(
        "q2_compressors",
        "Why are compressor discharge pressure alarms repeatedly occurring?",
        [_g("list_alarms", "summarize_alarms"), _g("correlate_alarms"), _g("search_procedures")],
    ),
    Case(
        "q3_priority",
        "Which alarm has the highest priority in EastRefinery, and why?",
        [_g("list_alarms"), _g("score_alarm_priority")],
    ),
    Case(
        "q4_motor_trip",
        "What related assets should be inspected for this motor trip alarm?",
        # Related equipment comes from asset metadata or from the recommendations' related
        # context (include_related defaults to true): either source is grounded.
        [
            _g("get_alarm", "list_alarms"),
            _g("get_asset_metadata", "get_operator_recommendations"),
            _g("search_procedures"),
        ],
        alarm=("M-501", "Motor Trip"),
    ),
    Case(
        "q5_procedure",
        "Which operating procedure applies to this alarm?",
        [_g("get_alarm"), _g("search_procedures")],
        alarm=("BFP-101", "Discharge Pressure Low"),
    ),
    Case(
        "q6_consistency",
        "Are the API recommendations consistent with the maintenance manual?",
        [_g("get_operator_recommendations"), _g("search_procedures")],
        needs_consistency=True,
        alarm=("BFP-101", "Discharge Pressure Low"),
    ),
]


@dataclass
class CaseResult:
    id: str
    question: str
    path: list[str]
    failures: list[str]
    cost_usd: float
    input_tokens: int
    output_tokens: int
    duration_s: float
    status: str
    notes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def estimate_cost_usd(
    model: str, input_tokens: int, output_tokens: int, cache_read: int, cache_write: int = 0
) -> float:
    """Unknown models are priced as Opus 5.5, the most expensive one we use (never under-report)."""
    p_in, p_out, p_read, p_write = PRICES.get(model, PRICES["claude-opus-5-5"])
    total = input_tokens * p_in + output_tokens * p_out + cache_read * p_read
    return (total + cache_write * p_write) / 1_000_000


def _cited_ids(card: dict[str, Any]) -> list[str]:
    groups = [c.get("evidence", []) for c in card.get("likely_causes", [])]
    groups += [card["consequence"].get("evidence", [])] if card.get("consequence") else []
    groups += [a.get("evidence", []) for a in card.get("recommended_actions", [])]
    groups += [c.get("evidence", []) for c in card.get("consistency", [])]
    return [eid for g in groups for eid in g]


def score_case(case: Case, events: list[dict[str, Any]], model: str) -> CaseResult:
    path: list[str] = []
    for e in events:
        if e["type"] == "tool_call_started" and e["tool"] not in AGENT_TOOLS:
            if e["tool"] not in path:
                path.append(e["tool"])
    turns = [e for e in events if e["type"] == "model_turn"]
    tokens = {
        k: sum(int(t.get(k, 0)) for t in turns)
        for k in ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
    }
    cost = estimate_cost_usd(
        model,
        tokens["input_tokens"],
        tokens["output_tokens"],
        tokens["cache_read_tokens"],
        tokens["cache_write_tokens"],
    )
    finished = next((e for e in reversed(events) if e["type"] == "run_finished"), None)
    status = finished["status"] if finished else "missing"
    duration_s = round(float(finished["duration_ms"]) / 1000, 1) if finished else 0.0

    failures: list[str] = []
    checks = [e for e in events if e["type"] == "checker"]
    answer = next((e for e in reversed(events) if e["type"] == "answer"), None)
    if answer is None:
        failures.append(f"no answer (run status {status})")
    else:
        if not checks or not checks[-1]["passed"]:
            failures.append("checker did not pass")
        if answer["checker_warnings"]:
            failures.append(f"shipped with checker warnings: {answer['checker_warnings']}")
        shown = {c["id"] for c in answer["citations"]}
        unresolved = sorted(set(_cited_ids(answer["card"])) - shown)
        if unresolved:
            failures.append(f"citations do not resolve: {unresolved}")
        verdicts = [c.get("verdict") for c in answer["card"].get("consistency", [])]
        if case.needs_conflict and "conflict" not in verdicts:
            failures.append("the API-vs-procedure conflict was not flagged")
        if case.needs_consistency and not verdicts:
            failures.append("no consistency comparison")
    for group in case.tool_groups:
        if not group & set(path):
            failures.append(f"no tool from {sorted(group)}")
    return CaseResult(
        case.id,
        case.question,
        path,
        failures,
        cost,
        tokens["input_tokens"] + tokens["cache_read_tokens"] + tokens["cache_write_tokens"],
        tokens["output_tokens"],
        duration_s,
        status,
    )


def distinct_paths(results: list[CaseResult]) -> int:
    """How many different tool sets the planner chose across the questions (CLI-12)."""
    return len({frozenset(r.path) for r in results})


def render_report(results: list[CaseResult], model: str, date: str) -> str:
    passed = sum(r.passed for r in results)
    total_cost = sum(r.cost_usd for r in results)
    lines = [
        f"# Live eval: {date}",
        "",
        f"- Model: `{model}`",
        f"- Passed: {passed} of {len(results)}",
        f"- Distinct tool paths: {distinct_paths(results)} (CLI-12 needs at least 3)",
        f"- Estimated cost: ${total_cost:.4f}",
        "",
        "Scored on structure, not wording (see `apps/backend/copilot/eval.py`).",
        "",
        "| Case | Result | Status | Tool path | Tokens in / out | Cost | Time | Failures |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.id} | {'PASS' if r.passed else 'FAIL'} | {r.status} | "
            f"{' → '.join(r.path) or '-'} | {r.input_tokens} / {r.output_tokens} | "
            f"${r.cost_usd:.4f} | {r.duration_s}s | {'; '.join(r.failures) or '-'} |"
        )
    return "\n".join(lines) + "\n"

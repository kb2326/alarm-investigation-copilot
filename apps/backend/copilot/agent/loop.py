"""The guided agent loop (spec §7.3).

The model chooses every tool; this code only runs them, records evidence, streams events, enforces
limits and runs the checker on the final answer. It talks to the model through the
provider-neutral ``LLMProvider`` interface (CLI-13).
"""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import structlog
from contracts import (
    Answer,
    AnswerCard,
    AnswerEnvelope,
    CheckerResult,
    ErrorEvent,
    ModelTurn,
    PassageBrief,
    Plan,
    ProcedureRef,
    Retrieval,
    RunEvent,
    RunFinished,
    RunStarted,
    ToolBrief,
    ToolCallFinished,
    ToolCallStarted,
    ToolsDiscovered,
)
from pydantic import ValidationError
from toolsources.outcome import ToolOutcome
from toolsources.retrieval import RetrievalResponse

from ..llm.base import LLMError, LLMProvider, LLMTurn, ToolUse
from ..settings import BackendSettings
from .checker import RunFacts, check, sanitize
from .conversation import Conversation
from .ledger import passage_excerpt, render_passages, render_tool_result, resolve_citations
from .playbook import system_prompt
from .registry import Registry, RunContext

log = structlog.get_logger("agent")

Emit = Callable[[RunEvent], Awaitable[None]]
ToolsFactory = Callable[[RunContext], Awaitable[tuple[Registry, str | None]]]

MAX_CHECKER_ATTEMPTS = 2
MAX_NUDGES = 2
UNAVAILABLE_MARKERS = ("unavailable", "not connected")
LIMIT_NUDGE = (
    "Limit reached: call submit_answer now with what you have. Set status to partial and list "
    "what is missing in gaps."
)
SUBMIT_NUDGE = "Finish by calling submit_answer with your structured answer."
LIMIT_REFUSED = "Not run: the tool-call or time limit is reached. Call submit_answer now."
ONE_ANSWER = "Only one submit_answer per turn is read; this one was ignored."
# Seconds allowed past AGENT_DEADLINE_S for the final model turn, so a run that hits the
# deadline can still submit what it has. Hard cap on a run: deadline + grace (+ one tool batch).
FINAL_GRACE_S = 30.0
CHECK_FAILED = "The answer did not pass the checks. Fix these and call submit_answer again:\n- "


class _Run:
    """State for one run of the agent."""

    def __init__(self, conv: Conversation, emit: Emit) -> None:
        self.run_id = uuid.uuid4().hex[:12]
        self.trace_id = uuid.uuid4().hex  # 32 hex chars: the W3C trace-id format
        self.conv = conv
        self.emit_fn = emit
        self.seq = 0
        self.started = time.perf_counter()
        self.tool_calls = 0
        self.failed: dict[str, bool] = {}  # tool -> whether its latest call hit an outage
        self.recommendations_seen = False
        self.procedures_seen = False
        self.low_confidence = False

    async def emit(self, event_cls: type[RunEvent], **fields: Any) -> None:
        self.seq += 1
        event = event_cls(
            run_id=self.run_id, trace_id=self.trace_id, seq=self.seq, ts=datetime.now(UTC), **fields
        )
        await self.emit_fn(event)

    def facts(self, degraded: str | None) -> RunFacts:
        failed = [t for t, down in self.failed.items() if down]
        if degraded:
            failed.insert(0, "mcp_server")
        return RunFacts(
            failed_tools=failed,
            recommendations_seen=self.recommendations_seen,
            procedures_seen=self.procedures_seen,
            low_confidence=self.low_confidence,
        )

    def ids(self) -> dict[str, str]:
        """The correlation fields every log line carries (OBS-01), stated explicitly."""
        return {
            "request_id": self.run_id,
            "trace_id": self.trace_id,
            "conversation_id": self.conv.id,
        }

    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000, 1)


class Agent:
    def __init__(
        self,
        provider: LLMProvider,
        tools: ToolsFactory,
        settings: BackendSettings,
        today: Callable[[], str] = lambda: datetime.now(UTC).date().isoformat(),
    ) -> None:
        self.provider = provider
        self._tools = tools
        self._settings = settings
        self._today = today

    async def run(
        self,
        conv: Conversation,
        text: str,
        emit: Emit,
        alarm_id: str | None = None,
        client_id: str = "backend",
    ) -> AnswerEnvelope | None:
        run = _Run(conv, emit)
        ctx = RunContext(trace_id=run.trace_id, conversation_id=conv.id, client_id=client_id)
        question = f"{text} (alarm_id: {alarm_id})" if alarm_id else text
        with structlog.contextvars.bound_contextvars(
            request_id=run.run_id, trace_id=run.trace_id, conversation_id=conv.id
        ):
            await run.emit(RunStarted, conversation_id=conv.id, question=question)
            try:
                registry, degraded = await self._tools(ctx)
                await run.emit(
                    ToolsDiscovered,
                    tools=[
                        ToolBrief(name=n, source=registry.get(n).source)  # type: ignore[union-attr]
                        for n in registry.names
                    ],
                    degraded=degraded is not None,
                    message=degraded,
                )
                return await self._loop(run, ctx, registry, degraded, question)
            except Exception:
                # A bug or an unexpected library error must still end the stream cleanly; the
                # details go to the logs, not to the user (they may hold internals).
                log.exception("run_crashed", **run.ids())
                await run.emit(
                    ErrorEvent, message="internal error: the run was stopped", retryable=True
                )
                await run.emit(RunFinished, status="failed", duration_ms=run.elapsed_ms())
                return None

    async def _loop(
        self, run: _Run, ctx: RunContext, registry: Registry, degraded: str | None, question: str
    ) -> AnswerEnvelope | None:
        s = self._settings
        system = system_prompt(self._today(), s.agent_max_turns, s.agent_max_tool_calls)
        messages: list[dict[str, Any]] = [
            *run.conv.history(),
            {"role": "user", "content": question},
        ]
        tools = registry.tool_defs()
        checker_attempts = 0
        nudges = 0
        limit_hit: str | None = None
        turn_no = 0
        while True:
            if limit_hit is None:
                limit_hit = self._limit(run, turn_no)
                if limit_hit is not None:
                    messages.append({"role": "user", "content": LIMIT_NUDGE})
            elif limit_hit == "final":
                return await self._finish_partial(
                    run, question, f"limit reached ({limit_hit})", degraded
                )
            turn_no += 1
            try:
                async with asyncio.timeout(max(self._remaining(run), 0.0) + FINAL_GRACE_S):
                    turn = await self._model_turn(run, system, messages, tools, turn_no)
            except TimeoutError:
                return await self._deadline(run, question, degraded, "waiting for the model")
            if turn is None:  # LLM error: already reported
                return await self._finish_partial(
                    run, question, "the model request failed", degraded, status="failed"
                )
            if not turn.usable:
                await run.emit(
                    ErrorEvent,
                    message=f"model turn ended with {turn.stop_reason}; "
                    "its tool calls were not run",
                    retryable=False,
                )
                return await self._finish_partial(
                    run, question, f"the model stopped ({turn.stop_reason})", degraded
                )
            messages.append({"role": "assistant", "content": turn.content})
            if not turn.tool_uses:
                if limit_hit is not None or nudges >= MAX_NUDGES:
                    return await self._finish_partial(
                        run,
                        question,
                        f"limit reached ({limit_hit})" if limit_hit else "no answer was submitted",
                        degraded,
                    )
                nudges += 1
                messages.append({"role": "user", "content": SUBMIT_NUDGE})
                continue
            submits = [u for u in turn.tool_uses if u.name == "submit_answer"]
            answer_use = submits[0] if submits else None
            others = [u for u in turn.tool_uses if u.name != "submit_answer"]
            room = 0 if limit_hit else max(s.agent_max_tool_calls - run.tool_calls, 0)
            allowed, refused = others[:room], others[room:]
            try:
                async with asyncio.timeout(max(self._remaining(run), 1.0)):
                    results = await asyncio.gather(
                        *(self._call(run, ctx, registry, u) for u in allowed)
                    )
            except TimeoutError:
                return await self._deadline(run, question, degraded, "waiting for tools")
            blocks = list(results)
            blocks += [self._result_block(u.id, LIMIT_REFUSED, is_error=True) for u in refused]
            blocks += [self._result_block(u.id, ONE_ANSWER, is_error=True) for u in submits[1:]]
            if answer_use is not None:
                checker_attempts += 1
                card, issues = self._parse_and_check(answer_use, run, degraded)
                await run.emit(
                    CheckerResult, passed=not issues, issues=issues, attempt=checker_attempts
                )
                # After a limit there is no further turn, so this answer is the last try.
                last_try = checker_attempts >= MAX_CHECKER_ATTEMPTS or limit_hit is not None
                if card is not None and not issues:
                    return await self._finish(run, question, card, [])
                if card is not None and last_try:
                    # Fail closed: drop what breaks the evidence rules before anything is shown.
                    clean, removed = sanitize(card, run.conv.ledger, run.facts(degraded))
                    return await self._finish(run, question, clean, issues + removed)
                blocks.append(
                    self._result_block(
                        answer_use.id,
                        CHECK_FAILED + "\n- ".join(issues),
                        is_error=True,
                    )
                )
                if last_try:
                    messages.append({"role": "user", "content": blocks})
                    return await self._finish_partial(
                        run, question, "the answer could not be validated", degraded
                    )
            messages.append({"role": "user", "content": blocks})
            if limit_hit is not None:
                limit_hit = "final"

    def _remaining(self, run: _Run) -> float:
        return self._settings.agent_deadline_s - (time.perf_counter() - run.started)

    async def _deadline(
        self, run: _Run, question: str, degraded: str | None, where: str
    ) -> AnswerEnvelope | None:
        limit = f"{self._settings.agent_deadline_s:g} s"
        await run.emit(
            ErrorEvent, message=f"deadline reached ({limit}) while {where}", retryable=True
        )
        return await self._finish_partial(run, question, f"deadline reached ({limit})", degraded)

    def _limit(self, run: _Run, turn_no: int) -> str | None:
        s = self._settings
        if turn_no >= s.agent_max_turns:
            return f"{s.agent_max_turns} turns"
        if run.tool_calls >= s.agent_max_tool_calls:
            return f"{s.agent_max_tool_calls} tool calls"
        if (time.perf_counter() - run.started) >= s.agent_deadline_s:
            return f"{s.agent_deadline_s:g} s"
        return None

    async def _model_turn(
        self,
        run: _Run,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        turn_no: int,
    ) -> LLMTurn | None:
        try:
            turn = await self.provider.turn(system, messages, tools)
        except LLMError as exc:
            await run.emit(ErrorEvent, message=str(exc), retryable=exc.retryable)
            log.warning("llm_error", error=str(exc), retryable=exc.retryable)
            return None
        await run.emit(
            ModelTurn,
            turn=turn_no,
            latency_ms=turn.latency_ms,
            input_tokens=turn.input_tokens,
            output_tokens=turn.output_tokens,
            cache_read_tokens=turn.cache_read_tokens,
            cache_write_tokens=turn.cache_write_tokens,
            stop_reason=turn.stop_reason,
        )
        log.info(
            "llm_turn",
            **run.ids(),
            provider=self.provider.name,
            turn=turn_no,
            llm_latency_ms=turn.latency_ms,
            llm_input_tokens=turn.input_tokens,
            llm_output_tokens=turn.output_tokens,
            llm_cache_read_tokens=turn.cache_read_tokens,
            llm_cache_write_tokens=turn.cache_write_tokens,
            stop_reason=turn.stop_reason,
        )
        return turn

    @staticmethod
    def _result_block(tool_use_id: str, text: str, is_error: bool = False) -> dict[str, Any]:
        return {
            "type": "tool_result",
            "tool_use_id": tool_use_id,
            "content": text,
            "is_error": is_error,
        }

    async def _call(
        self, run: _Run, ctx: RunContext, registry: Registry, use: ToolUse
    ) -> dict[str, Any]:
        tool = registry.get(use.name)
        source = tool.source if tool else "mcp"
        call_id = use.id
        run.tool_calls += 1
        await run.emit(
            ToolCallStarted, call_id=call_id, tool=use.name, source=source, args=use.input
        )
        outcome = await registry.invoke(use.name, use.input, ctx)
        if use.name == "state_plan" and outcome.status == "ok":
            await run.emit(
                Plan,
                intent=str(use.input.get("intent", "")),
                steps=[str(x) for x in use.input.get("steps", [])],
            )
            text, evidence = "Plan recorded.", None
        elif use.name == "search_procedures" and outcome.status == "ok":
            text, evidence = await self._passages(run, call_id, use, outcome)
        else:
            evidence = run.conv.ledger.add_tool(use.name, use.input, outcome)
            text = render_tool_result(evidence, outcome)
            if use.name == "get_operator_recommendations" and outcome.status == "ok":
                run.recommendations_seen = True
        down = outcome.status == "error" and any(
            m in outcome.text.lower() for m in UNAVAILABLE_MARKERS
        )
        if outcome.status == "ok" or down:
            run.failed[use.name] = down  # a later success clears an earlier outage
        await run.emit(
            ToolCallFinished,
            call_id=call_id,
            tool=use.name,
            status=outcome.status,
            duration_ms=outcome.duration_ms,
            attempts=outcome.attempts,
            evidence_id=evidence,
            result=text[:8000],
            upstream=outcome.upstream,
        )
        fields: dict[str, Any] = {
            **run.ids(),
            "mcp_server": "alarm-management" if source == "mcp" else source,
            "mcp_tool": use.name,
            "tool_duration_ms": outcome.duration_ms,
            "tool_outcome": outcome.status,
            "api_status": outcome.api_status,
            "retry_count": max(outcome.attempts - 1, 0),
        }
        if use.name == "search_procedures" and outcome.structured:
            resp = RetrievalResponse.model_validate(outcome.structured)
            fields |= {
                "retrieval_query": use.input.get("query"),
                "retrieved_doc_ids": [p.doc_id for p in resp.results],
                "retrieval_scores": [round(p.score, 4) for p in resp.results],
            }
        log.info("tool_call", **fields)
        return self._result_block(use.id, text, is_error=outcome.status == "error")

    async def _passages(
        self, run: _Run, call_id: str, use: ToolUse, outcome: ToolOutcome
    ) -> tuple[str, str | None]:
        resp = RetrievalResponse.model_validate(outcome.structured)
        ids = run.conv.ledger.add_passages(resp.results)
        run.procedures_seen = run.procedures_seen or bool(resp.results)
        run.low_confidence = run.low_confidence or (resp.low_confidence and bool(resp.results))
        passages = [
            PassageBrief(
                d_id=d,
                chunk_id=p.chunk_id,
                doc_id=p.doc_id,
                title=p.title,
                section_path=p.section_path,
                revision=p.revision,
                excerpt=passage_excerpt(p.text),
                score=p.score,
                suspicious=p.suspicious,
            )
            for d, p in zip(ids, resp.results, strict=True)
        ]
        filters = {k: v for k, v in use.input.items() if k != "query"}
        await run.emit(
            Retrieval,
            call_id=call_id,
            query=str(use.input.get("query", "")),
            filters=filters,
            passages=passages,
            low_confidence=resp.low_confidence,
        )
        return render_passages(run.conv.ledger, ids, resp.low_confidence, resp.reason), ", ".join(
            ids
        ) or None

    def _parse_and_check(
        self, use: ToolUse, run: _Run, degraded: str | None
    ) -> tuple[AnswerCard | None, list[str]]:
        try:
            card = AnswerCard.model_validate(use.input)
        except ValidationError as exc:
            problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:8]]
            return None, [f"the answer does not match the schema: {p}" for p in problems]
        return card, check(card, run.conv.ledger, run.facts(degraded))

    async def _finish(
        self, run: _Run, question: str, card: AnswerCard, warnings: list[str]
    ) -> AnswerEnvelope:
        citations = resolve_citations(card, run.conv.ledger)
        envelope = AnswerEnvelope(card=card, citations=citations, checker_warnings=warnings)
        await run.emit(Answer, card=card, citations=citations, checker_warnings=warnings)
        status = "complete" if card.status == "complete" and not warnings else "partial"
        await run.emit(RunFinished, status=status, duration_ms=run.elapsed_ms())
        run.conv.add_run(question, card)
        log.info(
            "run_finished",
            **run.ids(),
            status=status,
            duration_ms=run.elapsed_ms(),
            tool_calls=run.tool_calls,
        )
        return envelope

    async def _finish_partial(
        self, run: _Run, question: str, reason: str, degraded: str | None, status: str = "partial"
    ) -> AnswerEnvelope:
        """An answer built from the evidence gathered so far, when no valid answer was submitted."""
        ledger = run.conv.ledger
        seen = [f"{e.id} {e.tool}" for e in ledger.tools.values()]
        procedures = list(
            {
                (d.passage.doc_id, d.passage.title, d.passage.section_path)
                for d in ledger.docs.values()
            }
        )
        gaps = [f"investigation incomplete: {reason}", *run.facts(degraded).failed_tools]
        card = AnswerCard(
            status="partial",
            question=question,
            asset=None,
            what_we_saw=(
                "The investigation stopped before a checked answer was ready. Evidence "
                f"gathered: {', '.join(seen) if seen else 'none'}."
            ),
            alarm_summary=None,
            likely_causes=[],
            consequence=None,
            recommended_actions=[],
            consistency=[],
            procedures=[
                ProcedureRef(doc_id=d, title=t, section_path=s) for d, t, s in sorted(procedures)
            ],
            gaps=gaps,
            clarifying_question=None,
        )
        await run.emit(Answer, card=card, citations=[], checker_warnings=[])
        final = "failed" if status == "failed" else "partial"
        await run.emit(RunFinished, status=final, duration_ms=run.elapsed_ms())
        run.conv.add_run(question, card)
        log.info(
            "run_finished", **run.ids(), status=final, reason=reason, duration_ms=run.elapsed_ms()
        )
        return AnswerEnvelope(card=card, citations=[], checker_warnings=[])


def summary_json(envelope: AnswerEnvelope) -> str:
    return json.dumps(envelope.model_dump(mode="json"))

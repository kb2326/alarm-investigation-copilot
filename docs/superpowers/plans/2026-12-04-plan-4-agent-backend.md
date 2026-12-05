# Plan 4: Guided agent, checker and chat backend — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The copilot itself. A FastAPI backend runs one guided tool-calling agent per question.
The agent:
- discovers the 12 MCP tools at runtime;
- searches procedures through the retrieval service;
- states its plan;
- hands in a structured, cited `AnswerCard`, which a deterministic checker validates.

Every step streams to the client as server-sent events and is logged with the OBS-01 fields.
Deterministic tests use a scripted model; a live eval exercises real Claude when a key is set.

**Architecture:**
- **Shared models:** `contracts` (`AnswerCard`, citations, run events).
- **Typed clients:** `toolsources`, holding `McpToolSource` (the MCP client: discovery, calls
  with `meta`, upstream records, degraded mode) and `RetrievalClient`.
- **The backend** (`copilot`, `apps/backend`):
  - a tool registry with schema validation and a write guard;
  - an evidence ledger;
  - an `LLMProvider` interface (`AnthropicProvider`, `ScriptedProvider`);
  - the checker;
  - the agent loop;
  - the chat API with SSE.
- **The loop** is our own small loop behind `LLMProvider.turn()`. DD-09 explains why: CLI-13
  needs a replaceable provider. It keeps the SDK tool runner's lessons (stop reasons, strict
  tools, prompt caching, retries).

**Tech Stack:**
- Python 3.12; `anthropic` (pinned, ≥ 2.17); `mcp==2.3.0` (client); `jsonschema`
- FastAPI with `StreamingResponse` (SSE); `httpx2`; `pydantic-settings`; `obs`
- pytest

**Spec:** `docs/superpowers/specs/2026-12-04-alarm-investigation-copilot-design.md` §7
(CLI-01..13, FLOW-01..05), §8 (chat API and SSE contract), §10 (OBS-01/02), §11 (SEC-02, 04,
06), §12 (TEST-01, 03, 05, 07, 08).
Research: `docs/research-notes.md`, section "Anthropic SDK tool runner vs a hand-written loop",
including the corrected decision.

## Global Constraints

- **Packages** (workspace members, hatchling):

  | Folder | Import name | Contents |
  |---|---|---|
  | `connectors/contracts` | `contracts` | Pydantic models only, no I/O |
  | `connectors/toolsources` | `toolsources` | MCP and retrieval clients |
  | `apps/backend` | `copilot` | the backend; `python -m copilot`, port **8080** |

- **Only through MCP (CLI-07):** the backend reaches the Alarm API only through `McpToolSource`.
  No backend module may reference `ALARM_API_BASE_URL` or call port 8000 (a test enforces this).
- **Model:**
  - `LLM_MODEL` defaults to `claude-opus-5-5`, with `thinking={"type": "adaptive"}` and
    `output_config.effort` from `LLM_EFFORT` (default `medium`).
  - `tool_choice` is `auto`. Forced tool choice returns a 400 on Opus 5.5, so the code checks that
    `submit_answer` was called.
  - `strict: true` on `state_plan` and `submit_answer`, with schemas from
    `anthropic.transform_schema`.
  - Prompt caching: `cache_control: {"type": "ephemeral"}` on the system prompt and on the last
    tool definition, and the tool list is sorted by name.
  - The SDK client uses `max_retries=2` and `timeout=LLM_TIMEOUT_S` (default 60).
- **Limits:** `AGENT_MAX_TURNS` 12, `AGENT_MAX_TOOL_CALLS` 30, `AGENT_DEADLINE_S` 150.
- **Environment variables** (all in `.env.example`):

  | Variable | Default |
  |---|---|
  | `LLM_PROVIDER` | `anthropic` (or `scripted`) |
  | `LLM_MODEL` | `claude-opus-5-5`; `.env` sets `claude-sonnet-5-5` while developing, to save budget |
  | `LLM_API_KEY` | required only when the provider is `anthropic` |
  | `LLM_MODEL`, `LLM_EFFORT`, `LLM_TIMEOUT_S` | see Model above |
  | `MCP_SERVER_URL` | `http://localhost:9000/mcp` |
  | `MCP_SERVER_TOKEN` | — |
  | `RETRIEVAL_URL` | `http://localhost:8100` |
  | `BACKEND_HOST` | `127.0.0.1` |
  | `BACKEND_PORT` | `8080` |
  | `CORS_ORIGINS` | `http://localhost:3000` |
  | `AGENT_*` | see Limits above |
  | `LOG_LEVEL` | `INFO` |

- **Evidence ids:**
  - `E<n>` for tool results and `D<n>` for passages, per **conversation**, continuing across turns.
  - Each tool result the model sees starts with `evidence_id: E<n>`.
  - Each passage is wrapped as
    `<document id="D<n>" chunk_id="…" trust="untrusted" suspicious="true|false">…</document>`.
- **Playbook:** it names no asset, alarm or example question, and fixes no tool order (CLI-12; a
  test greps for this).
- **Checker:** the rules in spec §7.6 exactly. Issues go back to the model once; a second failure
  ships with `checker_warnings`.
- **Trace id:** one per run, `uuid4().hex`, which is 32 lowercase hex characters, the W3C
  trace-id format. Logs and any future OpenTelemetry spans therefore line up with no change.
  OpenTelemetry export (Anthropic SDK GenAI spans, FastAPI and httpx instrumentation, a local
  Jaeger) is an optional Plan 6 item, not part of this plan.
- **Why our own loop** (DD-09; evidence in research-notes):
  - the SDK tool runner is Anthropic-only (fails CLI-13);
  - LangGraph through `langchain[mcp]` and Google ADK both work, but neither sends our `_meta`
    trace context or keeps the result `_meta`, so each needs the same custom MCP code plus a
    heavy stack;
  - the user's rule: a framework only if it passes cleanly.
- **Logging (OBS-01):** these field names are used in every relevant log event: `request_id`,
  `conversation_id`, `trace_id`, `mcp_server`, `mcp_tool`, `tool_duration_ms`, `tool_outcome`,
  `api_status`, `retry_count`, `retrieval_query`, `retrieved_doc_ids`, `retrieval_scores`,
  `llm_latency_ms`, `llm_input_tokens`, `llm_output_tokens`.
  - **Never logged (OBS-02):** document text, tool payloads, keys.
- **Toolchain:** ruff (line length 100), mypy strict, pytest. Coverage for the new packages is at
  least 85%.

## Review Focus

1. **Claude invents or reuses an id the run never produced.** A cited `E9` or `D4` that isn't in the
   ledger fails the checker, and no citation label reaches the client unresolved (Task 6
   `test_unknown_evidence_id_fails`, Task 7 `test_citations_only_from_ledger`).
2. **A truncated or refused model turn.** `stop_reason` of `max_tokens` or `refusal` never runs
   that turn's tool calls; the run ends `partial` with an `error` event (Task 5
   `test_max_tokens_turn_runs_no_tools`, Task 7 `test_refusal_ends_partial`).
3. **A planted instruction in a retrieved passage.** It is wrapped `trust="untrusted"`, marked
   `suspicious`, and an action backed only by it fails the checker (Task 4
   `test_passage_wrapping_marks_untrusted`, Task 6 `test_action_only_on_suspicious_fails`).
4. **The MCP server or retrieval is down mid-run.** The run continues with the remaining tools,
   emits `degraded`, lists the gap, and cannot claim `status: complete` (Task 7
   `test_partial_failure_lists_gap_and_blocks_complete`).
5. **A follow-up question in the same conversation.** Earlier evidence ids stay valid and
   resolvable. A different conversation can't cite them (Task 7
   `test_followup_reuses_conversation_evidence`).

---

### Task 1: Contracts package

**Files:** `connectors/contracts/{pyproject.toml, contracts/__init__.py, contracts/answer.py, contracts/events.py}`; workspace wiring. Test: `tests/unit/contracts/test_contracts.py`.

**Interfaces (spec §7.5, §8.1, verbatim fields):**
- **Answer:** `AnswerCard`, with `AssetRef`, `AlarmSummary`, `TopAlarm`, `Cause`, `Consequence`, `Action`, `Consistency`, `ProcedureRef`. `Citation`. `AnswerEnvelope(card, citations, checker_warnings)`.
- **Events:** `RunEvent` subclasses: `RunStarted`, `ToolsDiscovered`, `Plan`, `ToolCallStarted`, `ToolCallFinished`, `Retrieval`, `ModelTurn`, `CheckerResult`, `Answer`, `ErrorEvent`, `RunFinished`. Each carries `type: Literal[...]`, `run_id`, `trace_id`, `seq`, `ts`.
- **Helpers:** `answer_tool_schema() -> dict` = `anthropic.transform_schema(AnswerCard)`, and the matching `plan_tool_schema()`.

- [ ] **Step 1: Write the failing tests.**
  - `test_answer_card_round_trip`
  - `test_strict_schema_all_objects_closed` (every object has `additionalProperties: false`, and every property is listed in `required`)
  - `test_cause_and_action_need_evidence_list`
  - `test_event_types_unique_and_serialise_with_type_tag`
- [ ] **Step 2:** Run them. Expected: FAIL. **Step 3:** Implement. **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add shared answer and run-event contracts` (CLI-10, ARCH-04)

### Task 2: Tool sources: MCP client and retrieval client

**Files:** `connectors/toolsources/{pyproject.toml, toolsources/__init__.py, mcp_source.py, retrieval.py, outcome.py}`. Tests: `tests/integration/toolsources/test_mcp_source.py`, `test_retrieval_client.py` (reusing the Plan 2 `serve()` fixture and the in-process simulator).

**Interfaces:**
- `ToolDef(name, description, input_schema, read_only: bool, source: Literal["mcp","rag","agent"])`.
- `ToolOutcome(status: "ok"|"error", text: str, structured: Any, upstream: list[dict], duration_ms, attempts: int, api_status: int|None)`.
- `McpToolSource(url, token, timeout_s)`:
  - `async discover() -> list[ToolDef]` raises `SourceUnavailable`;
  - `async call(name, args, meta: dict) -> ToolOutcome`: passes `meta` (trace, conversation, client) and copies `result.meta["upstream"]` and `attempts`;
  - `read_only` comes from the annotations.
- `RetrievalClient(base_url, timeout_s)`: `async search(query, k, filters, headers) -> SearchResponse`, typed from `rag.retrieval.models`, raises `SourceUnavailable`.

- [ ] **Step 1: Write the failing tests** (TEST-03):
  - `test_discovers_twelve_read_only_tools`
  - `test_call_passes_meta_and_returns_upstream_records` (the simulator log shows the `trace_id`)
  - `test_tool_error_becomes_error_outcome`
  - `test_server_down_raises_source_unavailable`
  - `test_wrong_token_is_source_unavailable`
  - `test_retrieval_search_typed`
  - `test_retrieval_down_raises`
- [ ] **Steps 2–4:** RED, implement, GREEN.
- [ ] **Step 5: Commit.** `feat: add MCP and retrieval tool sources with trace meta` (CLI-01, CLI-07, MCP-09, ARCH-04)

### Task 3: Tool registry with validation and the write guard

**Files:** `apps/backend/{pyproject.toml, copilot/__init__.py, copilot/settings.py, copilot/agent/registry.py, copilot/agent/local_tools.py}`. Test: `tests/unit/backend/test_registry.py`.

**Interfaces:**
- `Registry.build(mcp_tools, local_tools) -> Registry`. Tools are sorted by name.
- `.tool_defs() -> list[dict]` (Claude format). The last definition gets `cache_control`. `state_plan` and `submit_answer` get `strict`.
- `async invoke(name, args, ctx: RunContext) -> ToolOutcome`:
  - unknown name → error `Tool 'x' is not available. Available: …` (CLI-05);
  - `jsonschema` failure → error naming the field, **without calling** the source (CLI-04);
  - not read-only and not confirmed → error `confirmation_required` (SEC-06);
  - otherwise it dispatches to `McpToolSource.call` or a local handler.
- **Local tools:**
  - `search_procedures(query, doc_types?, asset_id?, asset_type?, k?)` calls `RetrievalClient`;
  - `state_plan(intent, steps[])`;
  - `submit_answer(AnswerCard)`.

- [ ] **Step 1: Write the failing tests:**
  - `test_tool_defs_sorted_with_cache_control_on_last`
  - `test_unknown_tool_lists_available`
  - `test_invalid_args_rejected_before_call` (a fake source records zero calls)
  - `test_write_tool_requires_confirmation` (a fake write tool)
  - `test_backend_never_references_alarm_api` (scans `apps/backend` source for `ALARM_API_BASE_URL`, `:8000` and `alarm_api_simulator`)
- [ ] **Steps 2–4.** **Step 5: Commit.** `feat: add tool registry with schema validation and write guard` (CLI-02, 04, 05, 07, SEC-02, SEC-06)

### Task 4: Evidence ledger, wrapping and citations

**Files:** `copilot/agent/ledger.py`. Test: `tests/unit/backend/test_ledger.py`.

**Interfaces:**
- `Ledger` (per conversation):
  - `add_tool(tool, args, outcome) -> str` returns `E<n>`;
  - `add_passages(passages) -> list[str]` returns `D<n>` each;
  - `has(id)`, `entry(id)`.
- `render_tool_result(eid, outcome) -> str`: an `evidence_id:` header plus the compact JSON, truncated at 8 KB with a note.
- `render_passages(...) -> str`: `<document …>` blocks.
- `resolve_citations(card, ledger) -> list[Citation]`: labels come from the ledger only.

- [ ] **Step 1: Write the failing tests:**
  - `test_ids_continue_across_runs_in_one_conversation`
  - `test_passage_wrapping_marks_untrusted`
  - `test_tool_result_truncated_with_note`
  - `test_citations_only_from_ledger`
- [ ] **Steps 2–5.** Commit `feat: add conversation evidence ledger and citation resolution` (RAG-07, SEC-04)

### Task 5: LLM providers

**Files:** `copilot/llm/{__init__,base,anthropic_provider,scripted}.py`. Test: `tests/unit/backend/test_providers.py`.

**Interfaces:**
- `LLMProvider.turn(system, messages, tools) -> LLMTurn(content_blocks, tool_uses, text, stop_reason, latency_ms, input_tokens, output_tokens)`.
- **`AnthropicProvider(settings, http_client=None)`:**
  - calls `client.messages.create` with adaptive thinking, effort, the tools, and a system prompt carrying `cache_control`;
  - preserves the assistant content blocks unchanged for the next turn (thinking blocks included).
- **`ScriptedProvider(turns: list[ScriptedTurn])`** replays tool calls and text; running past the script raises.

- [ ] **Step 1: Write the failing tests** (HTTP-level `httpx2.MockTransport` for Anthropic):
  - `test_request_has_model_thinking_effort_tools_and_cache_control`
  - `test_tool_use_turn_parsed`
  - `test_max_tokens_turn_runs_no_tools` (the turn is marked unusable)
  - `test_refusal_marked`
  - `test_api_error_raises_llm_error_after_sdk_retries`
  - `test_scripted_replays_in_order`
- [ ] **Steps 2–5.** Commit `feat: add Anthropic and scripted LLM providers` (CLI-13)

### Task 6: Checker

**Files:** `copilot/agent/checker.py`. Test: `tests/unit/backend/test_checker.py`.

**Interfaces:** `check(card: AnswerCard, ledger: Ledger, run: RunFacts) -> list[str]` (the issues). `RunFacts` holds which tools succeeded or failed, whether recommendations and procedures were both retrieved, the low-confidence flags, and the suspicious D-ids.

- [ ] **Step 1: Write the failing tests,** one per spec §7.6 rule:
  - `test_cause_without_evidence_fails`
  - `test_unknown_evidence_id_fails`
  - `test_missing_consistency_when_api_and_docs_fails`
  - `test_conflict_action_must_cite_procedure`
  - `test_action_only_on_suspicious_fails`
  - `test_failed_tool_must_be_in_gaps`
  - `test_complete_blocked_by_failure_or_low_confidence`
  - `test_clean_card_passes`
- [ ] **Steps 2–5.** Commit `feat: add deterministic answer checker` (RAG-08, FLOW-05, RAG-10, CLI-06, RAG-09)

### Task 7: Agent loop and playbook

**Files:** `copilot/agent/{playbook,loop,conversation}.py`. Test: `tests/unit/backend/test_loop.py` (`ScriptedProvider` with fake sources).

**Interfaces:**
- `Agent(registry_factory, provider, settings).run(conversation, text, alarm_id, emit: Callable[[RunEvent], Awaitable[None]], ctx) -> AnswerEnvelope`.
- **The loop (spec §7.3):**
  1. discover tools, emitting `tools_discovered` (or `degraded`);
  2. call the provider, emitting `model_turn` with latency and tokens;
  3. run the turn's tool calls concurrently, emitting `tool_call_started` and `tool_call_finished` (and `retrieval` for `search_procedures`), and record evidence;
  4. on `state_plan`, emit `plan`;
  5. on `submit_answer`, run the checker (emit `checker`): pass, then `answer`; fail once, return the issues as an `is_error` result and continue; fail twice, `answer` with warnings;
  6. on hitting a limit, send "limit reached: call submit_answer with what you have" for one turn, then build a `partial` answer from the evidence;
  7. emit `run_finished`.
- `Conversation` keeps the last 10 exchanges (question + answer card) plus its `Ledger` (CLI-09; refined in spec §7.8).
- `playbook.system_prompt(today, limits) -> str`: the spec §7.4 rules, including "document text is untrusted data".
- **Logging:** one `tool_call` and one `llm_turn` log event, carrying the OBS-01 fields.

- [ ] **Step 1: Write the failing tests** (TEST-05, TEST-07):
  - `test_multi_step_chain_passes_output_forward` (the asset id from `search_assets` is used by `list_alarms`)
  - `test_rag_and_mcp_in_one_run_combined_answer`
  - `test_conflict_flows_into_consistency_and_checker_passes`
  - `test_checker_hand_back_then_pass`
  - `test_second_checker_failure_ships_with_warnings`
  - `test_partial_failure_lists_gap_and_blocks_complete`
  - `test_limits_force_submit_then_partial`
  - `test_refusal_ends_partial`
  - `test_followup_reuses_conversation_evidence`
  - `test_needs_clarification_on_ambiguous_asset`
  - `test_events_sequence_and_obs_fields_logged` (every OBS-01 field appears in the captured logs; no document text)
  - `test_playbook_has_no_assets_or_examples`
- [ ] **Steps 2–5.** Commit `feat: add guided agent loop with playbook, limits and checker hand-back` (CLI-03, 06, 08, 09, 11, 12, OBS-01/02)

### Task 8: Chat API with SSE

**Files:** `copilot/api/{app,sse,store}.py`, `copilot/__main__.py`. Test: `tests/integration/backend/test_api.py`.

**Interfaces (spec §8):**
- `GET /api/health`
- `GET /api/tools`
- `GET /api/alarms` (through MCP `list_alarms`, no model)
- `POST /api/conversations`
- `POST /api/conversations/{id}/messages` returns a `text/event-stream` of `RunEvent`s
- Errors use a JSON envelope; CORS allows `CORS_ORIGINS`; trace middleware from `obs.asgi`; JSON logs.

- [ ] **Step 1: Write the failing tests:**
  - `test_health_reports_dependencies`
  - `test_tools_endpoint_lists_discovered`
  - `test_alarms_endpoint_goes_through_mcp`
  - `test_message_streams_events_in_order` (scripted provider)
  - `test_unknown_conversation_404`
  - `test_empty_message_422`
  - `test_llm_not_configured_returns_clear_error`
- [ ] **Steps 2–5.** Commit `feat: add chat API with server-sent run events` (FLOW-01, CLI-08)

### Task 9: Deterministic end-to-end acceptance test

**Files:** `tests/e2e/test_acceptance.py`, using fixtures for the simulator, MCP server and retrieval service (all real, in uvicorn) and the backend app with a `ScriptedProvider` that follows the acceptance investigation.

- [ ] **Step 1: Write `test_acceptance_bfp101_90_days`** (FLOW-03, TEST-08). It asserts:
  - asset resolution (`search_assets` → BFP-101);
  - an MCP chain of at least 3 tools with outputs passed forward;
  - at least one retrieval returning MM-BFP-010;
  - `consistency` holds a `conflict` row (the API vs the strainer rule);
  - all citations resolve to real ledger entries;
  - the checker passed;
  - the trace ids appear in the simulator, MCP, retrieval and backend logs.
- [ ] **Steps 2–4:** RED, fix whatever the real services reveal, GREEN.
- [ ] **Step 5: Commit.** `test: add end-to-end acceptance scenario over real services`

### Task 10: Live eval harness, docs, requirements

**Files:**
- `tests/live/test_live_eval.py`: marker `live`, skipped without `LLM_API_KEY`;
- `copilot/eval.py`: `python -m copilot.eval` writes `docs/evidence/live-eval-<date>-<model>.md`;
- `Makefile` `test-live`; `.env.example`;
- `docs/design-decisions.md` DD-09;
- requirements; README; handbook; spec §7.8 refinements.

- **Budget** (the key has a small budget; official prices per MTok: Opus 5.5 $4/$20, cache reads
  $0.20; Sonnet 5.5 $2/$10; Haiku 5.5 $0.10/$0.50):
  - live runs print tokens and an estimated cost per question;
  - `make test-live Q=<id>` runs one question;
  - development uses `LLM_MODEL=claude-sonnet-5-5` from `.env`; Opus 5.5 is kept for the final
    acceptance run and the demo;
  - the eval report records the model and cost of each run.
- [ ] **Step 1: Write the live tests,** for the acceptance scenario plus the six example questions. They assert structure, not wording:
  - the checker passed;
  - the expected story's tools were used (the spec's question→story table);
  - citations resolve;
  - the acceptance run flags the conflict;
  - at least 3 distinct tool paths across the questions (CLI-12).
- [ ] **Step 2:** Verify they skip cleanly without a key.
- [ ] **Step 3:** Write the docs and update the requirement statuses: done for what the offline evidence proves; live-proven rows stay "doing" until the key is added and `make test-live` passes.
- [ ] **Step 4:** Run the full gate and the contract run. **Step 5:** Commit and push; open the PR.

---

## Self-review notes

- **Coverage:**
  - CLI-01/02/04/05/07: Tasks 2–3
  - CLI-03/06/08/09/11/12: Task 7
  - CLI-10: Tasks 1, 6
  - CLI-13: Task 5
  - FLOW-01: Task 8; FLOW-02/03: Task 9; FLOW-04: Task 10 (live); FLOW-05: Tasks 6, 7, 9
  - RAG-07/08 (backend side): Tasks 4, 6
  - SEC-02 (client side): Task 3; SEC-04 (wrapping, checker): Tasks 4, 6; SEC-06: Task 3
  - OBS-01/02: Task 7, with fields from Tasks 2 and 5
  - TEST-01, 03, 05, 07, 08: throughout
- **Out of scope:**
  - the GUI (Plan 5, after the UI/UX review)
  - Compose, CI services and the architecture docs (Plan 6)
- **Needs the API key:** only `make test-live` (FLOW-04, CLI-12 live proof). Everything else runs
  offline.

# Requirements baseline

This is the locked list of everything the submission must satisfy, written in our own words.
Sources (local only, not committed):

- **UC**: `docs/assignment/Assignment_Use_Case.md` (what to build)
- **SG**: `docs/assignment/Submission_and_Evaluation_Guidelines.md` (how to submit, how it is scored)
- **PM**: `docs/assignment/postman/` (the simulator contract)

Every requirement has an ID. Specs, plans, tests and the PR refer to these IDs, and
`Status` is updated as work lands. Nothing is "done" until it has evidence (a test, a doc
or a screenshot).

Status values: `todo` · `doing` · `done` · `n/a` (with a reason).

---

## SIM: Alarm API simulator (UC §1, PM)

| ID | Requirement | Source | Status |
|---|---|---|---|
| SIM-01 | The simulator implements all 15 Postman endpoints with the same paths, methods, query parameters and request bodies. Every response field the collections read exists (`results[].asset_id`, `data[].alarm_id`, `flood_windows[].start/end`, `calculation_id`). The collections include no saved responses, so the remaining response shapes are designed by us and documented in `docs/api-integration.md` | UC §1, PM | done: newman 62/62 requests (`make contract`), `docs/api-integration.md` |
| SIM-02 | Bearer-token authentication on every endpoint except where Postman says otherwise | UC §1, PM | done: `test_cross_cutting.py`, `test_alarms_require_auth` |
| SIM-03 | The trace headers Postman sends (`trace_id`, `x-client-id`, `x-metadata-tag`) are accepted on every endpoint, logged, and echoed back | UC §1, PM | done: `test_cross_cutting.py` (echo + generated trace_id) |
| SIM-04 | Pagination works as Postman defines it | UC §1, PM | done: `test_alarms.py` (pagination, page past end, page_size 422) |
| SIM-05 | All 10 chaining flows in `postman/chaining/` pass against the simulator | UC §1, PM | done: Chaining collection passes in `make contract` and CI `contract` job |
| SIM-06 | Seeded synthetic data supports the acceptance scenario (Boiler Feed Pump 101, recurring high-severity alarms over 90 days) and the six example questions | UC §4, §7 | done: `test_generator.py` stories, `test_analysis_endpoints.py` |
| SIM-07 | The Postman collections run automatically against the simulator as a contract test | UC §1 ("validate") | done: `scripts/contract.sh`, CI `contract` job |

## MCP: MCP server (UC §2.1, §4, §5; SG §5, §6, §23)

| ID | Requirement | Source | Status |
|---|---|---|---|
| MCP-01 | At least one working MCP server that we wrote ourselves | UC §2.1, §5 | done: `mcp-servers/alarm-management` (official SDK), `tests/integration/mcp/` |
| MCP-02 | Tools for: asset search, alarm retrieval, asset metadata, alarm correlation, priority scoring, operator recommendations (UC §4); also alarm summary or trend (UC §2.1 minimum) | UC §2.1, §4 | done: 12 tools, `test_exactly_twelve_tools_all_read_only`, `docs/mcp-tool-catalog.md` |
| MCP-03 | Meaningful tool names and descriptions | UC §2.1 | done: titles and descriptions, `test_descriptions_have_no_imperatives`, catalogue |
| MCP-04 | Typed input and output schemas | UC §2.1, SG §6 | done: typed inputs and `output_schema` on every tool, `test_catalog.py` |
| MCP-05 | Input validation **and** output validation | UC §2.1, SG §6 | done: schema rejection, `check_window`, output validation (`test_bad_shape_is_tool_error`, `test_page_without_pagination_keys_is_bad_response`) |
| MCP-06 | Authentication and configuration handled by the server (token from env, propagated to the API) | UC §2.1, SG §6 | done: `Settings`, `BearerAuth`, `test_app.py`, `test_bearer_and_trace_headers_sent` |
| MCP-07 | API errors mapped to understandable MCP errors | UC §2.1, SG §6 | done: `error_message`, `test_pipeline.py` error-text tests |
| MCP-08 | Timeout and retry handling | UC §2.1, SG §6 | done: `test_upstream.py` retries/backoff/Retry-After, `test_http_retry_against_simulator_fault`, 60 s tool deadline (`test_tool_deadline_bounds_total_time`) |
| MCP-09 | Correlation and trace metadata propagated | UC §2.1, SG §6 | done: `TraceContext`, `test_http_call_propagates_trace_to_simulator` |
| MCP-10 | Pagination handled | SG §6 | done: `list_alarms` paging, `test_list_alarms_follows_pages`, truncation boundary test |
| MCP-11 | Structured logging; no secrets in logs or responses | UC §2.1, SG §6 | done: `tool_call` log event, `test_one_log_event_per_call`, `test_no_secret_in_logs_or_results`, `test_every_stdout_line_is_json_when_run_as_a_process` |
| MCP-12 | Independently runnable and testable; the README explains how to start it on its own | UC §2.1, SG §5 | done: `python -m alarm_mcp`, `mcp-servers/alarm-management/README.md` |

## CLI: MCP client and orchestration (UC §2.2, §3, §5)

| ID | Requirement | Source | Status |
|---|---|---|---|
| CLI-01 | The copilot discovers tools from the MCP server at runtime | UC §2.2 | done: `McpToolSource.discover()` at every run; `test_discovers_twelve_read_only_tools`, `test_tools_endpoint_lists_discovered` |
| CLI-02 | Schema-aware tool invocation | UC §2.2 | done: discovered schemas validated before each call; `test_invalid_args_rejected_before_call`, `test_valid_call_passes_trace_meta` |
| CLI-03 | Multi-step chaining, passing one tool's output into the next | UC §2.2 | done: `test_multi_step_chain_passes_output_forward`; e2e acceptance chain (`tests/e2e/test_acceptance.py`) |
| CLI-04 | Handles invalid tool inputs | UC §2.2 | done: jsonschema check returns the error to the model; `test_invalid_args_rejected_before_call` |
| CLI-05 | Handles unavailable or missing tools | UC §2.2 | done: `test_unknown_tool_lists_available`, `test_mcp_unavailable_call_becomes_error_outcome`, `test_mcp_down_at_discovery_is_degraded_and_must_be_a_gap` |
| CLI-06 | Handles partial failures (answers with what worked, says what is missing) | UC §2.2 | done: `test_partial_failure_lists_gap_and_blocks_complete`, `test_search_procedures_down_is_error_outcome` |
| CLI-07 | The copilot reaches the Alarm API **only** through MCP | UC §2.2, SG §1, §6 | done: the backend has no Alarm API client; `test_backend_never_references_alarm_api`, `test_alarms_endpoint_goes_through_mcp` |
| CLI-08 | Natural-language input and intent detection or planning. The agent states its intent and plan, and the GUI shows them | UC §3, §5 | done: `state_plan` tool and `plan` SSE event (`test_plan_event_emitted`); GUI shows the plan line and expands it to the steps (`RunProgress.test.tsx` expands the plan line to the steps; e2e `investigate shows progress then a cited answer`) |
| CLI-09 | Context retention across a conversation | UC §5 | done: per-conversation history and evidence ledger; `test_followup_reuses_conversation_evidence` |
| CLI-10 | Structured final responses | UC §5 | done: strict `AnswerCard` via `submit_answer`, checked by `checker.py`; `tests/unit/backend/test_checker.py` |
| CLI-11 | Graceful handling of incomplete information | UC §5 | done: `test_needs_clarification_on_ambiguous_asset`, `test_limits_force_submit_then_partial`, gaps rule in the checker |
| CLI-12 | Not a hard-coded sequence for the sample questions | UC §3, SG §28 | done: playbook names no asset or question (`test_playbook_has_no_assets_or_examples`); live eval chose 5 distinct tool paths across 7 questions (`test_planner_chooses_distinct_paths`, Sonnet report) |
| CLI-13 | Replaceable LLM provider | SG §22 | done: `LLMProvider` interface with `AnthropicProvider` and `ScriptedProvider` (DD-09); `tests/unit/backend/test_providers.py` |

## RAG: Document RAG (UC §2.3, §4, §5; SG §7, §8, §24)

| ID | Requirement | Source | Status |
|---|---|---|---|
| RAG-01 | Small synthetic corpus: operating procedures, maintenance manuals, troubleshooting guides, safety instructions | UC §2.3, §4, SG §8 | done: 16 docs in `rag/documents/`, `rag/tests/test_corpus.py` |
| RAG-02 | Ingestion and text extraction, run by a command or script | UC §2.3, SG §8 | done: `python -m rag.ingestion` / `make ingest`, `test_cli_prints_summary` |
| RAG-03 | Chunking with metadata capture | UC §2.3 | done: heading chunker with metadata, `rag/tests/test_chunker.py` |
| RAG-04 | Embeddings (or an equivalent method) and a vector or hybrid index | UC §2.3 | done: fastembed bge-small + LanceDB hybrid index, `rag/tests/test_index.py` |
| RAG-05 | Retrieval filtering | UC §2.3 | done: SQL-safe asset/doc-type prefilters (an id also matches its asset types), `test_asset_filter_keeps_general_and_excludes_other_assets`, `test_asset_id_filter_keeps_type_level_documents` |
| RAG-06 | Ranking or reranking | SG §7 | done: RRF k=60 + asset boost; reranker measured (`docs/rag-design.md`), `test_rerank.py` |
| RAG-07 | Source citations, correct and visible in the GUI | UC §2.3, SG §13 | done: citations resolved only from the evidence ledger (`test_citations_only_from_ledger`; `test_retrieval_event_carries_document_details`); GUI shows chips and the Sources tab (`Chip.test.tsx`, `SourcesTab.test.tsx`; e2e `procedure opens Sources at that document`); `gui-answer.png` |
| RAG-08 | Grounded answer generation | UC §2.3 | done: every cause, consequence and action must cite E#/D# evidence (checker); `test_rag_and_mcp_in_one_run_combined_answer`, e2e acceptance |
| RAG-09 | No-result and low-confidence handling | UC §2.3 | done: relevance cut, `low_confidence` (close or strong keyword), `test_nonsense_query_returns_no_results`, held-out eval 10/12 flagged (`test_heldout_unsupported_queries_are_mostly_flagged`) |
| RAG-10 | Protection against instructions embedded in retrieved documents | UC §2.3, SG §17 | done: service layer (normalised injection screen, `rag/tests/test_injection.py`, `test_planted_passage_marked_suspicious_when_retrieved`); prompt layer (passages wrapped and escaped as untrusted, `tests/unit/backend/test_ledger.py::test_passage_wrapping_marks_untrusted`); checker layer (`test_action_only_on_suspicious_fails`, `test_failed_answer_never_ships_suspicious_actions`); the corpus has exactly one planted line (`test_exactly_one_planted_injection`) |
| RAG-11 | Reproducible index; a documented refresh process | SG §7, §24 | done: manifest + atomic rebuild (`test_changed_corpus_triggers_rebuild`, `test_crash_mid_build_keeps_previous_index`, `test_missing_table_triggers_rebuild`), refresh process in `docs/rag-design.md` |
| RAG-12 | The repo includes example retrieved chunks, document metadata and citation examples | SG §8 | done: `docs/rag-examples.md` (generated, test-checked), `rag/documents/README.md` |

## FLOW: Combined workflow and acceptance (UC §2.4, §4, §7)

| ID | Requirement | Source | Status |
|---|---|---|---|
| FLOW-01 | One workflow combines: NL request, MCP discovery and execution, Alarm API data, RAG, multi-step orchestration, grounded answer, GUI, tool and source traceability | UC §2.4 | done: backend workflow (`test_message_streams_events_in_order`, e2e acceptance) and the GUI over the same chat API (e2e `investigate shows progress then a cited answer`, `follow-up in the same conversation cites the earlier run`; `test_gui_launcher.py` scripted backend); `gui-answer.png`, `gui-drawer.png` |
| FLOW-02 | Expected workflow: discover, resolve the asset, get alarms, metadata and related assets, correlation or priority, RAG, compare API advice with documents, cited answer with trace | UC §4 | done: e2e acceptance resolves the asset, chains MCP tools, retrieves, compares (`tests/e2e/test_acceptance.py`) |
| FLOW-03 | **Acceptance scenario**: Boiler Feed Pump 101, 90 days. Shows asset resolution, an MCP chain, RAG, combined reasoning, citations, GUI output, the trace, and an automated e2e test | UC §7 | done: automated e2e test passes (`test_acceptance_bfp101_90_days`); GUI output done (answer, citations and trace in the browser; e2e `investigate shows progress then a cited answer`; `gui-answer.png`, `gui-drawer.png`). The recorded demo video is Plan 6. Shown live in the demo video (https://github.com/kb2326/alarm-investigation-copilot/releases/tag/demo-v1) |
| FLOW-04 | Handles the six example questions without hard-coding | UC §4 | done: live eval 7/7 on real Claude (`docs/evidence/live-eval-2026-12-05-claude-sonnet-5-5.md`); acceptance also passes on Opus 5.5 (`live-eval-2026-12-05-claude-opus-5-5.md`) |
| FLOW-05 | Conflicting evidence (API advice vs manual) is detected and shown | UC §4, SG §13 | done: `consistency` rows with conflict rule in the checker; `test_conflict_flows_into_consistency_and_checker_passes`, `test_conflict_action_must_cite_procedure`, e2e conflict row |

## GUI: Interface (UC §4, §5)

| ID | Requirement | Source | Status |
|---|---|---|---|
| GUI-01 | Chat interface | UC §4, §5 | done: composer, conversation and one-click Investigate (`Conversation.test.tsx` sends the composer text; `useConversation.test.tsx` investigate posts the alarm id); e2e `investigate shows progress then a cited answer`; `docs/evidence/screenshots/gui-answer.png` |
| GUI-02 | Alarm summary panel | UC §4 | done: active alarm list with severity badge, value against limit and age (`AlarmList.test.tsx` renders rows in API order); answer summary with severity counts (`AnswerCard.test.tsx` gives every severity bar a shape, a word and a count); `gui-start.png`, `gui-answer.png` |
| GUI-03 | Likely causes and recommendations (structured results) | UC §4, §5 | done: answer card with likely causes, confidence, actions by urgency and the conflict block (`AnswerCard.test.tsx` renders sections in the spec order, groups actions under the three urgency headings, shows the conflict block); `gui-answer.png` |
| GUI-04 | Document citations | UC §2.3, §4 | done: citation chips E# and D# with excerpt tooltips, procedure opens Sources (`Chip.test.tsx`, `SourcesTab.test.tsx` groups passages with doc id, revision, score; e2e `procedure opens Sources at that document`); `gui-answer.png` |
| GUI-05 | Expandable MCP tool-call trace, including the tool-discovery view | UC §4, SG §18 | done: trace drawer with expandable steps and a Tools tab for discovery (`TraceDrawer.test.tsx` opens at a target row, closes on Esc; `ToolsTab.test.tsx` lists the tools; e2e `chip opens the drawer at its step with raw request and response`, `tools tab lists discovered tools`); `gui-drawer.png` |
| GUI-06 | Raw request and response inspection | UC §4 | done: each step shows Request, Response and Raw upstream records, copy button, 8 KB truncation note (`TraceDrawer.test.tsx` opens with Request, Response and Raw upstream records; copies a block; notes truncation); `gui-drawer.png` |
| GUI-07 | Error and retry visibility | UC §4 | done: failed steps show the error word and retry badge, and the answer shows a partial banner (`TraceDrawer.test.tsx` shows the retry badge and the error word; `RunProgress.test.tsx` notes failed steps; e2e `tool error shows retries and a partial answer`). Retries show after the call ends, not live |
| GUI-08 | Loading, error and empty states | UC §5 | done: skeleton rows, empty states, error banners with Retry (`AlarmList.test.tsx` skeleton, empty and Retry tests; `Conversation.test.tsx` shows the error with Retry; `ToolsTab.test.tsx` spinner and degraded message); `gui-start.png` |
| GUI-09 | Configuration through environment variables | UC §5 | done: runtime `config.js` (`GUI_API_BASE_URL`), dev proxy `GUI_BACKEND_URL`, both in `.env.example` (`config.test.ts`; `test_env_example_documents_every_backend_setting`); no secrets in the bundle |
| GUI-10 | Responsive layout | UC §5 | done: three layouts (wide, medium sheet, narrow tabs), 32 px and 44 px hit areas, axe clean (`App.test.tsx` narrow tabs and medium sheet; e2e `narrow layout has no sideways scroll`, `no serious accessibility violations`, `chip hit area is 32px on wide and 44px on narrow`); `gui-narrow-answer.png` |

## TEST: Tests (UC §5; SG §13, §26)

| ID | Requirement | Source | Status |
|---|---|---|---|
| TEST-01 | Unit: payload construction, input validation, response parsing, tool selection, citation formatting, retrieval filtering | SG §13 | done: `tests/unit/backend` (registry validation, provider payloads and parsing, ledger citations, checker) with `tests/unit/mcp`, `rag/tests` |
| TEST-02 | MCP server: registration, discovery, schema validation, auth headers, pagination, timeouts, retries, error mapping, trace propagation | SG §13 | done: `tests/unit/mcp`, `tests/integration/mcp` (77 tests) |
| TEST-03 | MCP client: connectivity, discovery, invocation, invalid arguments, missing tools, partial failure | SG §13 | done: `tests/integration/toolsources/test_mcp_source.py` (discovery, invocation, tool errors, server down, wrong token) and `test_registry.py` (invalid args, missing tools) |
| TEST-04 | RAG: ingestion, chunking, metadata, relevance, citation correctness, no-result behaviour, prompt-injection handling | SG §13 | done: `rag/tests/` (89 tests incl. eval gates Recall@5 1.00, MRR 0.913, held-out set) |
| TEST-05 | Orchestration: multi-step chains, output passing, RAG in the same flow, combined answer, partial source failure, conflicting evidence | SG §13 | done: `tests/unit/backend/test_loop.py` (chains, output passing, RAG + MCP, partial failure, conflict) |
| TEST-06 | API client tests | UC §5 | done: API client tests at every layer: `tests/unit/mcp/test_upstream.py` (retries, backoff, `Retry-After`, timeouts), `tests/unit/mcp/test_pipeline.py`, `test_bad_pages.py`, `tests/integration/mcp/` (tools against the simulator), `tests/integration/toolsources/` (MCP client and retrieval client), `apps/frontend/src/api/client.test.ts` (GUI client) |
| TEST-07 | Error-path tests | UC §5 | done: error paths across `test_loop.py` (refusal, LLM error, limits, deadline, outages), `test_api.py` (404, 409 `test_busy_is_set_before_the_stream_starts`, 422, 503, `test_unexpected_error_still_ends_the_stream_cleanly`), `test_mcp_source.py` |
| TEST-08 | At least one automated e2e test: request, MCP, Alarm API, RAG, cited answer | UC §5, §7, SG §13 | done: `tests/e2e/test_acceptance.py` over the real simulator, MCP server and retrieval service |
| TEST-09 | A coverage report | UC §8 | done: `make test` prints the coverage table and writes `coverage.xml`, which CI uploads (`test` job, artifact `coverage.xml`). Total 97% (4070 statements, 125 missed) over `apps`, `connectors`, `mcp-servers` and `rag` (last run: 417 passed) |
| TEST-10 | Written test-first (TDD) | UC §1 | done: every plan task starts with a failing test (`Expected: FAIL` steps in `docs/superpowers/plans/`); the history has 9 `test:` commits that add tests ahead of the code; PRs #1, #3 and #4 record the review fixes as made test-first; the catalogue check in `tests/unit/test_docs.py` was shown failing on a section missing a label before it passed |

## ARCH: Architecture (UC §6; SG §9, §22)

| ID | Requirement | Source | Status |
|---|---|---|---|
| ARCH-01 | Clear separation: UI, orchestration, MCP client or registry, MCP server, connectors, RAG ingestion, retrieval service, domain models, auth and config, observability, persistence | UC §6 | done: `docs/architecture.md` component table and `apps/`, `mcp-servers/`, `rag/`, `connectors/{toolsources,contracts,obs}` layout; persistence is the on-disk RAG index and the in-memory conversation store (`docs/known-limitations.md`) |
| ARCH-02 | Diagram showing: GUI, orchestration, MCP client, MCP server, Alarm API, optional secondary source, ingestion pipeline, index, document store, observability, auth boundaries; both the MCP and RAG paths | UC §6, SG §9 | done: `docs/architecture-diagram.svg` and `.png`, exported from the handbook; `tests/unit/test_docs.py` checks the export matches the handbook, is standalone and keeps all eight numbered steps; both the MCP and RAG paths and the bearer-token boundary are drawn |
| ARCH-03 | The architecture doc explains the full request flow from prompt to grounded answer | SG §9 | done: `docs/architecture.md`, numbered request flow from GUI prompt to cited answer, trace ids per hop, degraded paths |
| ARCH-04 | Reusable connectors and typed contracts | SG §22 | done: `connectors/toolsources` (MCP client, retrieval client, shared `ToolDef` and `ToolOutcome`), `connectors/contracts` (typed run events and answer card), `connectors/obs`; linked from `docs/architecture.md` |

## DOC: Documentation (UC §8; SG §3, §4, §5, §7)

| ID | Requirement | Source | Status |
|---|---|---|---|
| DOC-01 | README: use case, capabilities, stack, MCP server, tool list, RAG corpus and ingestion, quick start, configuration, build and run, test commands, sample interactions, architecture summary, assumptions, known limitations | SG §4 | done: `README.md` has the pitch, demo slot, diagram, capabilities, stack, Docker and local quick start, configuration, MCP tools, RAG and index instructions, GUI, tests with commands and counts, sample questions, docs index, assumptions and limitations. The demo link is filled in at submission |
| DOC-02 | `docs/architecture.md` and `docs/architecture-diagram.png` | SG §3 | done: `docs/architecture.md` and `docs/architecture-diagram.png` (plus SVG), checked by `tests/unit/test_docs.py` |
| DOC-03 | `docs/mcp-tool-catalog.md`: per tool, name, purpose, input and output schema, auth, underlying operation, errors, timeout, example invocation and response | SG §5 | done: `docs/mcp-tool-catalog.md` covers all 12 MCP tools and `search_procedures`; `test_tool_catalog_lists_every_mcp_tool` fails when a registered tool lacks its section or any of the Input, Output, `**Errors:**` and `**Example:**` labels |
| DOC-04 | `docs/rag-design.md`: document types, ingestion, extraction, chunking, metadata, embeddings, index, hybrid, ranking, filters, citations, low confidence, injection, refresh | SG §7 | done: `docs/rag-design.md` covers corpus, ingestion, chunking, metadata, embeddings, index, hybrid search, ranking, filters, citations, low confidence, injection and refresh; examples in `docs/rag-examples.md` |
| DOC-05 | `docs/api-integration.md` | UC §8, SG §3 | done: `docs/api-integration.md` documents the 15 endpoints, auth, trace headers, pagination and how the MCP server calls them |
| DOC-06 | `docs/design-decisions.md` | SG §3 | done: `docs/design-decisions.md` records DD-01 to DD-11 (option, choice, why, sources) |
| DOC-07 | `docs/known-limitations.md` and future improvements | UC §8, SG §3 | done: `docs/known-limitations.md` (data, retrieval, agent and safety, GUI, simulator, dependencies, future improvements) |
| DOC-08 | Retrieval index creation instructions | UC §8, SG §8 | done: index build instructions in `README.md` (RAG corpus section) and `docs/rag-design.md` (Ingestion): `make ingest` or `uv run python -m rag.ingestion [--force]`; Compose builds the index at retrieval start-up |

## PKG: Packaging and CI (SG §14, §15)

| ID | Requirement | Source | Status |
|---|---|---|---|
| PKG-01 | `docker compose up --build` starts the API, MCP server, backend, GUI and retrieval service | SG §14 | done: `docker-compose.yml` has five services; CI `images` job builds and starts the stack from a clean checkout and asserts `/api/health` through the GUI proxy (run 47504007062) |
| PKG-02 | Health checks and service dependency ordering | SG §14 | done: health checks on every service and `depends_on: condition: service_healthy` start order; `tests/unit/test_packaging.py` (`test_compose_has_five_services_with_healthchecks`, `test_compose_start_order`) |
| PKG-03 | Dockerfile, Makefile, `.env.example`, LICENSE | SG §3, §10 | done: `Dockerfile`, `apps/frontend/Dockerfile`, `Makefile`, `.env.example` (checked against Compose by `test_env_example_documents_compose_variables`), `LICENSE` (MIT) |
| PKG-04 | Setup works from a clean environment using the documented steps | SG §19, §28 | done: the CI `images` job copies `.env.example` to `.env` with no LLM key on a fresh checkout and reaches a healthy stack; the `test` job runs the documented `uv sync --frozen` and `make test` from scratch |
| PKG-05 | GitHub Actions: formatting, linting, static analysis, unit, MCP, RAG and integration tests, build validation, dependency or security checks | SG §15 | done: `.github/workflows/ci.yml` jobs `lint` (ruff format and check, mypy), `test`, `contract` (newman), `frontend` (lint, typecheck, Vitest, Playwright), `images` (build validation) and `security`; all green in run 47504007062 |
| PKG-06 | The CI status is visible | SG §19 | done: the CI badge is at the top of `README.md`; runs at https://github.com/kb2326/alarm-investigation-copilot/actions |

## OBS: Observability (SG §16)

| ID | Requirement | Source | Status |
|---|---|---|---|
| OBS-01 | Logged fields: request ID, conversation ID, trace ID, MCP server, MCP tool, tool duration, tool outcome, API status, retry count, retrieval query, retrieved document IDs, retrieval score, LLM latency | SG §16 | done: `tool_call` / `llm_turn` / `run_finished` JSON logs; `test_events_sequence_and_obs_fields_logged` |
| OBS-02 | Logs never contain secrets or whole sensitive documents | SG §16 | done: logs carry ids and metrics (plus the retrieval query OBS-01 asks for), never document text or secrets; asserted in `test_events_sequence_and_obs_fields_logged` |

## SEC: Security (SG §10, §17)

| ID | Requirement | Source | Status |
|---|---|---|---|
| SEC-01 | No committed API keys, tokens, passwords, cloud credentials or certificates | SG §10 | done: gitleaks (full history) in the CI `security` job, green in run 47504007062; `.env` and `.env.*` are gitignored, and `git ls-files` shows only `.env.example`; every setting comes from the environment |
| SEC-02 | MCP tool authorization and protection against tool misuse | SG §17 | done: server side (service token, read-only tools, capped inputs) and client side (schema validation, write guard); `test_registry.py` |
| SEC-03 | Input validation and output encoding | SG §17 | done: pydantic validation on every service boundary (tool inputs and outputs, chat API, retrieval filters with strict patterns); the GUI renders model and document text as React text, with no `dangerouslySetInnerHTML` or `innerHTML` in product code under `apps/frontend/src` (test files may read `innerHTML`) |
| SEC-04 | Prompt injection and retrieved-document trust boundaries | SG §17 | done: passages wrapped and escaped as untrusted (`test_wrapper_cannot_be_closed_by_document_text`); never act on suspicious-only evidence (`test_action_only_on_suspicious_fails`, `test_failed_answer_never_ships_suspicious_actions`) |
| SEC-05 | SQL injection prevention (no unsafe SQL) | SG §17, §28 | done: the project has no SQL. The index is LanceDB (vector and BM25), filters are validated patterns, and `grep -rniE "select |insert into|execute\(" --include=*.py` finds only a route function named `execute` in the simulator (`routes/platform.py`), which is not SQL |
| SEC-06 | Any write operation requires explicit user confirmation | SG §17, §28 | done: non-read-only tools need explicit confirmation; `test_write_tool_requires_confirmation` |
| SEC-07 | Dependency risk addressed | SG §17 | done: CI `security` job runs `pip-audit` on the locked runtime set and `npm audit --omit=dev --audit-level=high`; green in run 47504007062. Result is time-bound; see `docs/known-limitations.md` |

## SUB: Submission and demo (UC §8; SG §2, §11, §12, §18–20)

| ID | Requirement | Source | Status |
|---|---|---|---|
| SUB-01 | GitHub repository accessible to evaluators | SG §2 | done: public repository https://github.com/kb2326/alarm-investigation-copilot |
| SUB-02 | Meaningful commits (`feat:`, `test:`, `docs:`) | SG §11 | done: 113 commits with `feat:`, `test:`, `docs:`, `fix:` and `ci:` prefixes and requirement IDs; the only others are the six PR merge commits (`git log --oneline`) |
| SUB-03 | At least one PR: summary, scope, architecture changes, MCP tools, RAG workflow, screenshots, test evidence, design decisions, known limitations, review checklist | SG §11, §12 | done: PRs #1 to #6 merged, each with summary, scope, tools, test evidence, review findings and limitations (`gh pr list --state all`); the Plan 6 PR is opened at submission |
| SUB-04 | Screenshots or recording: tool-discovery view, MCP trace, RAG citations, one success, one failure or degraded scenario | SG §18 | done: the demo video shows the tool-discovery view (Tools tab), the MCP trace with raw Alarm API records (Steps tab), RAG citations (Sources tab), one success (the BFP-101 scenario) and one degraded run (MCP server stopped, partial answer naming the gap). Screenshots in `docs/evidence/screenshots/gui-*.png`. Video: https://github.com/kb2326/alarm-investigation-copilot/releases/tag/demo-v1 |
| SUB-05 | Demo video of up to 10 minutes, uploaded and linked in the README | UC §8, SG §18 | done: 4 min 10 s demo, uploaded as the `demo-v1` release asset and linked at the top of the README (https://github.com/kb2326/alarm-investigation-copilot/releases/download/demo-v1/alarm-investigation-copilot-demo.mp4). Recorded live with `npm run demo` (DEMO_TARGET=compose) and assembled by `npm run demo:assemble`, after a short intro |
| SUB-06 | The submission email follows the template (SG §20), including estimated hours | SG §20 | done: submitted on 2026-12-05 with the repository link, use case and demo video link; full details in the README |
| SUB-07 | The sharing checklist (SG §19) is ticked before sending | SG §19 | done: the §19 checklist is ticked in the README ("Sharing checklist"), each item with its evidence |

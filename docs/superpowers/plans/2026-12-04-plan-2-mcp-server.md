# Plan 2: Alarm Management MCP server — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An MCP server (`mcp-servers/alarm-management`, module `alarm_mcp`) that exposes the
Alarm API as 12 typed, read-only tools over streamable HTTP. It handles auth, validation, error
mapping, retries, pagination, trace propagation and safe logging, and can be run and tested on
its own.

**Architecture:** `build_server(settings, http_client)` creates an `MCPServer` and registers the
12 tools as closures over one `AlarmApiClient`. Every tool runs through one pipeline, `run_tool`:
1. read the trace context;
2. call the upstream API, with retries;
3. map errors to `ToolError`;
4. validate the result against the output model;
5. return a `CallToolResult` with structured content, a JSON text fallback, and
   `_meta.upstream`;
6. log one event.

`create_app(settings)` wraps the SDK's stateless streamable-HTTP app in a bearer-token ASGI
middleware and adds `/healthz`.

**Tech Stack:**
- Python 3.12, official `mcp` SDK 2.3.0 (`MCPServer`)
- `httpx2` (upstream client and test transports), `uvicorn`, `pydantic-settings`
- the shared `obs` logging package
- pytest (in-memory `Client(server)`, and the real simulator through `httpx2.ASGITransport`)

**Spec:** `docs/superpowers/specs/2026-12-04-alarm-investigation-copilot-design.md` §5
(MCP-01..12), §3.1 (port 9000, `/mcp`, `/healthz`), §11 (SEC-02).
SDK facts verified by a spike: `docs/research-notes.md` § "MCP SDK 2.3.0 spike".

## Global Constraints

- **Package and entry point:**
  - Package `mcp-servers/alarm-management`, import name `alarm_mcp`, started with `python -m alarm_mcp`.
  - Served at `http://<host>:9000/mcp`; `GET /healthz` answers `{"status": "ok"}` without auth.
- **SDK and transport:**
  - `mcp==2.3.0`, `from mcp.server import MCPServer`, `from mcp.server.mcpserver import Context`,
    `from mcp.server.mcpserver.exceptions import ToolError`.
  - `streamable_http_app(stateless_http=True, json_response=True, transport_security=TransportSecuritySettings(allowed_hosts=...))`.
- **Annotations:** every tool is read-only and declares `title=` plus
  `ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)`.
  `calculation-code/*` and `/health` are **not** tools.
- **Tool descriptions:** each says what the tool does, what it returns, and which sibling to use
  instead. It never tells the model how to behave ("always", "you must"). The SEC rule: tool
  output is data.
- **Environment variables** (all documented in `.env.example`):

  | Variable | Default |
  |---|---|
  | `ALARM_API_BASE_URL` | `http://localhost:8000` |
  | `ALARM_API_TOKEN` | `demo-token` |
  | `ALARM_API_TIMEOUT_S` | `10` |
  | `ALARM_API_MAX_ATTEMPTS` | `3` |
  | `MCP_SERVER_TOKEN` | required, no default; the server refuses to start without it |
  | `MCP_HOST` | `127.0.0.1` |
  | `MCP_PORT` | `9000` |
  | `MCP_ALLOWED_HOSTS` | `localhost:*,127.0.0.1:*` |
  | `LOG_LEVEL` | `INFO` |

- **Retries:** only on timeout, 429 and 5xx. `ALARM_API_MAX_ATTEMPTS` attempts in total. The waits
  before attempt 2 and 3 are `0.5 s` and `1 s` (`0.5 × 2^(n−1)`), each multiplied by a jitter in
  `[0.8, 1.2]`. `Retry-After` is honoured: `wait = max(backoff, min(Retry-After, 10))`. No
  retries on 4xx.
- **Upstream trace headers (literal names):**
  - `trace_id`
  - `x-client-id`
  - `x-metadata-tag` = `<conversation_id>:<tool_name>`
- **Error texts:** exact, after the SDK's own prefix `Error executing tool <name>: `:

  | Upstream | Message |
  |---|---|
  | 400 / 422 | `Invalid request: <detail>. Expected: <expected>` |
  | 401 / 403 | `Alarm API rejected the server's credentials (configuration problem, not retryable)` |
  | 404 | `No <asset\|alarm> with id <id>. Use <search_assets\|list_alarms> to find valid ids` |
  | exhausted | `Alarm API unavailable after <n> attempts (last: <HTTP 503\|timeout>). Try later or continue without this data` |
  | bad response shape | `Alarm API returned an unexpected response for <tool>` |

- **Secrets:** neither token ever appears in a log line, tool result, `_meta` or error message.
  `ctx.headers` holds `authorization`, so headers are never logged wholesale.
- **Toolchain:** ruff (line length 100), mypy strict, pytest. Every commit keeps
  `uv run pytest -q`, `ruff format --check`, `ruff check` and `mypy` green.
- **Boundaries:**
  - The MCP server never imports the simulator package at runtime. The output models are its own copy of the documented contract in `docs/api-integration.md`.
  - Tests may import the simulator, to run it in-process as the upstream.

## Review Focus

1. **Times from the model are naive, reversed or out of order.** A naive `start_time` is read as
   UTC and sent with a `Z`. `start_time >= end_time` returns the exact `Invalid request … Expected …`
   message without calling upstream (Task 3 `test_reversed_window_is_tool_error_without_upstream_call`,
   Task 3 `test_naive_time_is_sent_as_utc_z`).
2. **The server's Alarm API token is wrong.** The upstream 401 is not retried, gives the
   credentials message, and the token value is not in the message (Task 3
   `test_upstream_401_is_config_error_not_retried`).
3. **Secrets leak through logs or results.** The caller's `Authorization`, `MCP_SERVER_TOKEN` and
   `ALARM_API_TOKEN` never appear in captured logs, `structured_content`, `content` or `meta`
   during a full HTTP call (Task 7 `test_no_secret_in_logs_or_results`).
4. **Truncation at the boundary.** When the matching alarms equal `max_items` exactly,
   `truncated` is `False`; one more gives `True` (Task 4 `test_list_alarms_truncation_boundary`).
5. **Hostile trace metadata.** A `trace_id` with CR/LF, spaces or more than 128 characters is not
   forwarded upstream as given: it is replaced by a generated id (Task 3
   `test_trace_id_is_sanitized_before_forwarding`).

---

## File structure

```
mcp-servers/alarm-management/
  pyproject.toml                    # package "alarm-mcp", deps: mcp==2.3.0, httpx2, uvicorn, pydantic-settings, obs
  README.md                         # run on its own, env vars, connect a client (MCP-12)
  alarm_mcp/
    __init__.py
    __main__.py                     # uvicorn create_app(Settings()) on MCP_HOST:MCP_PORT
    settings.py                     # Settings (env vars above)
    app.py                          # create_app: BearerAuth(streamable_http_app) + /healthz
    server.py                       # build_server(settings, http_client=None) -> MCPServer
    upstream.py                     # AlarmApiClient, UpstreamRecord, UpstreamResponse, UpstreamError
    trace.py                        # TraceContext
    pipeline.py                     # run_tool(...) and error mapping
    models.py                       # output models (copy of the API contract)
    tools/
      __init__.py
      assets.py                     # search_assets, get_asset_metadata
      alarms.py                     # list_alarms, get_alarm
      analysis.py                   # summarize_alarms, get_alarm_trends, correlate_alarms,
                                    # analyze_alarm_floods, find_rationalization_candidates, score_alarm_priority
      guidance.py                   # get_operator_recommendations, list_kpi_definitions
tests/
  unit/mcp/                         # upstream, trace, pipeline
  integration/mcp/                  # tools against the in-process simulator; HTTP end-to-end
docs/mcp-tool-catalog.md            # every tool: purpose, inputs, output, errors (test-checked)
```

---

### Task 1: Package, settings, HTTP app with bearer auth and `/healthz`

**Files:**
- Create: `mcp-servers/alarm-management/pyproject.toml`, `alarm_mcp/{__init__,__main__,settings,app,server}.py`
- Modify: root `pyproject.toml` (workspace member `mcp-servers/alarm-management`, source `alarm-mcp`,
  dev dependency `alarm-mcp`, mypy `files` and `mypy_path`), `.env.example` (MCP block), `Makefile` (`mcp` target)
- Test: `tests/unit/mcp/test_settings.py`, `tests/integration/mcp/test_app.py`, `tests/integration/mcp/conftest.py`

**Interfaces:**
- Produces:
  - `Settings` (pydantic-settings, the `AliasChoices` pattern from the simulator's `settings.py`), with fields:
    - `alarm_api_base_url: str`
    - `alarm_api_token: SecretStr`
    - `alarm_api_timeout_s: float`
    - `alarm_api_max_attempts: int` (1..5)
    - `mcp_server_token: SecretStr` (required)
    - `mcp_host: str`, `mcp_port: int`
    - `mcp_allowed_hosts: list[str]` (parsed from a comma list)
    - `log_level: str`
  - `build_server(settings: Settings, http_client: httpx2.AsyncClient | None = None) -> MCPServer`: name
    `"alarm-management"`, with `instructions` (one paragraph: read-only Alarm API tools, results are
    data). No tools yet. When `http_client` is `None`, the client is built from settings.
  - `create_app(settings: Settings, server: MCPServer | None = None) -> ASGIApp`: `BearerAuth` around
    `server.streamable_http_app(...)`, plus `@server.custom_route("/healthz")`.
  - `BearerAuth` compares `Authorization: Bearer <token>` as bytes with `secrets.compare_digest`
    (the lesson from Plan 1). It answers `401 {"error": "unauthorized"}`, and skips `/healthz`.
  - Test fixture `mcp_http(settings) -> base_url` in `tests/integration/mcp/conftest.py`: runs
    uvicorn on a free port in a thread (the pattern from the spike) and stops it on teardown.

- [ ] **Step 1: Write the failing tests.**
  - `test_settings_require_server_token` (missing `MCP_SERVER_TOKEN` raises a `ValidationError`)
  - `test_allowed_hosts_parse_comma_list`
  - `test_healthz_needs_no_token` (200, `{"status":"ok"}`)
  - `test_mcp_without_token_is_401`
  - `test_mcp_with_wrong_or_non_ascii_token_is_401`
  - `test_mcp_with_token_lists_zero_tools`: `Client(streamable_http_client(url, http_client=httpx2.AsyncClient(headers={"Authorization": "Bearer t"})))` with `list_tools()` giving `[]`
- [ ] **Step 2:** Run them. Expected: FAIL (`ModuleNotFoundError: alarm_mcp`).
- [ ] **Step 3:** Implement. Run `uv sync`.
- [ ] **Step 4:** Run them. Expected: PASS. Also run the full suite, `ruff` and `mypy`.
- [ ] **Step 5: Commit.** `feat: scaffold alarm MCP server with bearer auth and health route`

### Task 2: Upstream client with timeouts, retries and an upstream record

**Files:**
- Create: `alarm_mcp/upstream.py`
- Modify: `apps/alarm-api-simulator/alarm_api_simulator/faults.py` (a `429` fault sends `Retry-After: 1`),
  `tests/integration/simulator/test_cross_cutting.py` (one test for that header)
- Test: `tests/unit/mcp/test_upstream.py`

**Interfaces:**
- Produces:
  - `UpstreamRecord` (Pydantic): `method, path, query: dict[str, str|list[str]], body: dict|None, status: int|None,
    duration_ms: float, attempts: int, response_headers: dict[str, str]`. It never includes request headers.
  - `UpstreamResponse(status: int, body: Any, record: UpstreamRecord)`.
  - `UpstreamError(Exception)` with:
    - `kind: Literal["invalid", "auth", "not_found", "unavailable", "bad_response"]`
    - `status: int | None`, `attempts: int`, `detail: str`, `record: UpstreamRecord`
  - `AlarmApiClient(base_url, token: SecretStr, timeout_s, max_attempts, http_client=None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep, rand: Callable[[], float] = random.random)`.
  - `AlarmApiClient.request(method, path, *, params=None, json=None, headers: dict[str,str]) -> UpstreamResponse`.
    It raises `UpstreamError` for any final status ≥ 400, for a timeout, a transport error, or a
    non-JSON body. `detail` comes from the API error envelope `error.message`, plus a short
    summary of `details.errors` when present.
  - `aclose()`.
  - `params` values that are lists are sent as comma lists. Datetimes are serialised as `...Z` (UTC).
- Retry behaviour exactly as in Global Constraints. The jitter factor is `0.8 + 0.4 * rand()`.

- [ ] **Step 1: Write the failing tests**, using `httpx2.MockTransport` with a scripted response
  sequence and a recording `sleep`:
  - `test_success_first_try_record` (record has `attempts=1`, status 200, no `authorization` key anywhere)
  - `test_bearer_and_trace_headers_sent` (the transport sees `Authorization: Bearer demo-token` and the three trace headers)
  - `test_retries_5xx_then_succeeds` (503, 200 → attempts 2, sleeps `[0.5*j]`)
  - `test_retry_after_is_honoured_and_capped` (429 with `Retry-After: 3` → sleep 3; `Retry-After: 60` → sleep 10)
  - `test_exhausted_is_unavailable` (500, 500, 500 → `kind="unavailable"`, `attempts=3`, `status=500`, sleeps `[0.5j, 1.0j]`)
  - `test_timeout_is_retried_then_unavailable` (the transport raises `httpx2.ReadTimeout` → `status=None`)
  - `test_4xx_not_retried`, with a parametrised table: 400 and 422 → `invalid`, 401 and 403 → `auth`, 404 → `not_found`; one attempt each
  - `test_non_json_body_is_bad_response`
  - `test_naive_datetime_param_serialised_as_utc_z`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Add the `Retry-After: 1` header to the simulator's 429 fault, with its test.
- [ ] **Step 4:** Run them, plus the full suite. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add Alarm API client with timeouts, retries and upstream records`

### Task 3: Trace context, error mapping and the tool pipeline

**Files:**
- Create: `alarm_mcp/trace.py`, `alarm_mcp/pipeline.py`
- Test: `tests/unit/mcp/test_trace.py`, `tests/unit/mcp/test_pipeline.py` (a throwaway test tool registered on a
  `build_server` instance with a `MockTransport` upstream; in memory via `Client(server)`)

**Interfaces:**
- Consumes: `AlarmApiClient`, `UpstreamError`, `UpstreamRecord` (Task 2).
- Produces:
  - `TraceContext(trace_id: str, client_id: str, conversation_id: str)`:
    - `TraceContext.from_request(meta: Mapping[str, Any] | None, headers: Mapping[str, str] | None) -> TraceContext`.
      For each field it takes `meta` first, then the header (`trace_id`, `x-client-id`), then a
      default: `uuid4().hex`, `"unknown"`, `"none"`.
    - A value is accepted only if it matches `^[A-Za-z0-9._:-]{1,128}$`; otherwise the default is used.
    - `upstream_headers(tool: str) -> dict[str, str]`: the three literal headers.
  - `TimeWindow` helper: `check_window(start: datetime, end: datetime) -> tuple[datetime, datetime]`.
    It normalises naive values to UTC and raises `ToolError` (the exact `Invalid request` text,
    `Expected: ISO-8601 times with start_time before end_time, e.g. 2026-09-05T08:00:00Z`) when
    `start >= end`.
  - `async run_tool(ctx: Context, api: AlarmApiClient, *, tool: str, method: str, path: str,
    params: dict | None = None, json: dict | None = None, out_model: type[BaseModel],
    expected: str, not_found: tuple[str, str, str] | None = None,
    shape: Callable[[Any], Any] = identity) -> CallToolResult`:
    1. builds the `TraceContext` from `ctx.request_context.meta` (dumped) and `ctx.headers`
    2. binds it for logging (`obs.bind_trace`)
    3. calls upstream
    4. on `UpstreamError`, raises `ToolError` with the Global Constraints text; `not_found` is
       `(kind_word, id, hint_tool)`
    5. validates `shape(body)` into `out_model`; a failure raises `ToolError` with the bad-response text
    6. returns `CallToolResult(content=[TextContent(json, compact)], structured_content=model.model_dump(mode="json"), meta={"upstream": [records...], "trace_id": t})`
    7. logs exactly one event, `tool_call`, with fields `tool, trace_id, conversation_id, client_id,
       outcome ("ok"|"error"), error_kind, duration_ms, attempts, upstream_status`
  - `run_tool` takes a list of upstream calls when a tool needs pagination. The signature
    variant `run_tool_many(..., calls: Callable[[Caller], Awaitable[Any]])` is used by
    `list_alarms` only. `Caller` is `async (method, path, params) -> body`, and every record is
    collected.

- [ ] **Step 1: Write the failing tests.**
  - Trace: `test_meta_wins_over_headers`, `test_defaults_when_missing`, `test_trace_id_is_sanitized_before_forwarding` (CR/LF, a space and 129 characters are each replaced), `test_metadata_tag_is_conversation_and_tool`
  - Pipeline, in memory: `test_ok_result_has_structured_text_and_upstream_meta`, `test_trace_from_call_meta_reaches_upstream_headers`, `test_upstream_401_is_config_error_not_retried`, `test_404_message_names_id_and_hint`, `test_422_message_has_detail_and_expected`, `test_unavailable_message_has_attempts_and_last_status`, `test_bad_shape_is_tool_error`, `test_reversed_window_is_tool_error_without_upstream_call` (the transport records zero requests), `test_naive_time_is_sent_as_utc_z`, `test_one_log_event_per_call` (structlog capture: one `tool_call`, no `authorization` or token value)
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them, plus the full suite. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add trace context, error mapping and tool pipeline to MCP server`

### Task 4: Asset and alarm tools

**Files:**
- Create: `alarm_mcp/models.py` (asset and alarm models), `alarm_mcp/tools/{__init__,assets,alarms}.py`
- Modify: `alarm_mcp/server.py` (register the tools)
- Test: `tests/integration/mcp/test_tools_assets_alarms.py`, `tests/integration/mcp/conftest.py`: fixture
  `mcp_client`, an in-memory `Client(build_server(settings, http_client=httpx2.AsyncClient(transport=httpx2.ASGITransport(app=create_sim_app(SimSettings(sim_now=FIXED_NOW))), base_url="http://sim")))`

**Interfaces:**
- Consumes: `run_tool`, `run_tool_many`, `check_window` (Task 3).
- Produces:
  - `register_asset_tools(mcp: MCPServer, api: AlarmApiClient) -> None` and
    `register_alarm_tools(mcp: MCPServer, api: AlarmApiClient) -> None`. Each tool returns
    `Annotated[CallToolResult, <OutModel>]`. Every parameter is
    `Annotated[..., Field(description=...)]`.

    | Tool | Inputs (constraints) | Output model |
    |---|---|---|
    | `search_assets` | `query` str 1..100; `unit?`, `site?`; `limit` 1..50 = 10 | `AssetSearchOut{results: [AssetHit]}` |
    | `get_asset_metadata` | `asset_id` pattern `^[A-Z]{1,5}-\d{3}$` | `AssetMetadataOut` (with `related_assets`, `maintenance_history`); 404 hint `search_assets` |
    | `list_alarms` | `asset_id?` (same pattern); `site?`; `unit?`; `severity: list[Literal[medium,high,critical]]?`; `status: Literal[active,acknowledged,cleared]?`; `alarm_type: list[Literal[safety,device,process]]?`; `start_time?`, `end_time?` (datetime; checked by `check_window` when both are given); `sort_by: Literal[start_time,severity,priority] = "start_time"`; `sort_order: Literal[asc,desc] = "desc"`; `page` ≥1 = 1; `page_size` 1..200 = 100; `max_items` 1..1000 = 200 | `AlarmListOut{alarms: [AlarmOut], total_items, returned, truncated}` |
    | `get_alarm` | `alarm_id` pattern `^ALM-\d{6}$` | `AlarmDetailOut` (with `related_alarm_ids`); 404 hint `list_alarms` |

  - `list_alarms` paging: it fetches pages starting at `page` until it holds `max_items` alarms
    or reaches the last page. It returns `alarms[:max_items]`, `total_items` from upstream, and
    `returned = len(alarms)`.
    `truncated = (page - 1) * page_size + returned < total_items`.
- Descriptions (the gist; write them in full, following the Global Constraints rules):
  - `search_assets`: "Find assets by name, type or id … returns asset ids used by the other asset tools."
  - `list_alarms`: "… follows pages up to max_items; `truncated` tells you more matched."
  - `get_alarm`: "… for many alarms use list_alarms."

- [ ] **Step 1: Write the failing tests**, against the in-process simulator:
  - `test_search_assets_resolves_bfp101_first`
  - `test_get_asset_metadata_has_related_deaerator`
  - `test_get_asset_metadata_unknown_is_404_hint`: use the valid-pattern id `XX-999`
  - `test_get_asset_metadata_bad_pattern_rejected_by_schema`
  - `test_list_alarms_bfp101_90_days_high_critical`: ≥27 rows, all BFP-101, and `_meta.upstream[0].query` holds `severity=high,critical`
  - `test_list_alarms_follows_pages`: `page_size=50`, `max_items=120` → 3 upstream records, `returned=120`
  - `test_list_alarms_truncation_boundary`: pick a filter with a known total N; `max_items=N` gives `truncated=False`, and `max_items=N-1` gives `True`
  - `test_get_alarm_detail_and_404_hint`
  - `test_tools_listed_with_annotations_title_and_output_schema`: for these 4 tools
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them, plus the full suite. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add asset and alarm MCP tools with pagination`

### Task 5: Analysis tools

**Files:**
- Create: `alarm_mcp/tools/analysis.py`; add the analysis models to `alarm_mcp/models.py`
- Modify: `alarm_mcp/server.py`
- Test: `tests/integration/mcp/test_tools_analysis.py`

**Interfaces:**
- Produces `register_analysis_tools(mcp, api) -> None`. Each tool takes flat `start_time` and
  `end_time`, which pass through `check_window`. The server builds the API's `time_range` object.

  | Tool | Endpoint | Inputs beyond the window (defaults) | Output model |
  |---|---|---|---|
  | `summarize_alarms` | `POST /alarms/summary` | `asset_ids?`, `site?`, `unit?`, `severity?`, `alarm_types?`; `group_by` list of the 7 API values = `["alarm_name"]`; `kpis` list of the 5 KPIs = `["alarm_count","recurring_rate","avg_ack_delay"]` | `SummaryOut` |
  | `get_alarm_trends` | `POST /alarms/trends` | the same filters; `bucket` = `"daily"`; `metrics` = `["alarm_count"]` | `TrendsOut` |
  | `correlate_alarms` | `POST /alarms/correlation` | `asset_ids` (min 1); `lag_window_minutes` 1..120 = 15; `severity_threshold` = `"medium"`; `min_support` ≥1 = 2 | `CorrelationOut` |
  | `analyze_alarm_floods` | `POST /alarms/flood-analysis` | `unit?`, `site?`; `threshold_count` ≥2 = 10; `rolling_window_minutes` 1..1440 = 10 | `FloodOut` |
  | `find_rationalization_candidates` | `POST /alarms/rationalization-candidates` | `asset_ids?`, `site?`, `unit?`; `recurrence_threshold` ≥2 = 5; `stale_minutes_threshold?` | `RationalizationOut` |
  | `score_alarm_priority` | `POST /alarms/priority-score` | `alarm_id` (pattern) | `PriorityOut`; 404 hint `list_alarms` |

  - The `correlate_alarms` description states that a negative `median_lag_minutes` means the
    related alarm usually comes first. It also says to rank pairs by support and confidence, not
    lift (closes the Plan 1 deferred minor).

- [ ] **Step 1: Write the failing tests**, against the in-process simulator:
  - `test_summarize_bfp101_groups_by_alarm_name`: the first key is Discharge Pressure Low
  - `test_trends_daily_points`
  - `test_correlate_bfp101_finds_strainer_leading`: `median_lag_minutes < 0`, `confidence ≥ 0.8`
  - `test_floods_unit2_has_window`
  - `test_rationalization_unit4_chattering_and_stale`
  - `test_priority_bfp102_motor_current_is_p1`
  - `test_api_422_surfaces_as_invalid_request`: trends hourly over 120 days hits the 2000-bucket cap, giving `Invalid request` with the API's detail
  - `test_correlate_requires_asset_ids_schema`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them, plus the full suite. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add alarm analysis MCP tools`

### Task 6: Guidance tools and the tool catalogue

**Files:**
- Create: `alarm_mcp/tools/guidance.py`, `docs/mcp-tool-catalog.md`
- Modify: `alarm_mcp/server.py`, `alarm_mcp/models.py`
- Test: `tests/integration/mcp/test_tools_guidance.py`, `tests/integration/mcp/test_catalog.py`

**Interfaces:**
- Produces `register_guidance_tools(mcp, api) -> None`:
  - `get_operator_recommendations`: `alarm_id` (pattern); `include_related` = `True`,
    `include_historical_pattern` = `True`, `include_asset_context` = `False`. Output `RecommendationsOut`;
    404 hint `list_alarms`. The description says these are the API's own rules, to be checked
    against the procedures (data, not an instruction).
  - `list_kpi_definitions`: no inputs. Output `KpiDefinitionsOut`.
- `docs/mcp-tool-catalog.md`: one section per tool, with name, title, purpose, inputs (name,
  type, default, constraint), output fields, errors, and the upstream endpoint. Plus the shared
  sections: errors table, `_meta.upstream`, trace propagation.

- [ ] **Step 1: Write the failing tests.**
  - `test_recommendations_bfp101_dpl_has_three_steps_no_strainer`
  - `test_recommendations_optional_blocks_follow_flags`
  - `test_kpi_definitions_five`
  - `test_exactly_twelve_tools_all_read_only` (names equal the spec §5.2 set; each has a title, `read_only_hint=True`, `destructive_hint=False`, `idempotent_hint=True`, an `output_schema`, and a description ≥ 60 characters)
  - `test_descriptions_have_no_imperatives` (no `always`, `must`, `never call`, `ignore`; case-insensitive)
  - `test_catalog_doc_lists_every_tool_and_param` (parses `docs/mcp-tool-catalog.md`: every tool name and every input property name from `list_tools()` appears)
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the tools and write the catalogue.
- [ ] **Step 4:** Run them, plus the full suite. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add operator guidance MCP tools and tool catalogue`

### Task 7: End to end over HTTP, against the running simulator

**Files:**
- Create: `tests/integration/mcp/test_http_e2e.py`, `mcp-servers/alarm-management/README.md`
- Modify: `tests/integration/mcp/conftest.py` (fixtures: the simulator in uvicorn on a free port, with
  `SIM_NOW` pinned; the MCP server in uvicorn pointed at it; structlog/stdout capture)

**Interfaces:**
- Consumes: everything above. No new production code is expected. If a test fails, fix the code
  under test.

- [ ] **Step 1: Write the failing tests.** (They fail first because the fixtures and README are missing.)
  - `test_http_call_propagates_trace_to_simulator`: call `list_alarms` with `meta={"trace_id":"e2e-trace-1","conversation_id":"c-9","client_id":"backend"}`. The simulator log line for that request carries `trace_id=e2e-trace-1`, `client_id=backend` and `metadata_tag=c-9:list_alarms`. The result's `_meta.trace_id` is `e2e-trace-1`
  - `test_http_retry_against_simulator_fault`: the simulator has `SIM_FAULTS=priority:503`; `score_alarm_priority` gives the unavailable text with `attempts 3`, and `_meta`/log `attempts=3`
  - `test_no_secret_in_logs_or_results`: scan all captured output and every result field for both tokens and the word `Bearer`
  - `test_readme_documents_every_env_var`: every `Settings` alias appears in the README and in `.env.example`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Add the fixtures and the README. The README covers: run on its own (`uv run python -m alarm_mcp` with `MCP_SERVER_TOKEN=...`), the env vars, and connecting from Claude Code with `claude mcp add --transport http alarm-management http://localhost:9000/mcp --header "Authorization: Bearer …"`, the MCP Inspector, and the tests.
- [ ] **Step 4:** Run them, plus the full suite. Also run a manual smoke test: start the simulator and the MCP server, then `list_tools` from a short script. Expected: PASS, 12 tools.
- [ ] **Step 5: Commit.** `test: run MCP server end to end over HTTP against the simulator`

### Task 8: Docs, requirements, handbook

**Files:**
- Modify: `docs/design-decisions.md`:
  - add DD-07, MCP server design: official SDK v2.3 `MCPServer`, stateless streamable HTTP with JSON responses, a static service bearer token through ASGI middleware instead of SDK OAuth, closures for dependency injection, `_meta.upstream` as a list, the annotation set, why `open_world_hint=False`
  - record the options considered and the sources
- Modify: `docs/requirements.md` (MCP-01..12 → done with evidence; TEST-02 MCP tests → done or doing as evidence allows)
- Modify: `README.md` (remove *(planned)* from the tool catalogue link; add how to run the MCP server)
- Modify: `docs/handbook/index.html` (statuses, PHASE, STACK, LOG). Republish only if the artifact owner's account is signed in; otherwise note it in the PR.
- Modify: `docs/superpowers/specs/...design.md` §5. Note three refinements:
  - `_meta.upstream` is a list
  - the extra annotations
  - `min_support` defaults to 2 in the tool

- [ ] **Step 1:** Update the docs.
- [ ] **Step 2:** Run `ruff format --check . && ruff check . && mypy && pytest -q --cov && bash scripts/contract.sh`. Expected: all green, contract `62 requests, 0 failures`.
- [ ] **Step 3: Commit and push.** `docs: document MCP server, tools and decisions`. Open a PR, then watch CI.

---

## Self-review notes

- **Spec coverage (§5):**
  - MCP-01 (Tasks 1–7)
  - MCP-02/03 (Tasks 4–6, with the catalogue test)
  - MCP-04/05 (typed models, schema rejection, output validation, `check_window`)
  - MCP-06 (Settings, bearer upstream, `MCP_SERVER_TOKEN`)
  - MCP-07 (the error table, Task 3)
  - MCP-08 (Task 2)
  - MCP-09 (Task 3 and the Task 7 e2e)
  - MCP-10 (Task 4)
  - MCP-11 (Task 3 log event, Task 7 secret scan)
  - MCP-12 (`__main__`, README, Task 7)
  - GUI-06's upstream record: `_meta.upstream`, Tasks 2–3
- **Refinements to the spec**, ledger them at execution:
  - `_meta.upstream` is a list, because paging makes several calls
  - the extra annotations come from the build-mcp-server skill
  - waits are 0.5 s then 1 s for 3 attempts (the spec's 2 s step applies only with 4 attempts)
  - stdio stays cut (§17)
- **Plan 1 deferred minors closed here:** the correlation-lift note (Task 5). The others stay deferred.
- **Out of scope:**
  - the MCP client and tool registry in the backend (Plan 4)
  - Docker and Compose (Plan 6, which adds `mcp-server:*` to `MCP_ALLOWED_HOSTS`)
  - the date the model treats as "now" (Plan 4: the backend gives it in the prompt; the demo pins it to `SIM_NOW`)

# Alarm Management API: integration guide

The copilot reaches the Alarm API **only through the MCP server**. This page documents the
API itself, as served by the local simulator in `apps/alarm-api-simulator`. The simulator
follows the three supplied Postman collections (committed copy in `tests/contract/postman/`)
exactly. Every shape beyond the fields Postman reads is our own design and is fixed here.

## Basics

| Item | Value |
|---|---|
| Base URL | `http://localhost:8000` (Compose: `http://simulator:8000`) |
| Auth | `Authorization: Bearer <token>` on every endpoint except `GET /health`. Token from `ALARM_API_TOKEN` (default `demo-token`, as in Postman). Missing or wrong token → `401` |
| Content type | JSON in, JSON out. Times are UTC ISO-8601 with a `Z` suffix |
| Run it | `uv run python -m alarm_api_simulator` (or `make sim`) |

### Trace headers

`trace_id`, `x-client-id` and `x-metadata-tag` (literal names, as Postman sends them) are read
on every request, bound to the structured request log, and echoed back as response headers. If
`trace_id` is missing, the simulator generates one (32 hex characters). The MCP server forwards
these headers so one `trace_id` follows a question from the GUI to the API log.

### Error envelope

Every error has the same body:

```json
{"error": {"code": "not_found", "message": "No alarm with id 'ALM-999999'", "trace_id": "…", "details": null}}
```

| HTTP | `code` | When |
|---|---|---|
| 400 | `bad_request` | Malformed request |
| 401 | `unauthorized` | Missing or wrong bearer token |
| 404 | `not_found` | Unknown asset, alarm or calculation id; unknown path |
| 422 | `validation_error` | Bad parameter or body; `details.errors` lists each problem |
| 429 | `rate_limited` | Fault injection only |
| 500 / 502 | `internal_error` | Unexpected error, or fault injection |
| 503 | `unavailable` | Fault injection only |

### Pagination

`GET /alarms` takes `page` (1-based, default 1) and `page_size` (1..200, default 50) and returns
`pagination: {page, page_size, total_items, total_pages}`. A page past the end returns
`data: []` with the real totals. `page_size > 200` → `422`.

## How the MCP server calls the API

The client is `mcp-servers/alarm-management/alarm_mcp/upstream.py` (`AlarmApiClient`). Tests run
it against the simulator in memory (`tests/integration/mcp/`), and
`make contract` (`scripts/contract.sh`) checks the simulator against the Postman collections.

| Item | What the client does |
|---|---|
| Base URL | `ALARM_API_BASE_URL` (default `http://localhost:8000`) |
| Auth | Adds `Authorization: Bearer <ALARM_API_TOKEN>` to every request. The token never appears in results, logs or errors. Callers of the MCP server use a separate token, `MCP_SERVER_TOKEN` |
| Trace headers | Sends the literal `trace_id`, `x-client-id` and `x-metadata-tag` (`<conversation_id>:<tool>`) on every request (`alarm_mcp/trace.py`). Values that are not short safe tokens are replaced with a generated id |
| Query encoding | `None` values are dropped, lists become comma lists (`severity=high,critical`), times become UTC `...Z` (`encode_params`) |
| Paths | One per tool: `GET /assets/search`, `GET /assets/{id}/metadata`, `GET /alarms`, `GET /alarms/{id}`, the six `POST /alarms/...` analysis paths, `POST /recommendations/operator-actions`, `GET /analytics/kpi-definitions`. The tool-to-path table is `docs/mcp-tool-catalog.md` |
| Not called | `GET /health` and `/calculation-code/*` |

**Pagination.** `list_alarms` reads `GET /alarms` page by page (`page_size` 1–200, default 100)
until it has `max_items` alarms (default 200) or the last page, at most 10 pages per call. It
reports `total_items`, `returned` and `truncated`, and one upstream record per page.

**Timeouts and retries.**
- Each attempt times out after `ALARM_API_TIMEOUT_S` (default 10 s).
- Up to `ALARM_API_MAX_ATTEMPTS` attempts (default 3, at most 5), only for timeouts, connection
  errors, 429, 500, 502, 503 and 504. 4xx answers are final.
- Waits before the next attempt: 0.5 s, then 1 s, each with ±20 % jitter. A `Retry-After` header
  raises the wait, capped at 10 s.
- The whole tool call, retries and pages included, stops after 60 s (`TOOL_DEADLINE_S` in
  `alarm_mcp/pipeline.py`).
- Tests: `tests/integration/mcp/` drive these paths with the simulator's `SIM_FAULTS`.

**Errors.** The API's error envelope (above) is read for its `message` and the first validation
errors, then mapped to a tool error (`invalid`, `auth`, `not_found`, `unavailable`,
`bad_response`) with a message that says what to do next. The table is in the catalogue.

**Every call is recorded.** `_meta.upstream` on each tool result lists the method, path, query,
body, status, duration, attempts and response headers (never request headers). The GUI trace
drawer shows it.

## Endpoints

"Postman reads" lists the response fields the collections use (variables they set or tests
they run). Fault names are for `SIM_FAULTS`.

### `GET /health` (no auth)

`{"status": "ok"}`.

### `GET /assets/search`

| Parameter | Accepts |
|---|---|
| `query` | required, ≥1 character; matched against name, type and id |
| `limit` | 1..50, default 10 |
| `unit`, `site` | optional exact filters |

Response: `{results: [{asset_id, name, asset_type, site, unit, criticality, match_score}]}`,
best match first (`1.0` exact, `0.9` prefix, `0.8` word, `0.6` substring).
Postman reads `results[0].asset_id`. Fault: `assets_search`.

### `GET /assets/{asset_id}/metadata`

Response: `{asset_id, name, asset_type, site, unit, manufacturer, model, install_date,
criticality, operating_limits{}, related_assets: [{asset_id, name, relation}],
maintenance_history: [{date, work_order, description}]}`. Unknown id → `404`.
Fault: `asset_metadata`.

### `GET /alarms`

| Parameter | Accepts |
|---|---|
| `asset_id`, `site`, `unit` | optional exact filters |
| `status` | optional: `active`, `acknowledged` or `cleared`; anything else → `422` |
| `severity` | optional comma list of `medium`, `high`, `critical`; an unknown value → `422` |
| `alarm_type` | optional comma list of `safety`, `device`, `process`; an unknown value → `422` |
| `start_time`, `end_time` | optional; half-open window `start_time <= alarm.start_time < end_time`; start ≥ end → `422` |
| `page`, `page_size` | see Pagination |
| `sort_by` | `start_time` (default), `severity`, `priority` |
| `sort_order` | `desc` (default) or `asc`; for `priority`, `desc` means most urgent first |

Response: `{data: [alarm], pagination}` where an alarm is
`{alarm_id, asset_id, alarm_name, alarm_type, severity, status, priority, start_time,
end_time, ack_time, value, limit, unit_of_measure, site, unit}`. `priority` is 1..4 from the
priority score (P1 = 1). Postman reads `data[0].alarm_id` and sends `asset_id`, `site`,
`status`, `unit`, `start_time`, `end_time`. Fault: `alarms`.

### `GET /alarms/{alarm_id}`

One alarm plus `{description, setpoint, related_alarm_ids}`. Related alarms are on the same or
a related asset and start within ±15 minutes. Unknown id → `404`. Fault: `alarm`.

### Analysis bodies (shared fields)

The summary and trends bodies share: `time_range: {start_time, end_time}` (required, start <
end), and optional `asset_ids`, `site`, `unit`, `severity: []`, `alarm_types: []`.

### `POST /alarms/summary`

Extra body fields: `group_by: []` of `asset_id | asset_name | alarm_name | severity |
alarm_type | site | unit`; `kpis: []` of the five KPIs below (default `["alarm_count"]`).
Unknown KPI → `422`.

Response: `{time_range, group_by, groups: [{key: {field: value}, kpis: {name: number}}],
totals: {name: number}}`. Groups are sorted by alarm count, largest first. With no `group_by`
there is one group with `key: {}`. Fault: `summary`.

| KPI | Definition |
|---|---|
| `alarm_count` | Alarms that started in the range |
| `recurring_rate` | Share whose asset and name also occurred in the previous 24 h (within the range), 0–1 |
| `avg_ack_delay` | Mean seconds from start to acknowledgement over acknowledged alarms; `null` if none |
| `critical_count` | Critical-severity alarms |
| `suppression_candidate_rate` | Share that cleared in under 60 s |

### `POST /alarms/trends`

Extra body fields: `bucket: daily | hourly` (default `daily`); `metrics: []` of `alarm_count`,
`avg_ack_delay` (duplicates are dropped). Response: `{bucket, series: [{metric, points: [{t,
value}]}]}`. Buckets start at the start of the hour or day that contains `start_time`. Every
bucket appears; empty buckets have count `0` and ack `null`. More than 2000 buckets → `422`.
Fault: `trends`.

### `POST /alarms/correlation`

Body: `asset_ids` (required, ≥1), `time_range`, `correlation_method: "cooccurrence"`
(default), `lag_window_minutes` (1..120, default 15), `severity_threshold: medium | high |
critical` (default `medium`), `min_support` (≥1, default 1).

Response: `{method, lag_window_minutes, pairs: [{alarm_a: {asset_id, alarm_name}, alarm_b:
{asset_id, alarm_name}, support, confidence, lift, median_lag_minutes}]}`, top 20 by support.

How it works: anchors are alarms on the requested assets at or above the threshold.
Candidates are alarms on the requested assets **and their related assets**, at any severity.
For each anchor (asset, name) and candidate (asset, name):
`support` = anchors with a candidate within ±lag; `confidence = support / anchors`;
`lift = confidence / (candidates × 2 × lag / window_minutes)`; `median_lag_minutes` is the
median of (nearest candidate start − anchor start), so **negative means the candidate usually
comes first**. Same-asset, same-name pairs are excluded. Fault: `correlation`.

### `POST /alarms/flood-analysis`

Body: `time_range`, `unit?`, `site?`, `threshold_count` (default 10), `rolling_window_minutes`
(default 10). Response: `{unit, site, threshold_count, rolling_window_minutes, flood_windows:
[{start, end, alarm_count, top_alarms: [{alarm_name, count}]}]}`. A window is a run where at
least `threshold_count` alarms start within the rolling window; overlapping runs merge; `end`
is the start of the last alarm in the run; `top_alarms` holds the top 3.
Postman reads `flood_windows[].start/end`. Fault: `flood`.

### `POST /alarms/rationalization-candidates`

Body: `time_range`, `asset_ids?`, `site?`, `unit?`, `recurrence_threshold` (default 5),
`stale_minutes_threshold` (optional; no stale check without it).
Response: `{candidates: [{alarm_name, asset_id, reason: chattering | stale, recurrence,
stale_minutes}]}`.
**Chattering:** the same asset and name occur at least `recurrence_threshold` times in the
range. **Stale:** still open (active, or acknowledged with no end) for longer than the stale
threshold, measured to the earlier of now and the range end. Fault: `rationalization`.

### `POST /alarms/priority-score`

Body: `{alarm_id}`. Unknown id → `404`. Response: `{alarm_id, score: 0..100, priority:
"P1".."P4", factors: [{name, weight, value}]}`.

| Factor | Weight | Value |
|---|---|---|
| `severity` | 0.4 | critical 1.0, high 0.7, medium 0.4 |
| `asset_criticality` | 0.3 | high 1.0, medium 0.6, low 0.3 |
| `active` | 0.2 | 1.0 if active, else 0 |
| `recurrence_24h` | 0.1 | min(n / 5, 1), n = alarms on the same asset in the 24 h before this one |

`score = round(100 × Σ weight × value)`; P1 ≥ 75, P2 ≥ 50, P3 ≥ 25, otherwise P4.
Fault: `priority`.

### `POST /recommendations/operator-actions`

Body: `{alarm_id, include_related, include_asset_context, include_historical_pattern}` (the
flags default to `false`). Unknown id → `404`. Response: `{alarm_id, alarm_name, asset_id,
actions: [{step, action, rationale, source: "alarm_response_rules"}], related_context,
asset_context, historical_pattern}`. Each optional block is `null` unless its flag is set:

- `related_context`: `{related_alarm_ids, related_alarms: [{alarm_id, asset_id, alarm_name, severity, start_time}]}`
- `asset_context`: `{asset_id, name, asset_type, criticality, operating_limits, related_assets}`
- `historical_pattern`: `{occurrences_30d, last_occurrence, recurring}` (recurring = 3 or more in 30 days)

Actions come from fixed rules keyed by alarm name (`Discharge Pressure Low`, `Motor Current
High`, `Discharge Pressure High`, `Motor Trip`, `Bearing Temperature High`, `Level High`); any
other name gets a generic two-step rule. The `Discharge Pressure Low` rule says acknowledge,
monitor for 30 minutes, then notify the supervisor. It deliberately **does not** mention the
suction strainer, so the copilot has to find that in the maintenance manual and flag the gap.
Fault: `recommendations`.

### `POST /calculation-code/generate`

Body: `{calculation_type: alarm_flood_index | critical_alarm_density |
operator_response_efficiency | nuisance_alarm_score, filters: {start_time, end_time, unit?,
site?}}`. Response: `{calculation_id, calculation_type, language: "python", code, filters}`.
`calculation_id = "calc-" + sha256(type + canonical filters JSON)[:12]`, so the same request
always gives the same id. `code` is a read-only template that shows the formula. Postman reads
`calculation_id`. Fault: `calc_generate`.

### `POST /calculation-code/execute`

Body: `{calculation_id, filters?}`; the stored filters are used if `filters` is omitted. Unknown
id → `404`. Response: `{calculation_id, calculation_type, result: {value, unit, details},
computed_at}`. **No code is executed:** the simulator calls its own built-in function for the
type. A test replaces `exec` and `eval` with functions that fail, and execute still succeeds.

| Type | Result |
|---|---|
| `alarm_flood_index` | Share of 10-minute windows (from range start) with ≥10 alarms |
| `critical_alarm_density` | Critical alarms per asset per day |
| `operator_response_efficiency` | Share of alarms acknowledged within 5 minutes |
| `nuisance_alarm_score` | Share of alarms that chatter (same asset and name again within 10 min) or last under 60 s |

Fault: `calc_execute`. Generated entries live in memory, so a restart forgets them;
regenerate to get the same id back.

### `GET /analytics/kpi-definitions`

`{kpis: [{name, definition, formula, unit}]}`, one entry for each of the five summary KPIs.
Fault: `kpis`.

## Sites, units and assets

| Site | Unit | Assets |
|---|---|---|
| EastRefinery | Unit 2 | BFP-101 Boiler Feed Pump 101, BFP-102 Boiler Feed Pump 102, DA-101 Deaerator 101, BLR-201 Boiler 201 |
| EastRefinery | Unit 3 | HX-301 Heat Exchanger 301, P-301 Process Pump 301 |
| NorthPlant | Unit 1 | C-201, C-202, C-203 Compressors |
| NorthPlant | Unit 4 | CT-401 Cooling Tower Fan 401, TK-401 Storage Tank 401 |
| SouthPlant | Unit 5 | M-501 Motor 501, M-502 Motor 502, P-501 Pump 501, MCC-501 MCC Breaker 501, FAN-501 Cooling Fan 501 |

## Seed data

Generated by code with a fixed seed, not stored as a file. There are two blocks built by the
same story functions:

- **Rolling block:** the 120 days before `SIM_NOW`. Every event sits at a fixed offset back
  from `SIM_NOW`, so "the last 90 days" shows the same stories on any date.
- **Postman block:** 2026-05-01..2026-07-01, the window the Postman collections use. Alarms
  that would still be open are cleared here, because the window is in the past.

| Story | Assets | What the data shows | Question it answers |
|---|---|---|---|
| Acceptance scenario | BFP-101 (EastRefinery, Unit 2) | 21 high `Discharge Pressure Low` in 90 days (3 in the last 24 h, latest active), 6 escalations to critical, plus `Bearing Temperature High` and `Vibration High`. 18 of 21 are preceded 5–12 min by `Suction Strainer DP High`; most coincide with `Level Low` on DA-101. Points to strainer fouling / low NPSH → cavitation | Investigate recurring high-severity alarms for Boiler Feed Pump 101 |
| Active critical | BFP-102 | Two active critical alarms: `Motor Current High` (35 min ago), `Discharge Pressure Low` (80 min ago) | Show active critical alarms for BFP-102 and recommend actions |
| Compressors | C-201/C-202/C-203 (NorthPlant, Unit 1) | 8 `Discharge Pressure High` each in 90 days, each preceded 2–10 min by `Anti-Surge Valve Position Deviation`; one active on C-202 | Why are compressor discharge pressure alarms repeating? |
| Priority | EastRefinery | BFP-102 `Motor Current High` scores highest (P1) among the active alarms | Which alarm has the highest priority in EastRefinery, and why? |
| Motor trip | M-501 (SouthPlant, Unit 5) | Active `Motor Trip`, preceded by FAN-501 `Cooling Fan Failure` (−9 min), P-501 `Low Flow` (−4 min), MCC-501 `Breaker Trip` (−1 min); repeated 30 and 60 days ago | What related assets should be inspected for this motor trip? |
| Conflict | BFP-101 recommendations | The API says acknowledge and monitor; the manual says inspect the suction strainer after repeated trips | Are the API recommendations consistent with the maintenance manual? |
| Flood | EastRefinery Unit 2 | 14 alarms within 8 minutes about 20 days ago (BLR-201, DA-101, BFP-102) | Flood analysis |
| Chattering and stale | NorthPlant Unit 4 (CT-401, TK-401) | CT-401 `Fan Vibration High` 12 times in one day, each under 60 s; TK-401 `Level High` acknowledged and open for 300 min | Rationalization candidates |
| Critical density | HX-301 (EastRefinery, Unit 3) | 5 critical `Outlet Temperature High` in 90 days | Critical alarm density calculation |

Background noise: about one medium alarm every two days per asset, with names that never
clash with a story on that asset.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `ALARM_API_TOKEN` | `demo-token` | Bearer token the simulator accepts |
| `SIM_NOW` | current time | Anchor for the rolling block, for example `2026-12-04T08:00:00Z` (a value without a zone is read as UTC). The tests pin it; the Compose stack, and so the recorded demo, uses the current time unless it is set |
| `SIM_SEED` | `42` | Random seed for the generator |
| `SIM_FAULTS` | empty | Comma list of `endpoint:action`, for example `correlation:500,alarms:slow`. Actions: `429`, `500`, `502`, `503`, `slow`. Off by default; used by retry tests and the degraded-scenario demo |
| `SIM_SLOW_SECONDS` | `15` | Delay used by the `slow` action |
| `LOG_LEVEL` | `INFO` | Structured JSON log level |

## Contract test

```bash
make contract        # or: bash scripts/contract.sh
```

The script starts the simulator, waits for `/health`, runs all three collections with
`newman@6.2.3`, and then runs `scripts/check_newman_report.py`. Most Postman requests have no
test scripts, so the checker also fails on any HTTP status ≥ 400 or request error, printing
`<collection> :: <request> :: <reason>`. CI runs the same job (`contract`) and uploads the
newman JSON reports. Current result: `contract OK: 3 reports, 62 requests, 0 failures`.

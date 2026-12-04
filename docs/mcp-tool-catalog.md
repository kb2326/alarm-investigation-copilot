# MCP tool catalogue: `alarm-management`

The MCP server in `mcp-servers/alarm-management` exposes the Alarm Management API as **12
read-only tools**. The copilot reaches the Alarm API only through these tools.
`tests/integration/mcp/test_catalog.py` checks that every tool and every input parameter listed
here matches what the server publishes.

## Common to every tool

- **Annotations:**
  - `title` (shown below each tool's name)
  - `read_only_hint=true`, `destructive_hint=false`, `idempotent_hint=true`
  - `open_world_hint=false`: the tools only reach our own Alarm API, not the open web
- **Schemas:**
  - Typed inputs: the SDK rejects bad arguments before any upstream call.
  - Typed outputs: the upstream response is validated against them, and `structured_content`
    follows the published `output_schema`.
  - `content[0].text` carries the same JSON, for clients that don't read structured output.
- **Times:** ISO-8601. A time without a zone is read as UTC. Windows are half-open: `start_time`
  is inclusive, `end_time` exclusive. A start time not before the end time is rejected before
  any upstream call.
- **Auth:**
  - Callers send `Authorization: Bearer <MCP_SERVER_TOKEN>`.
  - The server adds its own `ALARM_API_TOKEN` when calling the Alarm API.
  - Neither token ever appears in a result, a log line or an error.
- **Trace:**
  - The caller may send `_meta` with `trace_id`, `conversation_id` and `client_id`. If
    `_meta` doesn't carry them, the server falls back to the `trace_id` and `x-client-id` HTTP
    headers.
  - The server forwards them upstream as the literal headers `trace_id`, `x-client-id` and
    `x-metadata-tag` (`<conversation_id>:<tool>`).
  - Values that aren't short, safe tokens (`[A-Za-z0-9._:-]`, at most 128 characters) are
    replaced with a generated id.
- **Result `_meta`:**
  - `trace_id`
  - `upstream`: a list, one record per upstream request, with `method`, `path`, `query`,
    `body`, `status`, `duration_ms`, `attempts` and `response_headers`. Request headers and
    credentials are never included.
  - The upstream records are present on errors too, so the inspector shows failed and retried
    calls.
- **Retries:**
  - Only on timeouts, connection errors, 429 and 5xx.
  - `ALARM_API_MAX_ATTEMPTS` attempts (default 3).
  - Waits of 0.5 s then 1 s, each with ±20 % jitter. `Retry-After` is honoured, capped at 10 s.
  - Never retried on 4xx.
- **Errors** come back as `is_error=true` results whose text says what to do next:

| Situation | Text |
|---|---|
| Bad arguments (schema) | the SDK's validation message naming the field |
| Bad time window | `Invalid request: start_time must be before end_time. Expected: ISO-8601 times …` |
| API 400 / 422 | `Invalid request: <API detail>. Expected: <what the tool accepts>` |
| API 401 / 403 | `Alarm API rejected the server's credentials (configuration problem, not retryable)` |
| API 404 | `No <asset\|alarm> with id <id>. Use <search_assets\|list_alarms> to find valid ids` |
| Retries exhausted | `Alarm API unavailable after <n> attempts (last: <HTTP 503\|timeout>). Try later or continue without this data` |
| Response doesn't match the output schema | `Alarm API returned an unexpected response for <tool>` |
| Whole call over 60 s (retries and pages included) | `Alarm API did not finish within 60 s for <tool>. Try later or continue without this data` |
| Unexpected server error | `Internal error in <tool>; see server logs (trace_id <id>)` |

## Asset tools

### `search_assets`
**Search assets.** `GET /assets/search`. Find assets by name, type or id. Matches come best first.

| Input | Type | Default | Notes |
|---|---|---|---|
| `query` | string, 1–100 characters | required | name, type or id |
| `unit` | string | none | exact unit, e.g. `Unit 2` |
| `site` | string | none | exact site, e.g. `EastRefinery` |
| `limit` | integer 1–50 | 10 | |

Output: `results[]` of `{asset_id, name, asset_type, site, unit, criticality, match_score}`. A
`match_score` of 1.0 means an exact match.

### `get_asset_metadata`
**Get asset metadata.** `GET /assets/{asset_id}/metadata`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `asset_id` | string `^[A-Z]{1,5}-\d{3}$` | required | e.g. `BFP-101`; 404 points to `search_assets` |

Output: `asset_id, name, asset_type, site, unit, manufacturer, model, install_date, criticality,
operating_limits{}, related_assets[{asset_id, name, relation}], maintenance_history[{date,
work_order, description}]`.

## Alarm tools

### `list_alarms`
**List alarms.** `GET /alarms`, following pages.

| Input | Type | Default | Notes |
|---|---|---|---|
| `asset_id` | string (asset id pattern) | none | |
| `site`, `unit` | string | none | |
| `severity` | list of `medium`, `high`, `critical` | none | any of |
| `status` | `active`, `acknowledged` or `cleared` | none | |
| `alarm_type` | list of `safety`, `device`, `process` | none | any of |
| `start_time`, `end_time` | date-time | none | checked when both are given |
| `sort_by` | `start_time`, `severity` or `priority` | `start_time` | |
| `sort_order` | `asc` or `desc` | `desc` | `desc` = newest, most severe or most urgent first |
| `page` | integer ≥ 1 | 1 | first page read |
| `page_size` | integer 1–200 | 100 | alarms per upstream page |
| `max_items` | integer 1–1000 | 200 | stop after this many; at most 10 pages per call, so `max_items` ≤ 10 × `page_size` |

Output: `{alarms[], total_items, returned, truncated}`. Each alarm has `alarm_id, asset_id,
alarm_name, alarm_type, severity, status, priority (1–4), start_time, end_time, ack_time, value,
limit, unit_of_measure, site, unit`. `truncated` is true when more alarms matched than were
returned. `_meta.upstream` has one record per page read.

### `get_alarm`
**Get alarm.** `GET /alarms/{alarm_id}`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `alarm_id` | string `^ALM-\d{6}$` | required | 404 points to `list_alarms` |

Output: every `list_alarms` field plus `description`, `setpoint` and `related_alarm_ids`. Related
alarms are on the same or a related asset, within ±15 minutes.

## Analysis tools

These tools take `start_time` and `end_time` (both required). The server turns them into the
API's `time_range`.

### `summarize_alarms`
**Summarize alarms.** `POST /alarms/summary`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `start_time`, `end_time` | date-time | required | |
| `asset_ids` | list of asset ids | none | |
| `site`, `unit` | string | none | |
| `severity` | list of severities | none | |
| `alarm_types` | list of alarm types | none | |
| `group_by` | list of `asset_id`, `asset_name`, `alarm_name`, `severity`, `alarm_type`, `site`, `unit` | `["alarm_name"]` | `[]` = one total |
| `kpis` | list of `alarm_count`, `recurring_rate`, `avg_ack_delay`, `critical_count`, `suppression_candidate_rate` | `["alarm_count","recurring_rate","avg_ack_delay"]` | |

Output: `{time_range, group_by, groups[{key{}, kpis{}}], totals{}}`, with the largest group first.

### `get_alarm_trends`
**Get alarm trends.** `POST /alarms/trends`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `start_time`, `end_time` | date-time | required | at most 2000 buckets |
| `asset_ids`, `site`, `unit`, `severity`, `alarm_types` | as above | none | |
| `bucket` | `daily` or `hourly` | `daily` | |
| `metrics` | list of `alarm_count`, `avg_ack_delay` | `["alarm_count"]` | |

Output: `{bucket, series[{metric, points[{t, value}]}]}`. Every bucket is present: empty buckets
have a count of 0 and an ack delay of null.

### `correlate_alarms`
**Correlate alarms.** `POST /alarms/correlation` (method `cooccurrence`).

| Input | Type | Default | Notes |
|---|---|---|---|
| `asset_ids` | list of asset ids, at least 1 | required | anchor assets; related assets are searched too |
| `start_time`, `end_time` | date-time | required | |
| `lag_window_minutes` | integer 1–120 | 15 | |
| `severity_threshold` | `medium`, `high` or `critical` | `medium` | minimum anchor severity |
| `min_support` | integer ≥ 1 | 2 | the tool's default; the API's own default is 1 |

Output: `{method, lag_window_minutes, pairs[{alarm_a{asset_id, alarm_name}, alarm_b{…}, support,
confidence, lift, median_lag_minutes}]}`, top 20 by support. A negative `median_lag_minutes`
means `alarm_b` usually comes first. Rank pairs by support and confidence: lift is inflated for
rare alarms.

### `analyze_alarm_floods`
**Analyze alarm floods.** `POST /alarms/flood-analysis`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `start_time`, `end_time` | date-time | required | |
| `unit`, `site` | string | none | |
| `threshold_count` | integer ≥ 2 | 10 | alarms that make a flood |
| `rolling_window_minutes` | integer 1–1440 | 10 | |

Output: `{unit, site, threshold_count, rolling_window_minutes, flood_windows[{start, end,
alarm_count, top_alarms[{alarm_name, count}]}]}`.

### `find_rationalization_candidates`
**Find rationalization candidates.** `POST /alarms/rationalization-candidates`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `start_time`, `end_time` | date-time | required | |
| `asset_ids`, `site`, `unit` | as above | none | |
| `recurrence_threshold` | integer ≥ 2 | 5 | chattering threshold |
| `stale_minutes_threshold` | integer ≥ 1 | none | no stale check when omitted |

Output: `candidates[{alarm_name, asset_id, reason: chattering|stale, recurrence, stale_minutes}]`.

### `score_alarm_priority`
**Score alarm priority.** `POST /alarms/priority-score`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `alarm_id` | string `^ALM-\d{6}$` | required | 404 points to `list_alarms` |

Output: `{alarm_id, score 0–100, priority P1–P4, factors[{name, weight, value}]}`. The factors are
`severity` (weight 0.4), `asset_criticality` (0.3), `active` (0.2) and `recurrence_24h` (0.1).

## Guidance tools

### `get_operator_recommendations`
**Get operator recommendations.** `POST /recommendations/operator-actions`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `alarm_id` | string `^ALM-\d{6}$` | required | 404 points to `list_alarms` |
| `include_related` | boolean | true | related alarms within ±15 min |
| `include_historical_pattern` | boolean | true | 30-day history |
| `include_asset_context` | boolean | false | limits and related assets |

Output: `{alarm_id, alarm_name, asset_id, actions[{step, action, rationale, source}],
related_context, asset_context, historical_pattern}`. A block the request didn't ask for is null.
The actions are the API's generic rules for that alarm name. The procedures and manuals can
extend or contradict them, and the copilot checks for that (FLOW-05).

### `list_kpi_definitions`
**List KPI definitions.** `GET /analytics/kpi-definitions`. No inputs.

Output: `kpis[{name, definition, formula, unit}]` for the five KPIs that `summarize_alarms`
reports.

## Not exposed

`/health` and `/calculation-code/*` are not tools. The calculation endpoints exist for the
Postman contract, and the copilot's questions don't need them.

# MCP tool catalogue: `alarm-management`

The MCP server in `mcp-servers/alarm-management` exposes the Alarm Management API as **12
read-only tools**. The copilot reaches the Alarm API only through these tools. A 13th tool,
`search_procedures`, is agent-side and covered at the end.

Two tests keep this page honest: `tests/integration/mcp/test_catalog.py` checks every input
parameter against what the server publishes, and `tests/unit/test_docs.py` checks that every
registered tool, and `search_procedures`, has a section with Input, Output, Errors and Example.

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
- **Timeout and retries:**
  - Each upstream attempt times out after `ALARM_API_TIMEOUT_S` (default 10 s).
  - Retried only on timeouts, connection errors, 429, 500, 502, 503 and 504.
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

**Errors:** An empty `query` or a `limit` outside 1–50 is rejected by the schema. No match is not an error: `results` is `[]`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `search_assets(query="Boiler Feed Pump 101", limit=2)`

```json
{"results": [{"asset_id": "BFP-101", "name": "Boiler Feed Pump 101", "asset_type": "boiler_feed_pump",
  "site": "EastRefinery", "unit": "Unit 2", "criticality": "high", "match_score": 1.0}]}
```

### `get_asset_metadata`
**Get asset metadata.** `GET /assets/{asset_id}/metadata`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `asset_id` | string `^[A-Z]{1,5}-\d{3}$` | required | e.g. `BFP-101`; 404 points to `search_assets` |

Output: `asset_id, name, asset_type, site, unit, manufacturer, model, install_date, criticality,
operating_limits{}, related_assets[{asset_id, name, relation}], maintenance_history[{date,
work_order, description}]`.

**Errors:** An id that doesn't match the pattern is rejected by the schema. An unknown id is a 404: `No asset with id BFP-999. Use search_assets to find valid ids`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `get_asset_metadata(asset_id="BFP-101")`

```json
{"asset_id": "BFP-101", "name": "Boiler Feed Pump 101", "asset_type": "boiler_feed_pump", "unit": "Unit 2",
 "manufacturer": "Sulzer", "criticality": "high",
 "operating_limits": {"discharge_pressure_min_bar": 95.0, "bearing_temp_max_c": 85.0, "vibration_max_mm_s": 7.1},
 "related_assets": [{"asset_id": "DA-101", "name": "Deaerator 101", "relation": "suction source"}, ...],
 "maintenance_history": [{"date": "2026-06-27", "work_order": "WO-48211", "description": "Suction strainer cleaned"}, ...]}
```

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

**Errors:** A bad enum value or an inverted time window is rejected before any upstream call. A filter that matches nothing returns `alarms: []`. More matches than `max_items` sets `truncated: true`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `list_alarms(asset_id="BFP-101", severity=["high","critical"], start_time="2026-09-05T08:00:00Z",
            end_time="2026-12-04T08:00:00Z", max_items=2)`

```json
{"alarms": [{"alarm_id": "ALM-001768", "asset_id": "BFP-101", "alarm_name": "Vibration High",
  "severity": "high", "status": "cleared", "priority": 2, "start_time": "2026-12-04T06:43:06Z",
  "value": 7.86, "limit": 7.1, "unit_of_measure": "mm/s", ...}, ...],
 "total_items": 53, "returned": 2, "truncated": true}
```

### `get_alarm`
**Get alarm.** `GET /alarms/{alarm_id}`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `alarm_id` | string `^ALM-\d{6}$` | required | 404 points to `list_alarms` |

Output: every `list_alarms` field plus `description`, `setpoint` and `related_alarm_ids`. Related
alarms are on the same or a related asset, within ±15 minutes.

**Errors:** A 404 means the id is unknown and the text names the tool that finds valid ids. For `get_alarm` that tool is `list_alarms`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `get_alarm(alarm_id="ALM-000001")`

```json
{"alarm_id": "ALM-000001", "asset_id": "BFP-101", "alarm_name": "Suction Strainer DP High",
 "severity": "medium", "status": "cleared", "priority": 3, "value": 0.86, "limit": 0.8,
 "description": "Differential pressure across suction strainer high", "setpoint": 0.8,
 "related_alarm_ids": ["ALM-000002", "ALM-000003", "ALM-000005"], ...}
```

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

**Errors:** An unknown KPI or group field, or a start time not before the end time, is rejected before the call. An empty window returns zero totals, not an error. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `summarize_alarms(asset_ids=["BFP-101"], severity=["high","critical"],
                 start_time="2026-09-05T08:00:00Z", end_time="2026-12-04T08:00:00Z")`

```json
{"group_by": ["alarm_name"],
 "groups": [{"key": {"alarm_name": "Discharge Pressure Low"},
             "kpis": {"alarm_count": 27.0, "recurring_rate": 0.296, "avg_ack_delay": 226.3}}, ...],
 "totals": {"alarm_count": 53.0, "recurring_rate": 0.226, "avg_ack_delay": 242.7}}
```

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

**Errors:** A window that needs more than 2000 buckets is a 422, shown as `Invalid request: …`. Hourly buckets over a long window hit this first. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `get_alarm_trends(asset_ids=["BFP-101"], start_time="2026-12-01T00:00:00Z",
                 end_time="2026-12-04T00:00:00Z")`

```json
{"bucket": "daily", "series": [{"metric": "alarm_count", "points": [
  {"t": "2026-12-01T00:00:00Z", "value": 4.0}, {"t": "2026-12-02T00:00:00Z", "value": 2.0},
  {"t": "2026-12-03T00:00:00Z", "value": 9.0}]}]}
```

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

**Errors:** An empty `asset_ids` list is rejected by the schema. No pairs above `min_support` returns `pairs: []`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `correlate_alarms(asset_ids=["BFP-101"], severity_threshold="high",
                 start_time="2026-09-05T08:00:00Z", end_time="2026-12-04T08:00:00Z")`

```json
{"method": "cooccurrence", "lag_window_minutes": 15, "pairs": [
  {"alarm_a": {"asset_id": "BFP-101", "alarm_name": "Discharge Pressure Low"},
   "alarm_b": {"asset_id": "BFP-101", "alarm_name": "Suction Strainer DP High"},
   "support": 24, "confidence": 0.889, "lift": 213.33, "median_lag_minutes": -8.4}, ...]}
```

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

**Errors:** A bad window or a `threshold_count` below 2 is rejected before the call. No flood returns `flood_windows: []`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `analyze_alarm_floods(site="EastRefinery", unit="Unit 2",
                     start_time="2026-11-01T00:00:00Z", end_time="2026-12-04T08:00:00Z")`

```json
{"unit": "Unit 2", "site": "EastRefinery", "threshold_count": 10, "rolling_window_minutes": 10,
 "flood_windows": [{"start": "2026-11-14T02:00:24Z", "end": "2026-11-14T02:07:54Z", "alarm_count": 14,
  "top_alarms": [{"alarm_name": "Feedwater Flow Low", "count": 4}, ...]}]}
```

### `find_rationalization_candidates`
**Find rationalization candidates.** `POST /alarms/rationalization-candidates`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `start_time`, `end_time` | date-time | required | |
| `asset_ids`, `site`, `unit` | as above | none | |
| `recurrence_threshold` | integer ≥ 2 | 5 | chattering threshold |
| `stale_minutes_threshold` | integer ≥ 1 | none | no stale check when omitted |

Output: `candidates[{alarm_name, asset_id, reason: chattering|stale, recurrence, stale_minutes}]`.

**Errors:** A bad window or a threshold below its minimum is rejected before the call. No candidates returns `candidates: []`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `find_rationalization_candidates(site="NorthPlant", unit="Unit 4",
    start_time="2026-09-05T08:00:00Z", end_time="2026-12-04T08:00:00Z")`

```json
{"candidates": [{"alarm_name": "Fan Vibration High", "asset_id": "CT-401", "reason": "chattering",
  "recurrence": 12, "stale_minutes": null}, ...]}
```

### `score_alarm_priority`
**Score alarm priority.** `POST /alarms/priority-score`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `alarm_id` | string `^ALM-\d{6}$` | required | 404 points to `list_alarms` |

Output: `{alarm_id, score 0–100, priority P1–P4, factors[{name, weight, value}]}`. The factors are
`severity` (weight 0.4), `asset_criticality` (0.3), `active` (0.2) and `recurrence_24h` (0.1).

**Errors:** A 404 means the id is unknown and the text names the tool that finds valid ids. For `score_alarm_priority` that tool is `list_alarms`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `score_alarm_priority(alarm_id="ALM-001768")`

```json
{"alarm_id": "ALM-001768", "score": 68, "priority": "P2",
 "factors": [{"name": "severity", "weight": 0.4, "value": 0.7},
            {"name": "asset_criticality", "weight": 0.3, "value": 1.0}, ...]}
```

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

**Errors:** A 404 means the id is unknown and the text names the tool that finds valid ids. For this tool that tool is `list_alarms`. The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `get_operator_recommendations(alarm_id="ALM-000001", include_related=false,
                             include_historical_pattern=false)`

```json
{"alarm_id": "ALM-000001", "alarm_name": "Suction Strainer DP High", "asset_id": "BFP-101",
 "actions": [{"step": 1, "action": "Acknowledge the alarm", "rationale": "Confirms an operator has seen it",
             "source": "alarm_response_rules"}, ...],
 "related_context": null, "asset_context": null, "historical_pattern": null}
```

### `list_kpi_definitions`
**List KPI definitions.** `GET /analytics/kpi-definitions`. Input: none.

Output: `kpis[{name, definition, formula, unit}]` for the five KPIs that `summarize_alarms`
reports.

**Errors:** There are no inputs, so the only failures are the common ones (upstream down, credentials). The common rules above (credentials, timeout and retries, the 60 s call limit) also apply.

**Example:** `list_kpi_definitions()`

```json
{"kpis": [{"name": "alarm_count", "definition": "Number of alarms that started in the time range",
           "formula": "count(alarms)", "unit": "alarms"}, ...]}
```

## Agent-side tool

### `search_procedures`
**Search procedures.** Not an MCP tool: the backend registers it next to the MCP tools, so the
planner sees one list (`apps/backend/copilot/agent/local_tools.py`). It calls the retrieval
service's `POST /search` (`connectors/toolsources/toolsources/retrieval.py`). The design is in
`docs/rag-design.md`.

| Input | Type | Default | Notes |
|---|---|---|---|
| `query` | string, 1–500 characters | required | what to look for, in plain words |
| `doc_types` | list of `operating_procedure`, `maintenance_manual`, `troubleshooting_guide`, `safety_instruction` | none | only these types |
| `asset_id` | string `^[A-Z]{1,5}-[0-9]{3}$` | none | the asset's own documents, its type's documents and plant-wide ones |
| `asset_type` | string `^[a-z_]{1,40}$` | none | e.g. `boiler_feed_pump` |
| `k` | integer 1–20 | 8 | passages to return |

Output: `{results[], low_confidence, reason}`. Each passage has `chunk_id, source, doc_id, title,
doc_type, section_path, revision, effective_date, asset_types, asset_ids, text, score, scores{},
suspicious`. The ledger gives each passage a `D#` id and shows it to the model inside
`<document … trust="untrusted" suspicious="true|false">` tags (`apps/backend/copilot/agent/ledger.py`).

**Auth:** none. The retrieval service is internal, on localhost or the Compose network. Trace
headers `trace_id`, `x-client-id` and `x-metadata-tag` are sent (`<conversation>:search_procedures`).

**Errors:** a 422 from the service becomes an error result naming the bad field. An unreachable
service or a 500, 502, 503 or 504 becomes `retrieval service unavailable … Continue without procedures and list it
as a gap`, and the checker then forces the status to `partial`. The client timeout is 20 s and
there is no retry. A query that matches nothing is not an error: `results: []` with a `reason`,
and `low_confidence: true`.

**Example:** `search_procedures(query="recurring low discharge pressure, what to inspect", asset_id="BFP-101")`

```json
{"results": [{"chunk_id": "OP-BFP-003#alarm-1", "source": "doc://OP-BFP-003/alarm-1",
  "doc_id": "OP-BFP-003", "title": "Boiler Feed Pump: Low Discharge Pressure Response",
  "doc_type": "operating_procedure", "section_path": "Alarm", "revision": "C",
  "text": "Discharge Pressure Low on BFP-101 or BFP-102 (high priority; ...", "suspicious": false}, ...],
 "low_confidence": false, "reason": null}
```

## Not exposed

`/health` and `/calculation-code/*` are not tools. The calculation endpoints exist for the
Postman contract, and the copilot's questions don't need them.

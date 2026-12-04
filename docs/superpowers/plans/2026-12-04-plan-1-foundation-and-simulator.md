# Plan 1: Foundation + Alarm API Simulator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Set up the Python workspace, tooling and CI, and build the Alarm API simulator. It
implements all 15 Postman endpoints with seeded stories, and all three Postman collections pass
against it in CI.

**Architecture:** This is a `uv` workspace (Python 3.12). Members:

- `apps/alarm-api-simulator` (FastAPI app, package `alarm_api_simulator`)
- `connectors/obs` (package `obs`: shared structlog setup and redaction, reused by later plans)

Data is generated in memory at start-up by deterministic code anchored to `SIM_NOW`. There are
no files and no database. Contract evidence comes from newman runs against a live simulator,
checked by a report script.

**Tech Stack:**

- Python 3.12, uv 0.11
- fastapi 0.165.1, uvicorn 0.55, pydantic 2.14, pydantic-settings 2.16, structlog 26.1
- pytest 9.2, pytest-cov 7.1, httpx 0.29, ruff 0.17, mypy 2.4
- newman 6.2.3 (via npx), GitHub Actions

**Spec:** `docs/superpowers/specs/2026-12-04-alarm-investigation-copilot-design.md` (§3, §4,
§10, §13). Requirements: SIM-01..07, TEST-06, TEST-07 (partial), OBS-01/02 (partial),
PKG-03/05 (partial), DOC-05.

## Global Constraints

- Python `>=3.12,<3.13`. Every package is typed (`py.typed`), and `mypy --strict` passes on `apps/`, `connectors/`.
- `ruff format` + `ruff check` (rules `E,F,I,B,UP,S,ASYNC,RUF`; `S101` allowed in `tests/`).
- **Auth:** `Authorization: Bearer <ALARM_API_TOKEN>` on every endpoint except `GET /health`;
  the default token is `demo-token`.
- **Trace headers:** the literal names `trace_id`, `x-client-id`, `x-metadata-tag`, accepted on
  every request, bound to logs and echoed on every response. A missing `trace_id` gets a
  generated 32-char hex value.
- **Timestamps:** UTC, serialised as `YYYY-MM-DDTHH:MM:SSZ`. Inputs accept `Z` or an offset;
  naive input is treated as UTC.
- **Error envelope** (every non-2xx): `{"error": {"code": str, "message": str, "trace_id": str, "details": object|null}}`.
  Codes: `unauthorized` 401, `not_found` 404, `validation_error` 422, `bad_request` 400,
  `internal_error` 500, `unavailable` 503, `rate_limited` 429.
- **Sites and units:** EastRefinery = Unit 2, Unit 3; NorthPlant = Unit 1, Unit 4; SouthPlant = Unit 5.
- **Severities** `medium|high|critical`; **status** `active|acknowledged|cleared`; **alarm_type** `safety|device|process`.
- Fixed Postman window: `2026-05-01T00:00:00Z` to `2026-07-01T00:00:00Z`. Test `SIM_NOW`: `2026-12-04T08:00:00Z`.
- **Commits:** `feat:` / `test:` / `docs:` / `chore:`, ending with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Never commit** `docs/assignment/`, `CLAUDE.local.md` or `.env`.

## Review Focus

1. **A Postman chain picks an empty id.** If a search or filter returns no rows inside the Postman window, a
   later step sends `alarm_id: ""`. Every chain's lookup must return ≥1 row (Task 4 test
   `test_postman_window_supports_every_chain`).
2. **Asset search ranks the wrong pump.** `query=Boiler Feed Pump 101` must return `BFP-101` first, not
   `BFP-102` (Task 3 test `test_search_exact_name_ranks_first`).
3. **The time range is inverted or naive.** `start_time >= end_time` returns a 422 envelope; a naive
   timestamp is read as UTC (Task 2 tests).
4. **The page is past the end.** It returns `data: []` with correct `pagination`, not an error (Task 5
   test `test_page_past_end_is_empty`).
5. **The data changes from day to day.** The same seed with `SIM_NOW` a day later gives the same
   pattern at the same offsets, so the demo on any date shows the stories (Task 4 test
   `test_rolling_block_is_shift_invariant`).

---

## File map

```
pyproject.toml                      # workspace root, tool config, dev group
.python-version                     # 3.12
.env.example  Makefile  LICENSE
.github/workflows/ci.yml
connectors/obs/pyproject.toml
connectors/obs/obs/__init__.py      # configure_logging(), bind_trace(), REDACT_KEYS
apps/alarm-api-simulator/pyproject.toml
apps/alarm-api-simulator/alarm_api_simulator/
    __init__.py  __main__.py        # python -m alarm_api_simulator
    settings.py                     # Settings (pydantic-settings)
    app.py                          # create_app(settings) -> FastAPI
    timeutil.py                     # UtcDatetime type, to_z(), parse helpers
    errors.py                       # ApiError + exception handlers
    middleware.py                   # TraceMiddleware
    auth.py                         # require_bearer dependency
    faults.py                       # FaultPlan, fault(name) dependency
    models.py                       # request/response Pydantic models
    data/catalog.py                 # ASSETS, Asset
    data/generator.py               # generate_alarms(now, seed)
    data/store.py                   # Alarm, AlarmFilter, AlarmStore
    analytics/summary.py  analytics/trends.py  analytics/correlation.py
    analytics/floods.py  analytics/rationalization.py  analytics/priority.py
    analytics/recommendations.py  analytics/calculations.py  analytics/kpis.py
    routes/health.py  routes/assets.py  routes/alarms.py  routes/analysis.py  routes/platform.py
tests/conftest.py                   # FIXED_NOW, settings, client, auth fixtures
tests/unit/simulator/…              # pure logic tests
tests/integration/simulator/…       # HTTP tests via TestClient
scripts/contract.sh                 # start simulator, run newman x3, check reports
scripts/check_newman_report.py
docs/api-integration.md
```

---

### Task 1: Workspace, tooling, health endpoint, CI skeleton

**Files:**
- Create: `pyproject.toml`, `.python-version`, `.env.example`, `Makefile`, `LICENSE` (MIT, "Karthick Balaje Gopalakrishnan Elango", 2026)
- Create: `connectors/obs/pyproject.toml`, `connectors/obs/obs/__init__.py`, `connectors/obs/obs/py.typed`
- Create: `apps/alarm-api-simulator/pyproject.toml`, `alarm_api_simulator/{__init__,__main__,settings,app}.py`, `routes/health.py`, `py.typed`
- Create: `tests/conftest.py`, `tests/integration/simulator/test_health.py`, `tests/unit/obs/test_redaction.py`
- Create: `.github/workflows/ci.yml` (remove `.github/workflows/.gitkeep`)

**Interfaces:**
- Produces:
  - `obs.configure_logging(service: str, level: str = "INFO") -> None`: structlog JSON to stdout, with a redaction processor.
  - `obs.redact(event_dict: dict) -> dict`: replaces values of keys matching `REDACT_KEYS = ("authorization", "token", "api_key", "secret", "password")` (case-insensitive substring) with `"[REDACTED]"`.
  - `obs.bind_trace(trace_id: str, client_id: str | None, metadata_tag: str | None) -> None` (structlog contextvars).
  - `Settings` fields:

    | Field | Type | Default | Env var |
    |---|---|---|---|
    | `api_token` | `str` | `"demo-token"` | `ALARM_API_TOKEN` |
    | `sim_now` | `datetime \| None` | `None` | `SIM_NOW` |
    | `seed` | `int` | `42` | `SIM_SEED` |
    | `faults` | `str` | `""` | `SIM_FAULTS` |
    | `slow_seconds` | `float` | `15.0` | `SIM_SLOW_SECONDS` |
    | `log_level` | `str` | `"INFO"` | `LOG_LEVEL` |

  - `create_app(settings: Settings | None = None) -> FastAPI`
  - Test fixtures in `tests/conftest.py`: `FIXED_NOW = datetime(2026,12,4,8,0,tzinfo=UTC)`, `settings()`, `client()` (a `TestClient(create_app(Settings(sim_now=FIXED_NOW)))`), `auth()` (`{"Authorization": "Bearer demo-token"}`)

- [ ] **Step 1: Write the root `pyproject.toml`.** Settings:
  - virtual root (`[tool.uv] package = false`), `[tool.uv.workspace] members = ["apps/alarm-api-simulator", "connectors/obs"]`
  - `[dependency-groups] dev` = pytest, pytest-cov, pytest-asyncio, httpx, ruff, mypy, plus both members as workspace sources
  - `[tool.pytest.ini_options]`: `testpaths=["tests"]`, `asyncio_mode="auto"`, markers `live`, `contract`
  - `[tool.ruff]`: `target-version="py312"`, `line-length=100`, plus the lint rules from Global Constraints
  - `[tool.mypy]`: `strict=true`, `plugins=["pydantic.mypy"]`

  Member pyprojects use hatchling.
- [ ] **Step 2: Write the failing tests.**

```python
# tests/integration/simulator/test_health.py
def test_health_needs_no_auth(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "alarm-api-simulator"}

# tests/unit/obs/test_redaction.py
from obs import redact
def test_redacts_secret_keys_case_insensitive():
    out = redact({"Authorization": "Bearer x", "api_key": "k", "trace_id": "t"})
    assert out == {"Authorization": "[REDACTED]", "api_key": "[REDACTED]", "trace_id": "t"}
```

- [ ] **Step 3:** Run `uv sync && uv run pytest -q`. Expected: FAIL (import errors).
- [ ] **Step 4:** Implement `obs`, `Settings`, `create_app` and `routes/health.py`. `__main__` runs
  `uvicorn.run(create_app(), host="0.0.0.0", port=8000)`.
- [ ] **Step 5:** Run `uv run pytest -q && uv run ruff format --check . && uv run ruff check . && uv run mypy apps connectors`. Expected: all pass.
- [ ] **Step 6: Write `.env.example`.** Every simulator variable with a one-line comment:
  `ALARM_API_TOKEN=demo-token`, `SIM_NOW=` (empty = real clock), `SIM_SEED=42`, `SIM_FAULTS=`
  (e.g. `correlation:500,alarms:slow`), `SIM_SLOW_SECONDS=15`, `LOG_LEVEL=INFO`.
- [ ] **Step 7: Write the `Makefile`.** Targets: `setup` (`uv sync`), `lint` (format check + ruff + mypy), `test` (`uv run pytest --cov=apps --cov=connectors --cov-report=term --cov-report=xml`), `sim` (`uv run python -m alarm_api_simulator`), `contract` (`bash scripts/contract.sh`; created in Task 9).
- [ ] **Step 8: Write `ci.yml`.** On push and PR to `main`, two jobs on `ubuntu-latest`, both
  using `astral-sh/setup-uv` with Python 3.12 and running `uv sync --frozen`:
  - `lint`: runs `make lint`.
  - `test`: runs `make test`, then uploads `coverage.xml` as an artifact.
- [ ] **Step 9: Commit.** `chore: set up uv workspace, tooling, health endpoint and CI`

---

### Task 2: Auth, trace headers, error envelope, fault injection

**Files:**
- Create: `timeutil.py`, `errors.py`, `middleware.py`, `auth.py`, `faults.py`
- Modify: `app.py` (register the middleware and handlers). Add `debug_routes: bool = False` to `Settings`. When it is true, also register `GET /_probe` with `Depends(require_bearer)` and `Depends(fault("probe"))`. This task's tests use it, because the real routes come later.
- Test: `tests/unit/simulator/test_faults.py`, `tests/unit/simulator/test_timeutil.py`, `tests/integration/simulator/test_cross_cutting.py`

**Interfaces:**
- Produces:
  - `UtcDatetime`: an `Annotated[datetime, ...]` Pydantic type. It parses ISO 8601 and makes naive values UTC.
  - `to_z(dt: datetime) -> str` (`"2026-05-01T00:00:00Z"`).
  - `TimeRange(BaseModel)` with `start_time: UtcDatetime`, `end_time: UtcDatetime`. Its validator raises when `start_time >= end_time`.
  - `ApiError(status: int, code: str, message: str, details: dict | None = None)`, an exception. The handlers render the envelope using the request's `trace_id`. `RequestValidationError` becomes 422 `validation_error` with `details={"errors": [...]}`.
  - `require_bearer`, a FastAPI dependency. It raises `ApiError(401, "unauthorized", "Missing or invalid bearer token")`.
  - `FaultPlan.parse(spec: str) -> FaultPlan`. Valid actions are `429|500|502|503|slow`; an unknown action raises `ValueError` at start-up.
  - `fault(name: str) -> Callable` dependency. For `slow` it awaits `asyncio.sleep(settings.slow_seconds)`. Otherwise it raises `ApiError(code_for_status, ...)` with message `"Injected fault for '<name>'"`.
  - Route fault names (used in later tasks): `assets_search, asset_metadata, alarms, alarm, summary, trends, correlation, flood, rationalization, priority, recommendations, calc_generate, calc_execute, kpis`.
  - `request.state.trace_id`, set by `TraceMiddleware`.

- [ ] **Step 1: Write the failing tests** (names and assertions):

```python
# test_cross_cutting.py (client built with debug_routes=True)
def test_missing_token_gives_401_envelope(client_dbg):
    r = client_dbg.get("/_probe", headers={"trace_id": "t-1"})
    assert r.status_code == 401
    assert r.json()["error"] == {"code": "unauthorized", "message": "Missing or invalid bearer token",
                                 "trace_id": "t-1", "details": None}
def test_trace_headers_echoed(client_dbg, auth):
    h = {**auth, "trace_id": "t-2", "x-client-id": "c", "x-metadata-tag": "m"}
    r = client_dbg.get("/_probe", headers=h)
    assert (r.headers["trace_id"], r.headers["x-client-id"], r.headers["x-metadata-tag"]) == ("t-2", "c", "m")
def test_trace_id_generated_when_missing(client_dbg, auth):
    assert re.fullmatch(r"[0-9a-f]{32}", client_dbg.get("/_probe", headers=auth).headers["trace_id"])
def test_injected_500_uses_envelope(client_dbg_faults, auth):   # faults="probe:500"
    r = client_dbg_faults.get("/_probe", headers=auth)
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error"

# test_timeutil.py
def test_naive_is_utc(): assert TimeRange(start_time="2026-05-01T00:00:00", end_time="2026-05-02T00:00:00Z").start_time.tzinfo is not None
def test_inverted_range_rejected(): with pytest.raises(ValidationError): TimeRange(start_time="2026-05-02T00:00:00Z", end_time="2026-05-01T00:00:00Z")

# test_faults.py
def test_parse(): assert FaultPlan.parse("correlation:500, alarms:slow").action_for("alarms") == "slow"
def test_unknown_action_rejected(): with pytest.raises(ValueError): FaultPlan.parse("alarms:418")
```

- [ ] **Step 2:** Run `uv run pytest tests -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** `TraceMiddleware` is a pure ASGI middleware (not `BaseHTTPMiddleware`), so
  streaming and exceptions keep the headers. It also logs one line per request: `method, path,
  status, duration_ms, trace_id, client_id, metadata_tag`.
- [ ] **Step 4:** Run the tests, ruff and mypy. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add bearer auth, trace headers, error envelope and fault injection to simulator`

---

### Task 3: Asset catalog and asset endpoints

**Files:**
- Create: `data/catalog.py`, `routes/assets.py`. Add `AssetSearchResult`, `AssetSearchResponse`, `AssetMetadata` to `models.py`.
- Test: `tests/unit/simulator/test_catalog.py`, `tests/integration/simulator/test_assets.py`

**Interfaces:**
- Produces:
  - `Asset`, a frozen dataclass: `asset_id, name, asset_type, site, unit, manufacturer, model, install_date: date, criticality: Literal["high","medium","low"], operating_limits: dict[str, float], related: tuple[tuple[str, str], ...]` (asset_id, relation), `maintenance: tuple[tuple[date, str, str], ...]` (date, work_order, description).
  - `ASSETS: dict[str, Asset]` (keyed by id) and `search_assets(query: str, unit: str | None, site: str | None, limit: int) -> list[tuple[Asset, float]]`.
  - `GET /assets/search?query=&limit=10&unit=&site=` (limit 1..50), returning `{"results": [{asset_id, name, asset_type, site, unit, criticality, match_score}]}`.
  - `GET /assets/{asset_id}/metadata` returns `{asset_id, name, asset_type, site, unit, manufacturer, model, install_date, criticality, operating_limits, related_assets: [{asset_id, name, relation}], maintenance_history: [{date, work_order, description}]}`. An unknown id returns 404 `not_found`.

**Catalog** (exact ids, names and placement; manufacturer, model and limits are free text):

| asset_id | name | type | site / unit | criticality | related (relation) |
|---|---|---|---|---|---|
| BFP-101 | Boiler Feed Pump 101 | boiler_feed_pump | EastRefinery / Unit 2 | high | DA-101 (suction source), BLR-201 (feeds), BFP-102 (standby pair) |
| BFP-102 | Boiler Feed Pump 102 | boiler_feed_pump | EastRefinery / Unit 2 | high | DA-101, BLR-201, BFP-101 |
| DA-101 | Deaerator 101 | deaerator | EastRefinery / Unit 2 | high | BFP-101 (supplies), BFP-102 (supplies) |
| BLR-201 | Boiler 201 | boiler | EastRefinery / Unit 2 | high | BFP-101, BFP-102 (fed by) |
| HX-301 | Heat Exchanger 301 | heat_exchanger | EastRefinery / Unit 3 | medium | P-301 (fed by) |
| P-301 | Process Pump 301 | centrifugal_pump | EastRefinery / Unit 3 | medium | HX-301 |
| C-201 / C-202 / C-203 | Compressor 201 / 202 / 203 | compressor | NorthPlant / Unit 1 | high | each other (parallel train) |
| CT-401 | Cooling Tower Fan 401 | cooling_fan | NorthPlant / Unit 4 | low | TK-401 |
| TK-401 | Storage Tank 401 | tank | NorthPlant / Unit 4 | medium | CT-401 |
| M-501 | Motor 501 | electric_motor | SouthPlant / Unit 5 | high | P-501 (drives), MCC-501 (power supply), FAN-501 (cooling) |
| M-502 | Motor 502 | electric_motor | SouthPlant / Unit 5 | medium | P-501 |
| P-501 | Pump 501 | centrifugal_pump | SouthPlant / Unit 5 | high | M-501 (driven by) |
| MCC-501 | MCC Breaker 501 | breaker | SouthPlant / Unit 5 | high | M-501 |
| FAN-501 | Cooling Fan 501 | cooling_fan | SouthPlant / Unit 5 | medium | M-501 |

BFP-101 maintenance includes `"Suction strainer cleaned"`, dated about 160 days before `FIXED_NOW`
(it supports the fouling story), and `"Bearing inspection"`.

**Search scoring:** match case-insensitively on `name` and `asset_id`.

| Match | Score |
|---|---|
| Exact name or id | 1.0 |
| Name starts with the query | 0.9 |
| Every query token is a token of the name (token equality, so `101` ≠ `1010`) | 0.8 |
| Every query token is a substring of the name or `asset_type` | 0.6 |
| Otherwise | excluded |

Sort by score descending, then `asset_id`. `unit` and `site` filter exactly.

- [ ] **Step 1: Write the failing tests.**

```python
def test_search_exact_name_ranks_first(client, auth):
    r = client.get("/assets/search", params={"query": "Boiler Feed Pump 101", "limit": 10}, headers=auth)
    assert r.json()["results"][0]["asset_id"] == "BFP-101"
def test_search_compressor_returns_three(client, auth):
    ids = [a["asset_id"] for a in client.get("/assets/search", params={"query": "compressor", "limit": 5}, headers=auth).json()["results"]]
    assert ids == ["C-201", "C-202", "C-203"]
def test_search_motor_unit5(client, auth):
    ids = [a["asset_id"] for a in client.get("/assets/search", params={"query": "motor", "unit": "Unit 5"}, headers=auth).json()["results"]]
    assert ids == ["M-501", "M-502"]
def test_search_no_match_is_empty_list(client, auth): ...   # results == []
def test_metadata_has_related_assets(client, auth):
    rel = client.get("/assets/BFP-101/metadata", headers=auth).json()["related_assets"]
    assert {"asset_id": "DA-101", "name": "Deaerator 101", "relation": "suction source"} in rel
def test_metadata_unknown_is_404(client, auth): ...          # error.code == "not_found"
def test_every_related_id_exists(): assert all(r in ASSETS for a in ASSETS.values() for r, _ in a.related)
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the catalog, `search_assets` and the routes (with `fault("assets_search")` and `fault("asset_metadata")`).
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add asset catalog, search and metadata endpoints`

---

### Task 4: Seeded alarm generator and store

**Files:**
- Create: `data/generator.py`, `data/store.py`
- Test: `tests/unit/simulator/test_generator.py`, `tests/unit/simulator/test_store.py`

**Interfaces:**
- Produces:
  - `Alarm`, a frozen dataclass: `alarm_id, asset_id, alarm_name, alarm_type, severity, status, start_time, end_time: datetime | None, ack_time: datetime | None, value: float, limit: float, unit_of_measure: str, site, unit, description: str, setpoint: float`.
  - `POSTMAN_START = datetime(2026,5,1,tzinfo=UTC)` and `POSTMAN_END = datetime(2026,7,1,tzinfo=UTC)`.
  - `generate_alarms(now: datetime, seed: int = 42) -> list[Alarm]`.
    - It builds the **rolling block** over `[now-120d, now]` and the **Postman block** over `[POSTMAN_START, POSTMAN_END]` from the same story functions, each given `(block_end: datetime, rng: random.Random)`.
    - Events are placed as `block_end - offset`.
    - Ids are `ALM-{n:06d}`, assigned in ascending `start_time` order across both blocks.
    - Status `active` occurs only in the rolling block. Postman-block alarms are `cleared` or
      `acknowledged`. CHAIN-05 and CHAIN-09 filter `status=active` with no time window, so they
      match rolling-block alarms. That is intended.
  - `AlarmFilter`, a dataclass: `asset_ids: Sequence[str] | None, site, unit, severity: Sequence[str] | None, status, alarm_types: Sequence[str] | None, start: datetime | None, end: datetime | None`. The window is half-open, `start <= start_time < end`.
  - `AlarmStore(alarms: list[Alarm], assets: dict[str, Asset])` with `query(f: AlarmFilter) -> list[Alarm]`, `get(alarm_id: str) -> Alarm | None` and `related_alarm_ids(alarm: Alarm, window_minutes: int = 15) -> list[str]` (same or related assets, ±window).
  - `app.state.store` is created in `create_app` from `settings.sim_now or datetime.now(UTC)`.

**Stories.** Counts are per block, offsets measured back from `block_end`. Add background noise
of medium-severity alarms on every asset, about one every two days per asset.

| Story | Content |
|---|---|
| BFP-101 recurring (acceptance) | Over the last 90 days: 21 `Discharge Pressure Low` (high, process), 14 `Bearing Temperature High` (high, device), 12 `Vibration High` (high, device), 6 `Discharge Pressure Low` escalations (critical). ≥80% of `Discharge Pressure Low` are preceded 5–15 min earlier by `Suction Strainer DP High` (medium, device) on BFP-101; ≥50% coincide (±15 min) with `Level Low` (high, process) on DA-101. 3 `Discharge Pressure Low` fall within the last 24 h. The latest is `active` (rolling block) |
| BFP-102 active critical | Two `active` critical alarms in the last 2 h: `Motor Current High` (device) and `Discharge Pressure Low` (process). `Motor Current High` is the EastRefinery top priority |
| Compressors | C-201/202/203: 8 each of `Discharge Pressure High` (high, process), each with `Anti-Surge Valve Position Deviation` (medium, device) on the same compressor 2–10 min earlier. One active on C-202 |
| Motor trip | M-501 `Motor Trip` (critical, safety) `active` 40 min ago. Within the 10 min before: P-501 `Low Flow` (high), MCC-501 `Breaker Trip` (critical, safety), FAN-501 `Cooling Fan Failure` (high, device). Two earlier trips 30 and 60 days back, with the same precursors |
| Unit 2 flood | One window of 14 alarms within 8 min on Unit 2 assets, about 20 days back |
| Chattering / stale | CT-401 `Fan Vibration High` (medium) 12 times in one day, each lasting < 60 s. TK-401 `Level High` (medium) `active` for 300 min (rolling block; it is `acknowledged` in the Postman block, lasting 300 min) |
| Unit 3 critical density | HX-301 `Outlet Temperature High` (critical) 5 times |

- [ ] **Step 1: Write the failing tests.**

```python
ALARMS = generate_alarms(FIXED_NOW)
def last(days): return [a for a in ALARMS if FIXED_NOW - timedelta(days=days) <= a.start_time < FIXED_NOW]
def test_deterministic(): assert generate_alarms(FIXED_NOW) == ALARMS
def test_rolling_block_is_shift_invariant():
    later = generate_alarms(FIXED_NOW + timedelta(days=1))
    sig = lambda xs, now: sorted((a.asset_id, a.alarm_name, now - a.start_time) for a in xs if now - a.start_time < timedelta(days=120))
    assert sig(ALARMS, FIXED_NOW) == sig(later, FIXED_NOW + timedelta(days=1))
def test_bfp101_recurring_story():
    hi = [a for a in last(90) if a.asset_id == "BFP-101" and a.severity in ("high", "critical")]
    assert len(hi) >= 40
    dpl = [a for a in hi if a.alarm_name == "Discharge Pressure Low"]
    assert Counter(a.alarm_name for a in hi).most_common(1)[0][0] == "Discharge Pressure Low"
    assert sum(a.start_time > FIXED_NOW - timedelta(hours=24) for a in dpl) >= 3
    assert precursor_ratio(dpl, "BFP-101", "Suction Strainer DP High", 5, 15) >= 0.8
def test_bfp102_two_active_critical(): ...
def test_motor_trip_has_precursors_on_related_assets(): ...
def test_postman_window_supports_every_chain():
    pm = [a for a in ALARMS if POSTMAN_START <= a.start_time < POSTMAN_END]
    for asset in ("BFP-101", "C-201", "M-501"): assert any(a.asset_id == asset for a in pm)
    for unit in ("Unit 1", "Unit 2", "Unit 3", "Unit 4", "Unit 5"): assert any(a.unit == unit for a in pm)
    assert any(a.site == "SouthPlant" for a in pm)
    assert any(a.status == "active" and a.site == "EastRefinery" for a in ALARMS)
    assert any(a.status == "active" and a.asset_id == "BFP-102" for a in ALARMS)
def test_store_filter_half_open_window(): ...
def test_related_alarm_ids_includes_deaerator(): ...
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the generator, one function per story (`_story_bfp101`, …, `_noise`), and the store. Wire `app.state.store` in `create_app`.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add deterministic seeded alarm stories and alarm store`

---

### Task 5: `GET /alarms` and `GET /alarms/{alarm_id}`

**Files:**
- Create: `routes/alarms.py`. Add `AlarmOut`, `AlarmDetail`, `Pagination`, `AlarmPage` to `models.py`.
- Test: `tests/integration/simulator/test_alarms.py`

**Interfaces:**
- Produces:
  - `GET /alarms` query parameters:

    | Parameter | Accepts |
    |---|---|
    | `asset_id` | optional |
    | `site` | optional |
    | `unit` | optional |
    | `severity` | optional, comma list |
    | `status` | optional |
    | `alarm_type` | optional, comma list |
    | `start_time`, `end_time` | optional, `UtcDatetime` |
    | `page` | ≥1, default 1 |
    | `page_size` | 1..200, default 50 |
    | `sort_by` | `start_time` \| `severity` \| `priority`, default `start_time` |
    | `sort_order` | `asc` \| `desc`, default `desc` |

    It returns `{"data": [AlarmOut], "pagination": {"page", "page_size", "total_items", "total_pages"}}`. `AlarmOut` carries every `Alarm` field except `description` and `setpoint`, plus `priority: int` (1–4, from Task 7's `score_priority`). Until Task 7 exists, use a severity-only stub: critical=1, high=2, medium=3.
  - `GET /alarms/{alarm_id}` returns `AlarmOut` plus `description`, `setpoint` and `related_alarm_ids`; an unknown id returns 404.

- [ ] **Step 1: Write the failing tests.**

```python
def test_postman_get_alarms_shape(client, auth):
    r = client.get("/alarms", params={"asset_id": "BFP-101", "page": 1, "page_size": 50, "sort_by": "start_time", "sort_order": "desc"}, headers=auth)
    body = r.json(); assert r.status_code == 200 and body["data"][0]["alarm_id"].startswith("ALM-")
    assert body["pagination"]["page"] == 1 and body["pagination"]["total_items"] >= 50
    times = [a["start_time"] for a in body["data"]]; assert times == sorted(times, reverse=True)
def test_filters_site_status(client, auth): ...           # site=EastRefinery&status=active → all match, ≥3 rows
def test_severity_comma_list(client, auth): ...
def test_unit_and_window_filter(client, auth): ...        # CHAIN-02 shape, page_size=200
def test_page_past_end_is_empty(client, auth):
    body = client.get("/alarms", params={"asset_id": "BFP-101", "page": 999}, headers=auth).json()
    assert body["data"] == [] and body["pagination"]["page"] == 999 and body["pagination"]["total_items"] > 0
def test_page_size_over_200_is_422(client, auth): ...
def test_alarm_detail_and_404(client, auth): ...
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the routes (with `fault("alarms")` and `fault("alarm")`).
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add alarm list and detail endpoints with filters, sort and pagination`

---

### Task 6: Summary, trends, correlation

**Files:**
- Create: `analytics/summary.py`, `analytics/trends.py`, `analytics/correlation.py`, `routes/analysis.py` (the first three endpoints). Add request and response models.
- Test: `tests/unit/simulator/test_summary.py`, `test_trends.py`, `test_correlation.py`, `tests/integration/simulator/test_analysis_endpoints.py`

**Interfaces:**
- **Shared request fields:** `time_range: TimeRange` (required). Optional: `asset_ids`, `site`, `unit`, `severity: list`, `alarm_types: list`. All of these become an `AlarmFilter`.
- **`POST /alarms/summary`**
  - Request: the shared fields plus `group_by: list[Literal["asset_id","asset_name","alarm_name","severity","alarm_type","site","unit"]]` (default `[]`) and `kpis: list[Literal["alarm_count","recurring_rate","avg_ack_delay","critical_count","suppression_candidate_rate"]]` (default `["alarm_count"]`).
  - Response: `{time_range, group_by, groups: [{key: {field: value}, kpis: {name: number}}], totals: {name: number}}`. Groups are sorted by `alarm_count` descending when it is requested.
  - `summarize(alarms, assets, group_by, kpis) -> SummaryResult`. KPI definitions:

    | KPI | Definition |
    |---|---|
    | `alarm_count` | count |
    | `recurring_rate` | share of alarms whose same asset and name also occurred in the previous 24 h (0–1, 3 decimals) |
    | `avg_ack_delay` | mean seconds from start to ack over acked alarms (null if none) |
    | `critical_count` | count of critical |
    | `suppression_candidate_rate` | share with duration < 60 s |

- **`POST /alarms/trends`**
  - Request: the shared fields plus `bucket: "daily"|"hourly"` and `metrics: list[Literal["alarm_count","avg_ack_delay"]]`.
  - Response: `{bucket, series: [{metric, points: [{t: "…Z", value: number|null}]}]}`. Every bucket in the range appears; empty buckets have count 0 and ack null.
- **`POST /alarms/correlation`**
  - Request: `asset_ids` (required, ≥1), `time_range`, `correlation_method: "cooccurrence"`, `lag_window_minutes: int = 15` (1..120), `severity_threshold: "medium"|"high"|"critical" = "medium"`, `min_support: int = 1`.
  - Response: `{method, lag_window_minutes, pairs: [{alarm_a: {asset_id, alarm_name}, alarm_b: {asset_id, alarm_name}, support, confidence, lift, median_lag_minutes}]}`, top 20 by support.
  - **Algorithm:**
    - Anchors are alarms on the requested assets at or above the threshold. Candidates are alarms on the requested assets **and their related assets**, at any severity.
    - For each anchor-name / candidate (asset, name) pair: `support` = number of anchors with a candidate within ±lag; `confidence = support / anchor_count`; `lift = confidence / (cand_count * 2 * lag / window_minutes)`, rounded to 2 dp; `median_lag_minutes` = median of `candidate.start - anchor.start` (negative means the candidate came first).
    - Same-name, same-asset pairs are excluded.
  - `correlate(anchors, candidates, lag, window_minutes, min_support) -> list[Pair]`.
- All three are wrapped with `fault("summary")`, `fault("trends")`, `fault("correlation")`.

- [ ] **Step 1: Write the failing tests.**

```python
def test_bfp101_correlation_finds_strainer_and_deaerator(client, auth):
    body = {"asset_ids": ["BFP-101"], "time_range": {"start_time": iso(FIXED_NOW - timedelta(days=90)), "end_time": iso(FIXED_NOW)},
            "correlation_method": "cooccurrence", "lag_window_minutes": 15, "severity_threshold": "high", "min_support": 3}
    pairs = client.post("/alarms/correlation", json=body, headers=auth).json()["pairs"]
    b = {(p["alarm_a"]["alarm_name"], p["alarm_b"]["asset_id"], p["alarm_b"]["alarm_name"]) for p in pairs}
    assert ("Discharge Pressure Low", "BFP-101", "Suction Strainer DP High") in b
    assert ("Discharge Pressure Low", "DA-101", "Level Low") in b
    strainer = next(p for p in pairs if p["alarm_b"]["alarm_name"] == "Suction Strainer DP High")
    assert strainer["median_lag_minutes"] < 0 and strainer["confidence"] >= 0.8
def test_summary_group_by_alarm_name_kpis(client, auth):   # Postman body #5 over 90 days
    g = client.post("/alarms/summary", json=..., headers=auth).json()["groups"]
    assert g[0]["key"] == {"alarm_name": "Discharge Pressure Low"} and set(g[0]["kpis"]) == {"alarm_count", "recurring_rate", "avg_ack_delay"}
def test_summary_no_group_returns_single_total(client, auth): ...
def test_summary_unknown_kpi_is_422(client, auth): ...
def test_trends_daily_has_every_bucket(): ...               # 7-day range → 7 points each metric
def test_correlation_requires_asset_ids(client, auth): ...  # 422
# unit tests: recurring_rate on a hand-built list; lift formula on a hand-built pair
```

- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the three analytics modules and routes.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add alarm summary, trends and correlation endpoints`

---

### Task 7: Floods, rationalization, priority score, operator recommendations

**Files:**
- Create: `analytics/floods.py`, `analytics/rationalization.py`, `analytics/priority.py`, `analytics/recommendations.py`. Extend `routes/analysis.py`. Replace Task 5's priority stub with `score_priority`.
- Test: unit tests per module, plus `tests/integration/simulator/test_analysis_endpoints.py` (extended)

**Interfaces:**
- **`POST /alarms/flood-analysis`**
  - Request: `time_range`, `unit?`, `site?`, `threshold_count: int = 10`, `rolling_window_minutes: int = 10`.
  - Response: `{unit, site, threshold_count, rolling_window_minutes, flood_windows: [{start: "…Z", end: "…Z", alarm_count, top_alarms: [{alarm_name, count}]}]}`. Windows are where ≥threshold alarms start within the rolling window; overlapping windows are merged; `top_alarms` holds the top 3.
- **`POST /alarms/rationalization-candidates`**
  - Request: `time_range`, `asset_ids?`, `site?`, `unit?`, `recurrence_threshold: int = 5`, `stale_minutes_threshold: int | None = None`.
  - Response: `{candidates: [{alarm_name, asset_id, reason: "chattering"|"stale", recurrence, stale_minutes}]}`.
    - **chattering:** same asset and name with count ≥ threshold in the range.
    - **stale:** active, or acknowledged-and-still-open, for longer than the stale threshold, measured to the earlier of `now` and `range end`.
- **`POST /alarms/priority-score`**
  - Request: `{alarm_id}`. Unknown id → 404.
  - Response: `{alarm_id, score: int 0..100, priority: "P1".."P4", factors: [{name, weight, value}]}`.
  - `score_priority(alarm, asset, recent_count_24h) -> (score, priority_int, factors)`. Factors (exact names and weights):

    | Factor | Weight | Value |
    |---|---|---|
    | `severity` | 0.4 | critical 1.0, high 0.7, medium 0.4 |
    | `asset_criticality` | 0.3 | high 1.0, medium 0.6, low 0.3 |
    | `active` | 0.2 | 1.0 if active, else 0 |
    | `recurrence_24h` | 0.1 | min(count/5, 1) |

    `score = round(100 * Σ weight*value)`. P1 ≥ 75, P2 ≥ 50, P3 ≥ 25, otherwise P4; `priority_int` 1..4 feeds `AlarmOut.priority`.
- **`POST /recommendations/operator-actions`**
  - Request: `{alarm_id, include_related: bool = false, include_asset_context: bool = false, include_historical_pattern: bool = false}`.
  - Response: `{alarm_id, alarm_name, asset_id, actions: [{step: int, action, rationale, source: "alarm_response_rules"}], related_context: {...}|null, asset_context: {...}|null, historical_pattern: {occurrences_30d, last_occurrence, recurring: bool}|null}`.
  - Rules are keyed by `alarm_name`. **The conflict text is exact:** `Discharge Pressure Low` → (1) "Acknowledge the alarm", (2) "Monitor discharge pressure trend for 30 minutes", (3) "Notify the shift supervisor if pressure stays below the low limit". It deliberately never mentions the strainer (FLOW-05).
  - Rules also exist for `Motor Current High`, `Discharge Pressure High`, `Motor Trip`, `Bearing Temperature High`, `Level High`. Any other name gets a generic 2-step fallback.

- [ ] **Step 1: Write the failing tests.**
  - `test_unit2_flood_window_found` (Postman body over the rolling block range): ≥1 window with `alarm_count >= 10`.
  - `test_chattering_ct401` (`recurrence_threshold=8`, unit "Unit 4"): CT-401 `Fan Vibration High` appears as chattering.
  - `test_stale_tk401`: TK-401 `Level High` appears as stale with `stale_minutes >= 180`.
  - `test_eastrefinery_top_priority_is_bfp102_motor_current`: of the EastRefinery active alarms, the max score belongs to BFP-102 `Motor Current High` with `priority == "P1"`.
  - `test_priority_factor_names_and_weights`.
  - `test_bfp101_recommendations_omit_strainer`: no action text contains "strainer".
  - `test_recommendation_includes_optional_blocks_only_when_asked`.
  - `test_unknown_alarm_404` for priority and recommendations.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement (with `fault("flood")`, `fault("rationalization")`, `fault("priority")`, `fault("recommendations")`).
- [ ] **Step 4:** Run them. Expected: PASS. Rerun Task 5's tests, since `priority` now comes from `score_priority`.
- [ ] **Step 5: Commit.** `feat: add flood, rationalization, priority score and operator recommendation endpoints`

---

### Task 8: Calculation code and KPI definitions

**Files:**
- Create: `analytics/calculations.py`, `analytics/kpis.py`, `routes/platform.py`
- Test: `tests/unit/simulator/test_calculations.py`, `tests/integration/simulator/test_platform.py`

**Interfaces:**
- **`POST /calculation-code/generate`**
  - Request: `{calculation_type: "alarm_flood_index"|"critical_alarm_density"|"operator_response_efficiency"|"nuisance_alarm_score", filters: {start_time, end_time, unit?, site?}}`.
  - Response: `{calculation_id, calculation_type, language: "python", code: str, filters}`.
  - `calculation_id = "calc-" + sha256(type + canonical filters JSON)[:12]`. `code` is a read-only template string showing the formula. It is **never executed**. Generated entries are kept in `app.state.calculations`.
- **`POST /calculation-code/execute`**
  - Request: `{calculation_id, filters}`. An unknown id gives 404 `not_found`.
  - Response: `{calculation_id, calculation_type, result: {value: float, unit: str, details: object}, computed_at: "…Z"}`.
  - It runs the **built-in** Python function for the type over the filters in the request (or the stored ones if omitted):

    | Type | Result |
    |---|---|
    | flood index | share of 10-minute windows with ≥10 alarms |
    | critical density | critical alarms per asset per day |
    | response efficiency | share of alarms acked within 5 min |
    | nuisance score | share of chattering plus short-duration alarms |

- **`GET /analytics/kpi-definitions`** returns `{kpis: [{name, definition, formula, unit}]}`, one entry for each of the 5 KPIs in Task 6.
- Faults: `calc_generate`, `calc_execute`, `kpis`.

- [ ] **Step 1: Write the failing tests.**
  - `test_generate_is_deterministic_and_execute_roundtrips` (type `critical_alarm_density`, unit "Unit 3"; HX-301 makes value > 0).
  - `test_execute_unknown_id_404`.
  - `test_code_is_never_executed`: monkeypatch `builtins.exec` and `builtins.eval` to raise, then call execute; it still succeeds.
  - `test_kpi_definitions_lists_five`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit.** `feat: add calculation code and KPI definition endpoints`

---

### Task 9: Postman contract test, CI job, API integration doc

**Files:**
- Create: `scripts/contract.sh`, `scripts/check_newman_report.py`, `tests/unit/test_check_newman_report.py`, `docs/api-integration.md`
- Modify: `.github/workflows/ci.yml` (add the `contract` job), `docs/requirements.md` (SIM-01..07 → done, with evidence; TEST-06 → doing; DOC-05 → doing), `docs/handbook/index.html` (mirror the statuses, set `PHASE`, add a log line, then republish artifact `63d92a94-53a8-4cb8-aa49-07e30df80833`)

**Interfaces:**
- **`check_newman_report.py`**: `check(report: dict) -> list[str]` returns failure messages. A report is a newman JSON reporter export.
  - **Fails on:** any `run.failures`; any execution whose `response.code >= 400`; any execution with `requestError`.
  - **Exit codes:** CLI `python scripts/check_newman_report.py <report.json>...` exits 0 when every report is clean, 1 otherwise, printing `<collection> :: <request name> :: <reason>` per failure.
- **`contract.sh`:**
  1. Starts `uv run python -m alarm_api_simulator` in the background, logging to `var/sim.log`.
  2. Polls `GET /health` for up to 30 s.
  3. For each of the three collections, runs `npx --yes newman@6.2.3 run <file> --reporters cli,json --reporter-json-export var/newman/<stem>.json`.
  4. Runs the checker.
  5. Kills the simulator on exit (`trap`).
  6. Exits non-zero if any newman run or the checker failed.

  `var/` is already gitignored.

- [ ] **Step 1: Write the failing unit tests** for `check` on a hand-built report: clean → `[]`; one 404 execution → one message naming the request; one assertion failure → one message.
- [ ] **Step 2:** Run them. Expected: FAIL. Implement `check_newman_report.py`. Run them. Expected: PASS.
- [ ] **Step 3:** Write `contract.sh` and run `make contract` locally. Expected: three newman runs with 0 failed assertions, and the checker prints `contract OK: 3 reports, N requests, 0 failures`. If any request fails, fix the **simulator**. Never edit the collections.
- [ ] **Step 4:** Add the CI job `contract`: `actions/setup-node@v4` (node 22), setup-uv, `uv sync --frozen`, `make contract`, and upload `var/newman/*.json` as an artifact.
- [ ] **Step 5: Write `docs/api-integration.md`.** It holds:
  - the base URL and auth
  - trace headers
  - the error envelope and code table
  - pagination
  - per endpoint: method, path, parameters or body, response shape, the Postman fields it satisfies, and faults
  - the extra optional filters
  - the sites/units map
  - the seed stories table with the questions they answer (copied from spec §4.3)
  - `SIM_NOW` and `SIM_FAULTS` usage
  - how to run the contract test
- [ ] **Step 6:** Run `make lint && make test && make contract`. Expected: all green.
- [ ] **Step 7:** Update the requirements and handbook statuses, and republish the handbook.
- [ ] **Step 8: Commit and push.** `test: run Postman collections against simulator in CI` and `docs: document Alarm API simulator contract`. Push, then check the CI run is green with `gh run watch`.

---

## Self-review notes

- **Spec coverage** (§4.1–4.5): auth T2, trace T2, pagination T5, extra filters T5 (Postman
  CHAIN-02/05/09 actually send `unit`, `start_time`, `end_time`, `status` and `site`, so they're
  required, not optional extras), errors T2, shapes T3/5/6/7/8, seed stories T4, faults T2,
  newman T9.
- **Spec drift to fix during T9:**
  - §4.3 placed the rationalization story in EastRefinery Unit 2. The Postman bodies target
    NorthPlant Unit 1 and Unit 4, so the plan puts chattering and stale in Unit 4, and the compressors
    in Unit 1 qualify at threshold 6.
  - The §4.2 summary shape is refined to `groups[{key, kpis}]`.

  Update the spec table and `docs/api-integration.md` together.
- **Out of scope here:** MCP server (Plan 2), RAG (Plan 3), backend agent (Plan 4), frontend (Plan 5, after the UI/UX review), Compose and the remaining CI jobs (Plan 6).

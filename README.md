# Alarm Investigation Copilot

![CI](https://github.com/kb2326/alarm-investigation-copilot/actions/workflows/ci.yml/badge.svg)

An operator clicks **Investigate** on an alarm, or asks in plain English. The copilot gathers
evidence from an Alarm Management API through **MCP tools**, finds the matching **operating
procedures** with RAG, and returns one answer in which every cause and action is **cited**,
next to a full **tool trace**.

> **Status:** design approved, build in progress. Commands below marked *(planned)* are
> being built. See [design spec](docs/superpowers/specs/2026-12-04-alarm-investigation-copilot-design.md)
> and [requirements](docs/requirements.md).

## What it does

- **Answers in the ISA-18.2 shape:** what we saw → likely cause → consequence → actions → evidence
- **Plans its own path:** a guided agent chooses tools from schemas discovered at runtime. No question has a hard-coded sequence
- **Checks API advice against the manuals:** compares API recommendations with procedure text and flags conflicts
- **Shows its work:** citations to document sections, plus an expandable trace with raw requests and responses, retries and errors
- **Treats documents as data:** retrieved text is never followed as instructions, and suspicious passages are flagged

## Architecture

[![Request flow: GUI, Chat API, guided agent loop, tool registry, MCP path and RAG path](docs/architecture-diagram.png)](docs/architecture-diagram.svg)

Every request runs through the guided agent. It reaches both data sources through one tool
registry: alarm data through the MCP client and our MCP server (red), and manuals through the
retriever over the hybrid index. The numbers match the request flow in
[`docs/architecture.md`](docs/architecture.md), which also covers the components, trace ids and
degraded paths. The diagram is also available as [SVG](docs/architecture-diagram.svg).

The same flow as a Mermaid chart:

```mermaid
flowchart TB
    U([Operator / engineer]) --> GUI[React GUI]
    GUI <-->|JSON + live SSE trace| API[Chat API · FastAPI]
    API --> AG[Guided agent]
    AG <--> LLM[(Claude API)]
    AG --> CHK[Checker: citations · evidence · conflicts]
    CHK -->|cited answer| API
    AG <--> REG[Tool registry]
    REG -.-> OBS[Structured logs + trace]

    REG <--> MCPC[MCP client]
    MCPC <-->|streamable HTTP| MCPS
    subgraph auth [Bearer-token boundary]
        MCPS[MCP server · alarm-management] <-->|trace headers| SIM[Alarm API simulator]
    end

    REG <--> RET[Retrieval service]
    RET <--> IDX[(Hybrid index · BM25 + vectors)]
    DOCS[/Procedures · manuals · troubleshooting · safety/] --> ING[Ingestion] --> IDX
```

The copilot reaches the Alarm API **only** through the MCP server. MCP and RAG both run inside
the same agent loop, which produces one cited answer.

## Stack

| Layer | Choice |
|---|---|
| GUI | React + TypeScript (Vite) |
| Backend / agent | Python 3.12, FastAPI, Anthropic SDK (`claude-opus-5-5`, replaceable provider) |
| MCP | Official `mcp` Python SDK v2, streamable HTTP |
| RAG | LanceDB (embedded hybrid search, RRF), fastembed `bge-small-en-v1.5` |
| Alarm API | FastAPI simulator matching the supplied Postman collections |
| Quality | pytest, ruff, mypy, Vitest, newman, GitHub Actions, Docker Compose |

## MCP tools

All 12 tools are read-only, typed, and validated on the way in and out.

| Tool | Purpose |
|---|---|
| `search_assets` | Resolve an asset name to an ID |
| `get_asset_metadata` | Asset details and related assets |
| `list_alarms` / `get_alarm` | Alarms by asset, severity, status, site or window; one alarm in detail |
| `summarize_alarms` / `get_alarm_trends` | Counts, recurrence and acknowledgement KPIs over time |
| `correlate_alarms` | Co-occurring alarms, which are candidate contributing factors |
| `analyze_alarm_floods` / `find_rationalization_candidates` | Floods, chattering and stale alarms |
| `score_alarm_priority` | Priority score and the factors behind it |
| `get_operator_recommendations` | The API's recommended operator actions |
| `list_kpi_definitions` | KPI meanings |

Full schemas: [`docs/mcp-tool-catalog.md`](docs/mcp-tool-catalog.md). Run the server on its own: see [`mcp-servers/alarm-management/README.md`](mcp-servers/alarm-management/README.md).

## RAG corpus

There are about 16 synthetic Markdown documents in `rag/documents/`: operating procedures,
maintenance manuals, troubleshooting guides and safety instructions, each with metadata
(type, assets, revision). Ingestion chunks them by heading, embeds the chunks and builds a
hybrid index. Details: [`docs/rag-design.md`](docs/rag-design.md); examples: [`docs/rag-examples.md`](docs/rag-examples.md).

```bash
make ingest      # build or refresh the index (rebuilds only when documents, model or chunker changed)
make retrieval   # retrieval service on :8100 (POST /search, GET /health)
uv run python -m rag.eval   # Recall@5 / MRR on the labelled query set
```

## GUI

The GUI puts the answer first. An operator sees the active alarms on the left and clicks
**Investigate** on one. A progress line shows the plan and the step in progress. Then one cited
answer appears: summary, likely causes, actions by urgency, and any conflict between the API
advice and the procedure. Every cause and action carries citation chips. The tool trace stays out
of the way in a drawer, and opens on demand.

![Answer with citations](docs/evidence/screenshots/gui-answer.png)

- **Citations:** E# chips are tool results, D# chips are document passages. A chip opens the drawer
  at its step, or the Sources tab at that document.
- **Trace drawer:** open it from a chip or the header "Trace (n)" button. Each step shows the
  request, the response and the raw upstream records, with retries and errors. A Tools tab lists
  the tools discovered from the MCP server.
- **States:** loading skeletons, empty states, and error banners with Retry. The layout adapts to
  wide, medium and narrow screens.

![Trace drawer](docs/evidence/screenshots/gui-drawer.png)

Run it with the backend (see below) running on :8080:

```bash
cd apps/frontend && npm install && npm run dev    # http://127.0.0.1:5173
```

`GUI_BACKEND_URL` (default `http://localhost:8080`) sets where the dev server proxies `/api`.
More in [`apps/frontend/README.md`](apps/frontend/README.md).

GUI tests use a scripted backend, so they need no API key and cost no credit:

```bash
cd apps/frontend && npm test       # Vitest unit and component tests
cd apps/frontend && npm run e2e    # Playwright browser tests with axe accessibility checks
```

## Quick start

```bash
cp .env.example .env          # set LLM_API_KEY
docker compose up --build     # simulator, MCP server, retrieval, backend, GUI (or: make up)
open http://localhost:8081    # GUI_PORT in .env changes this; bound to 127.0.0.1 (GUI_BIND)
```

| Service | Port |
|---|---|
| Alarm API simulator | 8000 |
| MCP server | 9000 (`/mcp`) |
| Retrieval | 8100 |
| Backend | 8080 |
| GUI | 8081 (`GUI_PORT`; the only port published to the host, on 127.0.0.1 only. `GUI_BIND=0.0.0.0` exposes it; the GUI has no login) |

## Tests

```bash
make test        # unit, MCP, RAG, orchestration, e2e (scripted fake LLM; no key needed)
                 # pytest 402 tests; the GUI adds Vitest 146 and Playwright 9 (incl. axe), run from apps/frontend
make contract    # Postman collections via newman against the simulator
make test-live   # real Claude on the acceptance scenario + six example questions (costs credit)
make test-live Q=acceptance   # one case only
```

`make test` never calls a paid model: the live evals are excluded and skip without
`LLM_API_KEY`. A live run writes `docs/evidence/live-eval-<date>-<model>.md` with the model, tool path,
tokens and estimated cost per question. Set `LLM_MODEL=claude-sonnet-5-5` for cheaper
development runs.

### Run the services locally (without Docker)

```bash
make sim         # Alarm API simulator   :8000
make mcp         # MCP server            :9000/mcp
make ingest      # build the RAG index (once)
make retrieval   # retrieval service     :8100
make backend     # copilot backend       :8080 (needs LLM_API_KEY for chat)
```

The backend's chat API streams each run as server-sent events (`plan`, `tool_call_started`,
`tool_call_finished`, `retrieval`, `model_turn`, `checker`, `answer`, ...), so the GUI can show
the plan, the tool trace and the cited answer as they happen.

## Sample questions

- *Investigate recurring high-severity alarms for Boiler Feed Pump 101 over the last 90 days,
  identify likely contributing factors, retrieve the relevant operating procedure, and provide
  recommended actions with source evidence.* (acceptance scenario)
- Show active critical alarms for Boiler Feed Pump 102 and recommend immediate actions.
- Why are compressor discharge pressure alarms repeatedly occurring?
- Which alarm has the highest priority in EastRefinery, and why?
- What related assets should be inspected for this motor trip alarm? (from an Investigate click)
- Which operating procedure applies to this alarm? (from an Investigate click)
- Are the API recommendations consistent with the maintenance manual?

## Docs

[Requirements](docs/requirements.md) ·
[Design spec](docs/superpowers/specs/2026-12-04-alarm-investigation-copilot-design.md) ·
[Design decisions](docs/design-decisions.md) · [Research notes](docs/research-notes.md)

## Assumptions and limitations

- The Alarm API is a local simulator with seeded synthetic data. Its response shapes beyond the
  fields Postman checks are our own design.
- The product needs an LLM API key. There is no offline mode.
- Conversations are held in memory, last only for the session and are not evicted (fine for a
  demo; a real deployment would add a store with expiry).
- Answers are checked by deterministic rules (evidence exists, conflicts follow the procedure),
  not by a second model. The rules check structure and citations, not whether the reasoning is
  right; the live eval and a human reviewer cover that.
- The full list will be in `docs/known-limitations.md` *(planned)*.

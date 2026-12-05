# Alarm Investigation Copilot

![CI](https://github.com/kb2326/alarm-investigation-copilot/actions/workflows/ci.yml/badge.svg)

An operator clicks **Investigate** on an alarm, or asks in plain English. The copilot gathers
evidence from an Alarm Management API through **MCP tools**, finds the matching **operating
procedures** with RAG, and returns one answer in which every cause and action is **cited**,
next to a full **tool trace**.

## Demo

https://github.com/user-attachments/assets/054d616a-dbec-49dc-b5bc-4a4745605171

**[▶ Watch the 4-minute demo](https://github.com/kb2326/alarm-investigation-copilot/releases/download/demo-v1/alarm-investigation-copilot-demo.mp4)**: recorded live against the Docker stack with Claude. It shows MCP tool discovery, the Boiler Feed Pump 101 scenario, RAG citations, the raw MCP trace, one-click Investigate, and a degraded run with the MCP server stopped. ([release page](https://github.com/kb2326/alarm-investigation-copilot/releases/tag/demo-v1))

[![Demo poster](docs/evidence/demo-poster.png)](https://github.com/kb2326/alarm-investigation-copilot/releases/download/demo-v1/alarm-investigation-copilot-demo.mp4)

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

## Quick start

Docker (the whole stack):

```bash
cp .env.example .env          # set LLM_API_KEY (needed for chat; the GUI loads without it)
docker compose up --build     # simulator, MCP server, retrieval, backend, GUI (or: make up)
# then open http://localhost:8081
```

First start downloads ~150 MB of embedding models and builds the index (needs internet, up to ~3 min); later starts are fast.

`GUI_PORT` in `.env` changes the port. The GUI is bound to 127.0.0.1 (`GUI_BIND`); it has no login,
so `GUI_BIND=0.0.0.0` exposes it to your network.

| Service | Port |
|---|---|
| Alarm API simulator | 8000 |
| MCP server | 9000 (`/mcp`) |
| Retrieval | 8100 |
| Backend | 8080 |
| GUI | 8081 (`GUI_PORT`; the only port published to the host) |

Local development (without Docker). Run each in its own terminal, after `make setup`:

```bash
make sim         # Alarm API simulator   :8000
make mcp         # MCP server            :9000/mcp
make ingest      # build the RAG index (once)
make retrieval   # retrieval service     :8100
make backend     # copilot backend       :8080 (needs LLM_API_KEY for chat)
make frontend-dev  # GUI dev server      http://127.0.0.1:5173
```

The backend's chat API streams each run as server-sent events (`plan`, `tool_call_started`,
`tool_call_finished`, `retrieval`, `model_turn`, `checker`, `answer`, ...), so the GUI can show
the plan, the tool trace and the cited answer as they happen.

## Configuration

Every setting is an environment variable. [`.env.example`](.env.example) lists all of them with a
comment each. The ones you will touch: `LLM_API_KEY` (required for chat), `LLM_MODEL`
(default `claude-opus-5-5`; `claude-sonnet-5-5` is cheaper), `GUI_PORT` and `GUI_BIND`. Never commit
`.env`; it is gitignored.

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

There are 16 synthetic Markdown documents in `rag/documents/`: operating procedures,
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

With Docker the GUI is at http://localhost:8081. For development, run the backend on :8080 and
then `make frontend-dev`. `GUI_BACKEND_URL` (default `http://localhost:8080`) sets where the dev
server proxies `/api`. More in [`apps/frontend/README.md`](apps/frontend/README.md).

## Tests

```bash
make test        # pytest with coverage (writes coverage.xml); scripted fake LLM, no key needed
make contract    # Postman collections via newman against the simulator
make lint        # ruff format check, ruff check, mypy
cd apps/frontend && npm test       # Vitest unit and component tests
cd apps/frontend && npm run e2e    # Playwright browser tests with axe accessibility checks
make test-live   # real Claude on the acceptance scenario + six example questions (costs credit)
make test-live Q=acceptance   # one case only
```

Counts at the last run: pytest 419 tests (8 live tests are deselected), Vitest 163 tests,
Playwright 9 tests including axe (one screenshot test is skipped unless asked for).

`make test` never calls a paid model: the live evals are excluded and skip without
`LLM_API_KEY`. A live run writes `docs/evidence/live-eval-<date>-<model>.md` with the model, tool path,
tokens and estimated cost per question. The acceptance scenario also runs as an automated
end-to-end test against a scripted model.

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

- [Architecture](docs/architecture.md): components, request flow, trace ids
- [MCP tool catalogue](docs/mcp-tool-catalog.md): all 12 tools with schemas, errors, examples
- [RAG design](docs/rag-design.md) and [examples](docs/rag-examples.md)
- [API integration](docs/api-integration.md): the Alarm API as the simulator serves it
- [Design decisions](docs/design-decisions.md) and [research notes](docs/research-notes.md)
- [Requirements](docs/requirements.md): the locked checklist, with evidence
- [Design spec](docs/superpowers/specs/2026-12-04-alarm-investigation-copilot-design.md)
- [Known limitations](docs/known-limitations.md)

## Known limitations

The Alarm API is a local simulator, conversations live in memory, and answers are checked by
deterministic rules, not a second model. The product needs an LLM API key; there is no offline
mode. The full list is in [`docs/known-limitations.md`](docs/known-limitations.md).

## Sharing checklist (submission guidelines §19)

- [x] Repository is accessible: public on GitHub.
- [x] MCP server runs independently: `make mcp`, or the `mcp-server` Compose service.
- [x] Copilot connects through MCP: the backend has no route to the Alarm API (separate Docker network; `tests/unit/test_packaging.py`).
- [x] Sample documents are present: 16 documents in `rag/documents/`.
- [x] RAG ingestion succeeds: `make ingest`; Compose builds the index at start.
- [x] Citations are visible: evidence chips in the answer card; Sources tab.
- [x] Combined MCP-plus-RAG scenario works: `tests/e2e/test_acceptance.py` and the demo video.
- [x] Setup works from a clean environment: CI `images` job (fresh checkout, `docker compose up --wait`).
- [x] No secrets are committed: gitleaks in CI over the full history.
- [x] Tests pass: CI `test`, `frontend`, `contract` jobs.
- [x] Architecture diagram is included: top of this README and `docs/architecture.md`.
- [x] GitHub Actions status is visible: badge at the top.
- [x] Evaluator access is granted: the repository is public.
- [x] A demo video of up to 10 minutes is uploaded and linked: [demo-v1](https://github.com/kb2326/alarm-investigation-copilot/releases/tag/demo-v1) (4 min).

## License

MIT. See [`LICENSE`](LICENSE).

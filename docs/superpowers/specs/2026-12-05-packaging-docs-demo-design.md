# Plan 6 design: packaging, docs, demo video and submission

Date: 2026-12-05. It covers the open rows in `docs/requirements.md`:
- PKG-01..06, ARCH-01..04, DOC-01..08, SUB-01..07, FLOW-03 (the demo);
- the evidence-only rows TEST-06, TEST-09, TEST-10, SEC-01, SEC-03, SEC-05, SEC-07 and RAG-10.

## 1. Intent

Finish the assignment so an evaluator can do three things:
1. Clone the repo and start everything with one command.
2. Read how it works: the diagram, the request flow, the tools, RAG and the decisions.
3. Watch a short demo that clearly shows every item the brief asks for.

After this, the work moves to interview preparation.

## 2. Goals, non-goals, anti-goals

**Goals**
- `docker compose up --build` starts the simulator, the MCP server, the retrieval service, the backend and the GUI. It has health checks and start order (PKG-01/02/03).
- CI also builds the images, runs a dependency audit and a secret scan, and the README shows a status badge (PKG-05/06, SEC-01/07).
- The architecture diagram the user liked (the request-flow SVG in the handbook) appears in the README and in `docs/architecture.md` (ARCH-02, DOC-02).
- Every doc the brief lists exists and is accurate (DOC-01..08).
- A demo video of **about 4 to 6 minutes**, recorded from the real app with live Claude and captions burned in, is linked in the README (SUB-04/05, FLOW-03).
- A submission email draft (SUB-06) and a ticked sharing checklist (SUB-07).

**Non-goals**
- New product features.
- Kubernetes or cloud deploys.
- A voice-over.
- A 10-minute video. The brief allows up to 10 minutes; shorter and complete is better.

**Anti-goals**
- A demo that looks polished but doesn't show the working system.
- A video that skips a §18 item.
- Docs that describe features that don't exist.
- Any private detail in the repo: interview or submission dates, emails, the API budget.
- Spending API credit without the user's yes.

## 3. Approaches (decided with the user, 2026-12-05)

**Demo video.** These were the options:
- **A, chosen:** Playwright drives the real app and records it. A test-only caption bar is shown inside the page, so captions are burned into the recording. ffmpeg joins an optional intro with the recording into one MP4. It is re-shootable with one command.
- **B, dropped:** a separate `.vtt` subtitle file. GitHub's player ignores those files, so evaluators would most likely see no captions.
- **C, dropped:** captions added afterwards in a video tool. They are hand-timed and brittle to re-shoot.

**Intro.** A short brag-plugin intro (≤ 20 s) is made and kept **only if it looks professional** to the user and builder. Otherwise the video opens on a plain title card: project name, one line on what it does, "recorded live". *(Builder-check call: the brag intro is the last, optional task. The video pipeline is finished and checked with the title card first.)*

**Recording runs.** Recording runs use **live Claude**:
- rehearsal takes run on Sonnet (about $0.10 per take);
- the final take runs once on Opus (about $1.20).

Each take needs the user's yes.

**Docs diagram.** It is extracted from `docs/handbook/index.html`, which already holds the SVG, rather than redrawn.

## 4. Packaging

**Images.**
- **One Python image** (`Dockerfile` at the repo root):
  - Python 3.12-slim with uv;
  - `uv sync --frozen --no-dev`;
  - the workspace copied in.

  Each service runs it with its own command: `python -m alarm_api_simulator`, `python -m alarm_mcp`, `python -m rag.retrieval` and `python -m copilot`.
- **GUI image** (`apps/frontend/Dockerfile`):
  - built with Node 22, then served by nginx;
  - at start, an entrypoint writes `config.js` from `GUI_API_BASE_URL` (spec Plan 5 §9). It defaults to empty, meaning same origin;
  - nginx proxies `/api/` to the backend, so the browser talks to one origin. Streaming needs `proxy_buffering off` for SSE.

**Compose** (`docker-compose.yml`): five services, with config from `.env` (`env_file`).

| Service | Port | Health check | Starts after |
|---|---|---|---|
| simulator | its configured port | its health route | — |
| mcp-server | 9000 | its health route or TCP | simulator healthy |
| retrieval | its configured port | `/health` | — |
| backend | 8080 | `/api/health` | mcp-server and retrieval healthy |
| gui | 8081 (or a similar free port) | nginx | backend healthy |

**Retrieval index.** The retrieval container builds the index at start if `RAG_INDEX_DIR` is empty (`python -m rag.ingestion`), then serves. Two named volumes hold the index and the embedding-model cache, so restarts are fast. The first start needs internet to download the embedding models. This goes in the README.

**Secrets.**
- The backend needs `LLM_API_KEY` for chat. Without it the GUI shows the existing "needs an LLM API key" state.
- The Alarm API token is shared only by the simulator and the MCP server, never the backend (CLAUDE.md hard rule).

**Make targets:** `make up`, `make down`, `make logs`.

**Clean-setup check (PKG-04):** a script or CI step proves that a fresh clone plus the README steps reaches a healthy stack. In CI that means `docker compose build` plus `up` with the health checks, without an LLM key.

## 5. CI additions

- **`images` job:** `docker compose build`. Then `docker compose up -d`, wait for health, check `curl /api/health` through the GUI's nginx, and `down`.
- **`security` job:**
  - a dependency audit for Python (`pip-audit` or `uv`'s equivalent) and npm (`npm audit --omit=dev --audit-level=high`);
  - a secret scan (gitleaks).

  If a finding is real, fix it. If it's a false positive, document it.
- **README badge** for the CI workflow.

## 6. Docs

Each doc says only what is true, and links to code and tests.

- **`README.md` final pass (DOC-01):**
  - opens with the diagram and the demo link;
  - use case, capabilities, stack, MCP server and tool list (linking the catalog), RAG corpus and ingestion;
  - quick start (Docker, then local dev), configuration (pointing to `.env.example`), tests, sample questions;
  - known limitations (linking the doc).
- **`docs/architecture.md` (ARCH-01..04, DOC-02):**
  - the diagram;
  - the components and their boundaries (UI, orchestration, MCP client and registry, MCP server, connectors, ingestion, retrieval, contracts);
  - the full request flow from prompt to grounded answer, numbered like the diagram;
  - the trace ids;
  - the reusable connectors and typed contracts.

  The diagram itself is `docs/architecture-diagram.svg`, plus `.png` rendered with Playwright.
- **`docs/mcp-tool-catalog.md` (DOC-03):** complete what exists, per tool: name, purpose, input and output schema, auth, the API operation behind it, errors, timeout and retry, and an example.
- **`docs/rag-design.md` (DOC-04)** and **`docs/api-integration.md` (DOC-05):** complete what exists.
- **`docs/known-limitations.md` (DOC-07):** the known limitations from the PRs, plus future improvements.
- **Index build instructions (DOC-08):** in the README and rag-design. Docker builds the index automatically; locally it's `make ingest`.
- **`docs/design-decisions.md` (DOC-06):** DD-11 for packaging and the demo approach.

## 7. Demo video

**Where it runs:** the Docker Compose stack, with a live LLM key, at 1440×900.

**How it's driven:** `apps/frontend/demo/demo.spec.ts`, run with `npm run demo`. It is not part of `npm run e2e`.

**Captions:** a caption bar is added only by the demo script (`page.addInitScript`), never in the product bundle. It sits at the bottom of the page and shows one line per step: a step number and plain words.

**Pacing:** short pauses so a viewer can read. Live waits stay real time, and the caption says "live Claude, real time".

**Scenes, mapped to §18 and FLOW-03:**

| # | Shows | Caption idea |
|---|---|---|
| 0 | Intro (brag, if kept) or title card | what it is, "recorded live" |
| 1 | Start screen: alarm list, status chips (MCP ready, documents ready, model) | "Five services up; the copilot reaches alarm data only through our MCP server" |
| 2 | Trace drawer, Tools tab: the discovered MCP tools with their schemas | "MCP tool discovery: 12 tools found at run time" |
| 3 | The acceptance question typed in chat (BFP-101, 90 days) | "The required scenario, live" |
| 4 | The progress line, then the answer card: causes, actions, conflict block, procedures | "Grounded answer; every claim cites evidence" |
| 5 | A D chip opens Sources (the procedure passage); an E chip opens Steps (request, response, raw Alarm API records) | "RAG citations" / "MCP execution trace" |
| 6 | One Investigate click on another alarm (the operator path); can be skipped if cost matters | "Operators don't type: one click" |
| 7 | Degraded: the script runs `docker compose stop mcp-server`, then a question. The chip shows MCP unavailable; the answer is partial and names the gap. Then the server is restarted. | "Failure handling: MCP down, the copilot says what's missing" |
| 8 | End card: repo link, what was shown | — |

**Output:**
- the recording is saved under `var/demo/` (gitignored);
- ffmpeg joins the intro or title card and the recording into `var/demo/demo.mp4`;
- a poster frame goes to `docs/evidence/demo-poster.png`.

**Hosting:** a GitHub release asset, linked from the README. Publishing the release needs the user's yes.

**Cost and safety** *(clarified after the builder check)*:
- A take makes **three live runs**: scene 3 (acceptance), scene 6 (Investigate) and scene 7 (degraded). On Opus that is about 3 × $0.41 ≈ $1.20. About $2.29 of API credit is left, so there is room for one final take plus a margin.
- The pipeline (captions, scenes, ffmpeg, title card) is built and checked against the **scripted test backend**, which is free. After that, there is one Sonnet rehearsal (about $0.10) and one final Opus take. Each live take needs the user's yes.
- The script refuses to run without `DEMO_CONFIRM=1`, prints the model before starting, and stops at the first failed step. A failed take leaves no output file.
- **Waits:** a live run can take 30 to 150 s. Waiting segments longer than about 10 s are sped up in the final cut, and the caption says "live Claude, sped up 4×". The result appears at normal speed. This keeps the video at 4 to 6 minutes and honest.

## 8. Evidence-only rows

- **TEST-06, TEST-09, TEST-10:** record the API client tests, the coverage report (`make test` writes `coverage.xml`, which CI uploads) and the TDD record (RED/GREEN in the PRs and the commit history).
- **SEC-01:** secret scan in CI, and `.env` gitignored.
- **SEC-03:** pydantic validation everywhere, and the GUI renders text only.
- **SEC-05:** no SQL in the project; state it and show the grep.
- **SEC-07:** the dependency audit job.
- **RAG-10:** finish the evidence. The service layer normalises and flags; the agent never acts on suspicious-only passages (checker); the GUI flags them.

Each row moves to `done` only with evidence.

## 9. Submission

- **Email draft:** the §20 template, filled in. The "estimated hours" stays a placeholder for the user *(builder-check: only the user knows it)*. It is saved to `docs/assignment/submission-email.md`, which is gitignored and local only, because it holds dates and contacts.
- **Sharing checklist:** the §19 checklist, ticked in the README or in requirements evidence.
- **Repo:** it is already public (SUB-01).
- **PRs:** #1–#6 exist with summaries; SUB-03 needs evidence only.

## 10. Constraints

- Never commit `docs/assignment/` or secrets. Config comes from env vars, and `.env.example` documents each one.
- Live Claude runs need the user's yes each time.
- CLAUDE.md hard rules still hold. In particular, the copilot reaches the Alarm API only through MCP, even in Docker networking: the backend has no route or credentials for the simulator.

## 11. Left to the builder

- Exact image layout, caching and nginx config.
- Health route choices.
- Scene timings and caption wording.
- Which dependency-audit tool.
- Whether the PNG diagram is rendered by Playwright or a CLI.

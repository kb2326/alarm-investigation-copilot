# Design decisions

Each entry gives the decision, the options considered, and the reason. The research behind them is in
`docs/research-notes.md`. Requirement IDs refer to `docs/requirements.md`.

## DD-01: Use case: Option 1, Alarm Investigation and Procedure Guidance (2026-12-03)

- **Options:** the five assignment packages (investigation, rationalization, ticket enrichment,
  maintenance and work orders, multi-MCP).
- **Decision:** Option 1.
- **Why:** the mandatory acceptance scenario *is* Option 1, so we build the required core once
  and spend the remaining time on depth. The brief prefers "a smaller, fully integrated solution". Industry
  products (Emerson Ovation Root Cause Agent, NVIDIA's alarm agent, ABB Genix, Cognite Atlas AI)
  and ISA-18.2 alarm response procedures all match this use case.

## DD-02: Orchestration: a guided tool-calling agent with a checker (2026-12-04)

- **Options:**
  - A: a free tool-calling loop (ReAct)
  - B: plan then execute
  - C: a fixed graph or workflow
  - supervisor plus worker agents
  - A guided by an evidence standard, plus a checker
- **Decision:** **a guided agent.** The model chooses every next tool from the discovered schemas.
  The code defines only:
  1. the **evidence standard**: every stated cause or action must cite a tool result or a document
     passage
  2. **limits**: maximum steps, timeouts, and confirmation before any write
  3. a **checker** that validates evidence, citations and API-vs-manual conflicts before the answer is
     shown
- **Why:**
  - C (a fixed sequence) breaks UC §3 and the SG §28 "hard-coded" red flag.
  - Free ReAct under-gathers evidence: Microsoft's RCA study found more insufficient-information
    errors, and SOP-guided agents beat free ReAct by about 64% to 35% (Flow-of-Action).
  - Multi-agent designs are more cost and code than a single-asset investigation needs.
  - Edge cases (several matching assets, site-level questions, a failed tool, no alarms) are
    handled by the model reading results, not by code branches.
- **Visibility:** the agent states its intent and plan first (CLI-08). An automated test shows that
  different questions take different tool paths with no code change (CLI-12).

## DD-03: No offline fallback brain (2026-12-04)

- **Options:**
  1. a rule-based offline planner
  2. a scripted fake LLM in tests only
  3. a local open model
- **Decision:** option 2. The product requires an LLM key (`LLM_API_KEY`, as in SG §10's example).
  Orchestration and e2e tests run against a scripted fake LLM, so CI needs no secrets. A live
  test runs only when a key is present.
- **Why:** the assignment doesn't ask for offline mode. The time goes into making the guided agent
  excellent, and a rule-based planner risked looking like "hard-coded answers".

## DD-04: GUI: React + TypeScript (Vite) frontend, FastAPI backend (2026-12-04)

- **Options:** React + TypeScript, Streamlit, Gradio, Chainlit.
- **Decision:** React + TypeScript built with Vite in `apps/frontend`. It talks to the FastAPI
  copilot backend in `apps/backend`.
- **Why:**
  - It is the standard for production copilots, and it matches the required frontend/backend split (SG §3).
  - The tool trace can stream **live** while the guided agent works.
  - Responsive layouts are easy (GUI-10), and it looks credible as a plant product.
  - Streamlit reruns the page on every interaction, which fights a live trace and a two-pane
    layout. Gradio looks like a demo. Chainlit is archived or community-maintained.
- **Cost:** a second language and frontend tests, about 4–6 hours of the budget.

## DD-05: Commit a copy of the Postman collections for the CI contract test (2026-12-04)

- **Options:**
  1. commit only the three Postman collection files to `tests/contract/postman/`
  2. keep them private and rewrite their checks as our own pytest suite
- **Decision:** option 1. CI runs them with newman against the simulator (SIM-05, SIM-07).
  The rest of the assignment pack stays local and uncommitted.
- **Why:** the reviewers already have these files, and they hold only API calls and checks. Running
  ABB's own collections is stronger evidence than our own reading of them.

## DD-06: Cut order if time runs short (2026-12-04)

- **Decision:** the order in spec §17. stdio transport goes first, then generated TS types,
  responsive tabs, the separate Tools tab, live eval beyond the acceptance scenario, and finally
  the coverage target (85% → 75%). The critical path is never cut.
- **Why:** this protects the evidence the evaluation checks (FLOW-03 e2e, citations, trace,
  degraded scenario, Compose, CI, docs, demo, PR).

## DD-07: MCP server design (2026-12-04)

- **Options:**
  1. the official `mcp` SDK v2.3.0 `MCPServer`
  2. the third-party FastMCP 3.x (suggested by the build-mcp-server skill for Python)
  3. a hand-written JSON-RPC server
- **Decision:** option 1, served as stateless streamable HTTP with JSON responses at `/mcp`. Choices
  within it:
  - **Caller auth:** one service token (`MCP_SERVER_TOKEN`) checked by a small ASGI middleware.
    The SDK's `AuthSettings` path needs a full OAuth issuer, which is far more than a single
    backend-to-server boundary needs.
  - **Tools:** 12 read-only tools, one per action (fewer than 15, so no search-and-execute
    layer). Each carries `title`, `read_only_hint`, `destructive_hint=false`, `idempotent_hint`
    and `open_world_hint=false` (they reach only our own API).
  - **Results:** typed, as `Annotated[CallToolResult, OutModel]`, so the SDK publishes and
    validates the output schema while the tool sets `_meta`.
  - **`_meta.upstream`:** a list, one record per upstream request, because paging makes several
    calls. Records are kept on errors too, so the inspector shows retries.
  - **Errors:** upstream failures come back as `is_error` results with a next-step message.
    Only pre-call argument checks raise `ToolError`.
  - **Dependencies:** the tools are closures over one `AlarmApiClient`, which `build_server`
    takes as an optional HTTP client so tests can use the real simulator in process.
  - **Retries:** 3 attempts on timeouts, connection errors, 429 and 5xx, waiting 0.5 s then 1 s
    with jitter and honouring `Retry-After` (capped at 10 s). No retries on 4xx.
- **Why:**
  - The official SDK is the reference implementation and what the brief's MCP evaluation expects.
  - Every SDK behaviour relied on was checked in a spike first (`docs/research-notes.md`).
- **Sources:**
  - SDK 2.3.0 source and docs: https://py.sdk.modelcontextprotocol.io/
  - the `mcp-server-dev:build-mcp-server` skill's tool-design guidance

## DD-08: RAG design: standard hybrid retrieval, built on library primitives (2026-12-04)

- **Options:**
  1. a RAG framework (LangChain or LlamaIndex) with its own loaders, splitters, retrievers and stores
  2. library primitives used directly: LanceDB for the hybrid index and RRF, fastembed for local
     embeddings, our own loader and chunker
  3. no RAG at all (Anthropic notes that a knowledge base under about 200k tokens can go
     straight into the prompt with caching)
- **Decision:** option 2.
  - **Pipeline:** heading-based chunks with a contextual header built from metadata; BM25 plus
    cosine vectors fused by RRF (k=60); metadata prefilters; a relevance cut and a confidence flag;
    an injection screen that flags, never blocks; a manifest for reproducible rebuilds.
  - **The reranker** is built but off by default, because the eval set measured it worse and
    about 60 times slower (`docs/rag-design.md`).
- **Why not a framework:**
  - Each stage we need is a few lines on top of LanceDB and fastembed. A framework would add a
    large dependency and fast-moving APIs, and would hide the exact query, filter and scoring
    logic.
  - The brief grades whether we can explain ingestion, chunking, filtering and ranking. CLAUDE.md
    requires that the author can explain every line.
  - The parts that matter most here are domain-specific anyway: SQL-safe asset filters, the
    asset boost, the relevance and confidence thresholds, the injection flag, the manifest.
- **Why not "just put it in the prompt":**
  - The brief explicitly requires RAG (ingestion, chunking, embeddings, index, filtering,
    ranking), and a real plant library holds thousands of documents.
  - Retrieval also gives section-level citations and filtering by asset.
- **Sources:** Anthropic "Contextual Retrieval"; LanceDB hybrid-search docs; Cormack et al. 2009
  (RRF); the OWASP LLM Prompt Injection Prevention Cheat Sheet; the BGE model card. All are listed
  in `docs/research-notes.md`.


## DD-09: Agent design: our own provider-neutral loop, a deterministic checker, structural evals (2026-12-05)

- **Options for the agent loop:**
  1. the Anthropic SDK's beta tool runner (`client.beta.messages.tool_runner`)
  2. an agent framework: LangGraph with `langchain[mcp]`, or Google ADK with `McpToolset`
  3. Claude Managed Agents
  4. a small loop of our own behind an `LLMProvider` interface
- **Decision:** option 4. We use a framework only if it passes cleanly; otherwise we write our
  own Python.
  - **The tool runner** is the loop itself, and it lives inside one vendor's SDK, so it can't
    meet CLI-13 (replaceable LLM provider). The official guidance itself lists "control flow
    that doesn't fit the runner's hooks" as a reason for a manual loop. We kept its lessons in
    `AnthropicProvider`: stop-reason handling, one user message per turn's tool results,
    `tool_choice` auto, `strict` schemas, prompt caching, SDK retries.
  - **The frameworks can be used, but neither passes cleanly.** Neither carries our trace
    context into MCP requests (MCP-09) or keeps the raw upstream records (GUI-06) out of the box.
    Both would need custom MCP code plus a heavy dependency stack, to give us memory, sessions and
    streaming that are small to write for one agent.
  - **Managed Agents** run the loop in Anthropic's sandbox. The brief asks us to build and show
    the orchestration, the MCP client and the trace.
- **How the loop stays a planner, not a script (CLI-12):** the playbook (system prompt) says what
  good evidence looks like and names no asset, alarm or question. The model picks tools from the
  schemas discovered at runtime. A test checks that the playbook stays free of examples.
- **Answers are checked by code, not by another model:** `submit_answer` takes the `AnswerCard`
  schema (validated by Pydantic; not strict, because its grammar exceeds the API's strict-mode
  size limit, found in the first live run). A deterministic checker enforces the evidence rules: cited ids
  exist; every cause and action cites evidence; when API advice and procedures are both present,
  they are compared and a conflict follows the procedure; never act on a suspicious passage
  alone; failed sources are listed as gaps. It hands a failed check back to the model once. If
  the check fails again, `sanitize()` removes whatever breaks the rules before anything ships
  (fail closed).
- **Observability:** JSON logs carry the OBS-01 fields with explicit request, trace and
  conversation ids. Trace ids are W3C-compatible and travel into MCP `_meta` and retrieval
  headers. OpenTelemetry export is an optional later step, not needed by the brief.
- **Evals:** offline and free by default, using a scripted model over the real services (the
  end-to-end acceptance test runs in CI). The live eval (`make test-live`) runs real Claude on the
  acceptance scenario plus the six example questions. It scores structure, not wording (checker
  passed, citations resolve, the story's tools were used, the conflict is flagged, at least 3
  distinct tool paths) and writes a report with the model, tokens and estimated cost per
  question. It is excluded from the normal run so it never spends credit by accident.
- **Sources:** the Claude API tool-use docs ("Tool Runner vs Manual Loop"), the Anthropic Python
  SDK, the LangChain MCP docs, the archived langchain-mcp-adapters repo, the ADK docs (MCP tools,
  callbacks, Anthropic models), Claude API pricing (checked 2026-12-05). The details and versions
  are in `docs/research-notes.md`.

## DD-10: GUI: answer first, trace in a drawer (2026-12-05)

- **Options:**
  1. three columns (alarms, chat, trace) with the trace always visible
  2. answer first, with the trace in a drawer that opens on demand
  3. tabs that switch between the answer and the trace
- **Decision:** option 2. The answer card is the main thing on screen. Every citation chip (E# for
  tool results, D# for documents) opens the drawer at its step. A header "Trace (n)" button opens it
  too. On a medium screen the drawer is a modal overlay; on a narrow screen it is a full sheet.
- **Why:**
  - **Operator load.** An operator mid-alarm needs the answer and the next action. A permanent
    trace column adds reading that most runs do not need.
  - **ISA-101 high-performance HMI.** Normal state is calm and grey. Colour and detail appear
    where attention is needed. Severity is never colour alone: each level has a shape and a word.
  - **How current AI products show tool calls.** Chat assistants fold tool calls behind the
    answer and expand them on click. The trace is still one click away, so GUI-05 and GUI-06 hold.
  - Tabs (option 3) hide the evidence while the answer is read, so a citation cannot be checked
    in place. The drawer keeps both in view.
  - The research is in `docs/research-notes.md` (section "GUI: does an always-visible tool trace add
    cognitive load?"). The design is in `docs/superpowers/specs/2026-12-05-gui-design.md`.
- **Stack (versions checked 2026-12-05):** Vite 8.4.1, React 19.3.1, TypeScript 6.0.3, TanStack Query
  5.108.4, Vitest 5.1.2, Testing Library 16.3.3, Playwright 1.65.2, axe-core/playwright 4.14.1,
  json-schema-to-typescript 16.0.0, ESLint 10.16.0, jsdom 31.0.1, Node 22.19 or newer.
  - TypeScript is 6.0.3, not 7.0.2, because typescript-eslint supports only versions below 6.1.
    One compiler also avoids two installs.
- **Contract safety:** the GUI types are generated from the backend's Pydantic schemas
  (`scripts/export_schemas.py` writes the JSON Schema, `npm run gen:types` writes `contracts.ts`).
  `npm run check:types` fails if the committed file is stale. Backend tests
  (`test_tools_response_matches_the_schema_the_gui_types_come_from`) and recorded fixtures catch
  drift from the other side. The browser tests run against a scripted backend, so they need no key.

## DD-11: Packaging and the demo video (2026-12-05)

Requirements: PKG-01..06, SEC-01, SEC-07, DOC-01..08, SUB-05. The design is in
`docs/superpowers/specs/2026-12-05-packaging-docs-demo-design.md`.

- **Packaging options:**
  1. one Python image for the four Python services, each started with its own command, plus a
     separate GUI image
  2. one image per service
- **Decision:** option 1, with five Compose services (simulator, MCP server, retrieval, backend,
  GUI) and health checks that order the start-up.
- **Why:**
  - The services share one `uv` workspace and one lock file (`Dockerfile`). One image means one
    dependency install, one layer cache, and no chance of two services running different versions
    of a shared package (`contracts`, `obs`).
  - Per-service images would add build time and files without isolating anything we need: the
    services already run as separate containers with their own ports and variables.
  - The GUI is Node and nginx, so it gets its own image (`apps/frontend/Dockerfile`).
- **Retrieval index:** the retrieval container builds the index when it starts, then serves
  (`docker-compose.yml`). The index and the model cache sit in named volumes, so a restart is fast.
  Nothing for the user to run.
- **Secrets:** the Alarm API token is held by the simulator and the MCP server only, never the
  backend. The backend holds the LLM key and the MCP token. Everything comes from `.env`, which
  `.env.example` documents.
- **CI additions:** an `images` job (build, start, health check, stop) proves a clean clone reaches
  a healthy stack without an LLM key. A `security` job runs `pip-audit`, `npm audit` and
  `gitleaks` (`.github/workflows/ci.yml`).
- **Demo video options:**
  - **A. Playwright drives the real app and records it, with a caption bar drawn inside the page
    (test-only), and ffmpeg joins an intro with the recording.**
  - B. a separate `.vtt` subtitle file.
  - C. captions added afterwards in a video editor.
- **Demo decision:** A.
- **Why:**
  - GitHub's video player ignores `.vtt` files, so evaluators would most likely see no captions
    (B).
  - Captions timed by hand in an editor break whenever the video is re-shot (C). With A, one
    command records it again.
  - The recording runs the real stack with a live model, so it shows what the product does, not a
    mock-up. The pipeline itself is built and checked against the scripted backend first, so no
    model calls are spent while it is being debugged. Each live take needs the owner's approval,
    and the script refuses to start without an explicit confirmation variable.
- **Intro:** a short generated intro is kept only if it looks professional. Otherwise the video
  opens on a plain title card.
- **Architecture diagram:** exported from the handbook page, which already holds the SVG, rather
  than redrawn (`scripts/export_diagram.py`, checked by `tests/unit/test_docs.py`), so the two
  cannot disagree.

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


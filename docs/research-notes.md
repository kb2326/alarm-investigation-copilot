# Research notes

These are facts gathered from current docs before designing, with their sources. The
decisions built on them go in `docs/design-decisions.md`.

## Package versions (PyPI, checked 2026-12-04)

| Package | Latest | Python |
|---|---|---|
| `mcp` (official MCP SDK) | 2.3.0 (2026-10-02) | ≥3.10 per PyPI; the docs say v2 needs 3.11+ |
| `anthropic` | 2.17.0 | ≥3.10 |
| `fastapi` | 0.165.1 | ≥3.11 |
| `lancedb` | 0.42.1 | ≥3.11 |
| `fastembed` | 0.9.1 | ≥3.10 |
| `chromadb` | 1.5.9 | ≥3.9 |

## MCP Python SDK v2 (https://py.sdk.modelcontextprotocol.io/)

- The server class is `MCPServer` (`from mcp.server import MCPServer`). It was formerly `FastMCP`.
- Tools are defined with `@mcp.tool()`. The parameters' type hints become the input schema,
  and the return annotation becomes the **output schema**. Return values are validated against it,
  and a mismatch gives `is_error=True`.
- Errors: `ToolError` produces a tool result with `is_error=True` that the model can read.
  `MCPError` is a protocol error, which the client raises. Bad arguments are rejected
  against the schema before the function runs.
- Transport: `mcp.run(transport="streamable-http", ...)`, served at `/mcp`. Spec 2026-07-28 is
  **stateless** (no session ID). The server can be mounted in Starlette or FastAPI, but the host
  lifespan must enter `mcp.session_manager.run()`. By default it is reachable only from
  localhost, so in Docker set `transport_security` `allowed_hosts`. stdio is still supported.
- Client: `async with Client("http://host:9000/mcp") as c`, then `await c.list_tools()`, which
  gives `tool.input_schema` and `tool.output_schema` (snake_case in v2). `await c.call_tool(name, args)`
  returns `structured_content`, `content`, `is_error` and `meta`.
- Testing: `Client(mcp_server_object)` connects in memory, with no network.
- Headers: give an `httpx2.AsyncClient(headers=...)` to `streamable_http_client`. Custom
  metadata goes in `_meta`. W3C trace context is propagated in `_meta` by default (OpenTelemetry).
- How a handler reads incoming HTTP headers: confirmed by the spike below (`ctx.headers`).

## Claude tool use with MCP

- The standard loop (MCP official client tutorial): list the tools, send them to Claude with the
  question, run the `tool_use` blocks, send back the `tool_result`s, and repeat until a text answer
  or a turn limit.
  https://modelcontextprotocol.io/docs/develop/build-client ·
  https://platform.claude.com/docs/en/build-with-claude/tool-use

## RAG practice (2026 practitioner sources)

- Hybrid search (BM25 + vectors) is the expected baseline. Exact tokens such as tags and error
  codes are missed by vectors alone.
- Fuse results with Reciprocal Rank Fusion (by rank, not raw score). Optionally rerank with a
  cross-encoder.
- Chunk on document structure (headings or sections), and split further only when a chunk is too big.
- Sources: https://dev.to/ai_builder/rag-in-production-in-2026-beyond-naive-chunk-and-embed-3803 ,
  https://towardsdatascience.com/hybrid-search-and-re-ranking-in-production-rag

## Vector stores

- LanceDB: embedded (in-process), with native full-text search (Tantivy), vector search and SQL
  filters. It is the most direct embedded hybrid option.
- Chroma: the simplest embedded option, but it has no native BM25 (needs `rank-bm25` alongside).
- Qdrant: a separate server, strong on filtered search, but heavier for a local demo.

## Agent architecture (Anthropic, Microsoft)

- Anthropic, "Building effective agents": start from an "augmented LLM" (an LLM with
  retrieval, tools and memory). **Workflows** are predefined code paths; **agents** let the model
  choose its own steps. Start with the simplest option that works. Agents cost more and errors
  can compound, so they need limits. https://www.anthropic.com/engineering/building-effective-agents
- Microsoft Azure architecture guide, "Agentic RAG": a standard RAG pipeline is a fixed sequence
  (query → search → model). Agentic RAG treats retrieval **as a tool the agent calls on demand**.
  The key decision is one general retrieval tool or several specialised ones.
  https://learn.microsoft.com/azure/architecture/ai-ml/guide/rag/rag-agentic
- Anthropic, "Writing effective tools for agents": design tools for agents, not as thin API
  wrappers. Write descriptions as if briefing a new teammate, and make error messages say the
  expected format. Iterate with evaluations. https://www.anthropic.com/engineering/writing-tools-for-agents

## Testing LLM agents (practitioner sources)

- Scripted fake model: the fake returns a tool call, then a final answer. This makes the
  orchestration tests deterministic and free.
- Record and replay: record real model runs once, then replay them in CI. Normalise timestamps and IDs.
- Split the checks: deterministic logic (routing, parsing, errors) goes in pytest. "Does the model pick
  the right tool?" goes in a separate eval suite that runs live against the real model.
  https://docs.langchain.com/oss/python/langchain/test/unit-testing ,
  https://engineering.block.xyz/blog/testing-pyramid-for-ai-agents

## Is a tool-calling agent the standard for alarm investigation / root-cause analysis? (2026-12-04)

The evidence for and against an unconstrained ReAct loop:

- **Flow-of-Action** (SOP-enhanced multi-agent RCA, arXiv 2502.08224): a workflow constrained by
  standard operating procedures got about 64% accuracy against about 35.5% for a plain ReAct agent on a
  90-incident microservice benchmark. Lesson: **guiding the agent with an SOP beats free-form ReAct.**
  https://pith.science/paper/2502.08224
- **Microsoft Research**, "Exploring LLM-based agents for RCA": a ReAct agent with retrieval tools
  was competitive with baselines and had much higher factual accuracy. It also made more
  insufficient-information errors, i.e. it stopped before gathering enough evidence.
  https://arxiv.org/abs/2403.04123
- **RCAgent** (Alibaba Cloud): a tool-augmented ReAct agent with self-consistency. It beat plain
  ReAct on root cause, solution and evidence. https://arxiv.org/abs/2310.16340
- **AgentRCA** (evidence-grounded RCA): uses a ranked hypothesis table instead of free tool calling.
  https://arxiv.org/html/2607.22385v1
- **NVIDIA alarm-management agent**: one endpoint (alarm in, evidence package out). Its stages are
  gathering evidence, specialist analysis and action generation; RAG covers the playbooks, and a
  safety model checks the output. I couldn't confirm whether it uses a ReAct loop.
  https://developer.nvidia.com/blog/building-an-analysis-ai-agent-for-industrial-alarm-management-with-nvidia-nemotron/
- **Anthropic and practitioners**: use workflows for well-defined tasks and agents when the next
  step depends on what is found. Most production systems are hybrids: a guided flow with bounded
  agentic steps, turn limits and cost caps. https://www.anthropic.com/research/building-effective-agents ,
  https://redis.io/blog/agents-vs-workflows/

**Conclusion:** the standard for diagnosis is a **guided agent**. The model chooses tools at
runtime (as the assignment requires: no fixed sequence), but it follows an investigation playbook
(SOP): gather enough evidence, track hypotheses, then recommend. A checker validates evidence and
citations before the answer is shown. Turn and time limits bound the loop.

## Spec library facts (checked 2026-12-04)

**LanceDB 0.42.1** (https://docs.lancedb.com)

- Embedded, from a local directory: `lancedb.connect("path")`, no server.
- Native full-text index: `table.create_index("text", config=FTS())` (`from lancedb.index import FTS`).
- Hybrid search with our own vector:
  `table.search(query_type="hybrid").vector(v).text(q)`, then `.rerank(...)` and `.limit(k)`.
  `RRFReranker(K=60, return_score="all")` is the default for hybrid.
- Scores: `_relevance_score` (hybrid, higher is better), `_distance` (vector, lower is closer),
  `_score` (BM25).
- `.where(sql)` prefilters by default.
- The embedding registry has no fastembed provider, so we supply the vectors ourselves.

**fastembed 0.9.1** (https://github.com/qdrant/fastembed)

- Default model `BAAI/bge-small-en-v1.5`: 384 dimensions, 0.067 GB. ONNX on CPU, no torch.
- The cache defaults to `<tmp>/fastembed_cache`; override it with `FASTEMBED_CACHE_PATH`.
- A cross-encoder is available (`TextCrossEncoder`, for example `Xenova/ms-marco-MiniLM-L-6-v2`). Not used.

**MCP SDK v2** (https://py.sdk.modelcontextprotocol.io)

- Handler context: add a `ctx: Context` parameter (`from mcp.server.mcpserver import Context`).
  - `ctx.headers` gives the HTTP headers; it is None on stdio. Headers are client input, not identity.
  - `ctx.request_context.meta` gives the request `_meta`. This comes from the API reference;
    there is no docs example, so a spike test comes first.
- Client: `Client.call_tool(name, arguments, *, meta=...)`. Headers are set on the HTTP client
  (`httpx2.AsyncClient(headers=...)` passed to `streamable_http_client(url, http_client=...)`), not
  per call.
- Annotations: `ToolAnnotations(read_only_hint=True, open_world_hint=False)`. They are hints, not security.
- Errors: `ToolError` (`mcp.server.mcpserver.exceptions`) gives `is_error=True` with the message.
  Other exceptions return a generic message. `MCPError` is a protocol error.
- Structured output: a Pydantic or TypedDict return type gives an `output_schema` and
  `structured_content`.

**Anthropic SDK 2.17.0** (https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)

- Manual loop: append the assistant content unchanged, then send a user message holding all the
  `tool_result` blocks (with `is_error` where a call failed). Untrusted content stays inside `tool_result`.
- `claude-opus-5-5`:
  - rejects `tool_choice` `any` or `tool` with a 400; use `auto` with `strict: true` tools
  - adaptive thinking is always on
  - `output_config.effort` defaults to `medium`
- `anthropic.lib.tools.mcp` exists, but it takes a v1 `ClientSession`. We don't use it.

## MCP SDK 2.3.0 spike (run 2026-12-04, scratch project, `mcp==2.3.0`)

Verified by running code against the installed package (source: `mcp/server/mcpserver/utilities/func_metadata.py`,
`mcp/client/client.py`, `mcp/server/auth/settings.py`), in memory and over real HTTP with uvicorn:

- `ctx.request_context.meta` is a model; `.model_dump()` gives the client's `meta=` keys (for example
  `trace_id`, `conversation_id`) plus SDK keys under `io.modelcontextprotocol/...`.
- `ctx.headers` is `None` in memory and a mapping over HTTP. It **includes `authorization`**,
  so it must never be logged wholesale.
- A tool annotated `-> Annotated[CallToolResult, OutModel]` still publishes `OutModel`'s output
  schema and validates `structured_content` against it, and lets the tool set the result's
  `meta` (it reaches the client as `result.meta`). This is how `_meta.upstream` is returned.
- `ToolError("msg")` reaches the client as `is_error=True` with the text
  `Error executing tool <name>: msg`. Arguments that fail the input schema are rejected before
  the handler runs, also as `is_error=True`.
- `@mcp.tool(title=..., annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False,
  idempotent_hint=True, open_world_hint=False))` publishes all of these.
- `mcp.streamable_http_app(stateless_http=True, json_response=True,
  transport_security=TransportSecuritySettings(...))` returns a Starlette app that runs its own
  session-manager lifespan under uvicorn. `@mcp.custom_route("/healthz", methods=["GET"])` adds a
  plain route.
- The SDK's built-in auth (`AuthSettings`) needs a full OAuth issuer URL. For one shared service
  token, a small ASGI middleware that checks `Authorization: Bearer` (skipping `/healthz`) is
  enough; verified 401 without it, 200 with it.
- Client over HTTP: `Client(streamable_http_client(url, http_client=httpx2.AsyncClient(headers=...)))`;
  `call_tool(name, args, meta={...})`.
- `httpx2` provides `MockTransport` and `ASGITransport` for tests.

Guidance applied from the `mcp-server-dev:build-mcp-server` skill (tool-design reference): give every
tool `title`, `read_only_hint`, `destructive_hint` and `idempotent_hint`; descriptions say what the tool does,
what it returns and which sibling to use instead, but never instruct the model how to behave; errors
include a next step; structured results also carry a JSON text fallback.

## LanceDB 0.42.1 + fastembed 0.9.1 spike (run 2026-12-04, scratch project)

Verified by running code (pyarrow 26.0.1, Python 3.12, Windows):

- **Table setup:** `lancedb.connect(dir).create_table(name, data=[...], schema=pa.schema(...))`
  with list columns (`pa.list_(pa.string())`) and a fixed-size vector (`pa.list_(pa.float32(), 384)`).
  `table.create_index("text", config=FTS())` builds the BM25 index.
- **Hybrid search:**
  `table.search(query_type="hybrid").vector(qvec).text(q).distance_type("cosine").where(sql, prefilter=True).rerank(RRFReranker(K=60, return_score="all")).limit(k).to_list()`.
- **Scores per row:** `_relevance_score` (RRF), `_distance` (cosine when set) and `_score`
  (BM25; **`None` when the passage has no keyword hit**).
- **Filters:** `array_has(asset_ids, 'BFP-101') OR array_has(asset_types, 'boiler_feed_pump')`
  and `doc_type IN ('maintenance_manual')` both work as prefilters. Values are interpolated into
  SQL, so they must be validated against strict patterns first.
- **Confidence signal (cosine):**
  - Relevant query: top distance about 0.26–0.30, with BM25 hits.
  - Nonsense query (`zzzqqq xylophone`): distance about 0.50 for everything, no BM25 hits, and
    FTS alone returns `[]`.
  - The spec's rule ("distance above a threshold **and** no BM25 hit means low confidence")
    therefore has a real signal. Calibrate the thresholds on the eval set.
- **Without an asset filter,** a compressor passage outranked the pump passage for "pump losing
  discharge pressure" (shared words "discharge pressure"). The asset filter and the asset-id
  tie-break boost matter.
- **fastembed `BAAI/bge-small-en-v1.5`:** 384 dimensions.
  - First load downloads about 67 MB (about 20 s), then loads from `cache_dir` / `FASTEMBED_CACHE_PATH`.
  - `query_embed` takes about 60–90 ms per query on CPU.
  - Windows warns about symlinks in the HF cache (harmless).

## How RAG is built in practice (researched 2026-12-04, before Plan 3)

Primary sources were read directly; vendor blogs were used only for orientation.

**Anthropic, "Contextual Retrieval"** (https://www.anthropic.com/engineering/contextual-retrieval, Sep 2024)
- **Chunks:** "usually no more than a few hundred tokens". Size, boundaries and overlap all
  affect retrieval and should be evaluated.
- **BM25 and embeddings together beat embeddings alone.** BM25 catches exact identifiers and
  technical terms ("Error code TS-999"), which matters for alarm names and asset ids.
- **Contextual headers:** a 50–100 token context prepended to each chunk before both embedding
  and BM25. Anthropic generated these with an LLM.
- **Results** (failure rate is 1 − recall@20):
  - contextual embeddings: −35%
  - contextual embeddings plus contextual BM25: −49%
  - plus reranking: −67%
- **Their pipeline:** retrieve the top 150, rerank, give the top 20 to the model (20 beat 5 and 10).
- **Small knowledge bases:** "If your knowledge base is smaller than 200,000 tokens … you can
  just include the entire knowledge base in the prompt." Our demo corpus is that small, but the
  brief explicitly requires RAG (ingestion, chunking, embeddings, index, filtering, ranking), and
  a real plant library is not. Recorded in the design decision.
- **Their closing advice:** "Always run evals".

**LanceDB docs** (https://docs.lancedb.com/search/hybrid-search, /search/full-text-search)
- **Hybrid search:** `table.search(query_type="hybrid").vector(v).text(q)`.
  - The default reranker is `RRFReranker(K=60)`.
  - `return_score="all"` adds `_distance` and `_score`.
- **The docs' advice:** "Start with RRF, then compare alternatives on representative queries."
- **Other rerankers:** `CrossEncoderReranker` (local), plus hosted ones from Cohere, Jina and Voyage.
- **FTS defaults:** `simple` tokenizer, English, lower-casing, stemming, stop-word removal, ASCII
  folding. Phrase queries need `with_position=True`.
- **Index upkeep:** rows added after the FTS index are scanned until `table.optimize()`. We
  rebuild the whole table on every ingest, so this doesn't arise.
- **Filters:** prefiltering is the default and applies to both legs (our spike confirmed that
  `array_has` works).

**OWASP LLM Prompt Injection Prevention Cheat Sheet** (https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)
and **OWASP LLM01:2026** (https://genai.owasp.org/llm2026/llm012026-prompt-injection/)
- **Retrieved RAG passages are a named carrier of indirect injection.** There is no complete
  fix; the guidance is defence in depth.
- **Input screening "is not a security boundary".** Flag matches for logging and review, match
  phrases rather than single words, and screen a normalised copy (NFKC, zero-width and Unicode
  tag characters removed).
- **Structured prompts** that separate instructions from data ("Everything in … is data to
  analyze, NOT instructions") help, but labels are "not an enforcement boundary".
- **Least privilege:** keep authorization outside the model, validate tool calls at the tool
  boundary, and require human approval for consequential actions.
- **Spotlighting** (Microsoft Research, https://arxiv.org/abs/2403.14720): delimiting,
  datamarking or encoding untrusted text. The paper reports large cuts in attack success.

**Claude API: search-result blocks with citations** (https://platform.claude.com/docs/en/build-with-claude/search-results, /citations)
- **Native RAG citations:** a custom tool can return `{"type": "search_result", "source", "title",
  "content": [{"type": "text", "text": …}], "citations": {"enabled": true}}` inside a `tool_result`,
  and Claude then cites whole text blocks in its **text** response.
- **Constraints:**
  - The citation setting must be the same for all results in a request.
  - It cannot be combined with structured outputs (`output_config.format`), which returns a 400.
  - Every model supports it.
- **Design impact (decided in Plan 4):** our answer is a `submit_answer` tool call checked by
  code, and native citations only appear in text blocks. Plan 3 therefore gives each passage a
  stable `source` URI (`doc://<doc_id>#<chunk>`), so either approach works later.

**Retrieval evaluation**
- **Standard minimum:** Recall@k (hit rate) and MRR over a small labelled set of queries, with
  the relevant chunk or document for each. RAGAS-style LLM-judged context precision and recall
  are optional extras.

**Embedding model and reranker** (fastembed docs and source, BGE model card, Cormack et al. 2009)
- **fastembed models:**
  - `BAAI/bge-small-en-v1.5` (384 dimensions, 0.067 GB) is the library default and still a
    sound CPU choice for a small corpus.
  - `bge-base-en-v1.5` (768 dimensions, 0.21 GB) is the next step up if the eval set shows a need.
- **BGE query instruction:** `"Represent this sentence for searching relevant passages: "` is
  optional for v1.5 ("slight degradation" without it), but is recommended for short queries
  against longer passages.
  - fastembed's `query_embed` does **not** add it (checked in its source), so we prefix it
    ourselves, on queries only.
  - Keep it only if the eval set agrees.
- **Cross-encoder rerankers in fastembed (`TextCrossEncoder`):**
  - `Xenova/ms-marco-MiniLM-L-6-v2` (0.08 GB)
  - `jina-reranker-v1-tiny-en` (0.13 GB)
  - `BAAI/bge-reranker-base` (1.04 GB)
- **Reranking in production:** it is an opt-in quality stage after fusion. With about 150
  chunks it adds less, so whether to keep it is decided by the eval numbers.
- **RRF** (Cormack, Clarke and Büttcher, SIGIR 2009, http://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf):
  score(d) = Σ 1/(k + rank_r(d)), with 1-based ranks. "k=60 was fixed during a pilot
  investigation and not altered", so it was never tuned.
  - Elasticsearch and Azure AI Search default to 60. Qdrant defaults to k=2, so always state k.

## Anthropic SDK tool runner vs a hand-written loop (researched 2026-12-04, before Plan 4)

Sources:
- the official Claude API skill references (Python tool use; tool-use concepts: "Tool Runner vs Manual Loop")
- the installed SDK source (`anthropic` 2.17.0, `anthropic/lib/tools/_beta_runner.py`, `lib/tools/mcp.py`)
- a spike in a scratch project

**Official guidance**
- The **beta** tool runner (`client.beta.messages.tool_runner(...)`) is recommended over the
  manual loop. Quote: "Default to the tool runner for any custom-tool agent on the Messages API",
  and "I need control" is rarely a reason to drop to a manual loop.
- A manual loop is for a custom transport, request shapes the SDK can't build, avoiding the beta
  dependency, or control flow that doesn't fit per-turn hooks.

**Hooks on `BetaAsyncToolRunner`** (2.17.0), all verified
- **Iteration:** each turn yields the assistant message **before** its tools run.
- `generate_tool_call_response()` runs the pending tool calls, caches the results (the runner
  reuses them, so tools run once) and returns the `tool_result` message. That's where the trace
  events come from.
- `append_messages(...)` and `set_messages_params(...)` change what the next turn sends: checker
  feedback, approvals and denials.
- `max_iterations` bounds the loop; `until_done()`, `compact_before_next_turn()`, streaming
  (`stream=True`) and `run_tools_eagerly` are also available.
- `beta_async_tool(func, name=, description=, input_schema=, strict=)` wraps any async function
  as a tool with a raw JSON schema.

**MCP conversion helper `anthropic.lib.tools.mcp.async_mcp_tool(tool, client)`**
- **What it does well:** it now supports MCP SDK v1 and v2 field names (`input_schema` and
  `inputSchema`), so it works with our `mcp==2.3.0` `Client` by duck typing.
- **Gap 1:** it calls `client.call_tool(name=, arguments=)` **without `meta`**, so our
  `trace_id`, `conversation_id` and `client_id` propagation (MCP-09) wouldn't happen.
- **Gap 2:** it returns only `content`, dropping the result's `_meta.upstream` raw records, which
  the GUI-06 inspector needs.
- **Gap 3:** on `is_error` it raises `ToolError`, which the runner turns into an error
  `tool_result`.
- **So:** use the runner with our own MCP adapter (`beta_async_tool` around `Client.call_tool(...,
  meta=...)` that also records `result.meta`), not the stock helper.

**Spike result** (`scratchpad/mcp-spike/runner_spike.py`)
- An `AsyncAnthropic(http_client=httpx2.AsyncClient(transport=MockTransport(handler)))` replaying
  scripted Messages API responses drives the real runner with no API key.
- The loop body saw `search_assets` before it ran, read its result through
  `generate_tool_call_response()`, saw `submit_answer`, and stopped.
- Two API requests were made, and the second carried the `tool_result`.
- **Conclusion:** the scripted fake LLM required by the brief's tests works at the HTTP boundary,
  with the production runner code unchanged.

**Not suitable here**
- The server-side MCP connector (`mcp_servers` with `mcp_toolset`): Anthropic connects to the MCP
  server itself, which needs a public URL, and the brief requires us to build and show the MCP
  client.
- Claude Managed Agents: these run in Anthropic's sandbox, while the brief requires our own
  orchestration, MCP client, checker and GUI trace.

**Decision for Plan 4: corrected after re-reading the requirements** (recorded as DD-09)
- **The runner** covers per-step tracing, limits and the checker hand-back through its hooks.
  What it can't give is **CLI-13 (a replaceable LLM provider)**: the runner *is* the loop, and it
  lives inside one vendor's SDK. Swapping providers would mean rewriting the orchestration.
- **The official guidance's own exceptions** for writing a manual loop include "control flow
  [that] doesn't fit the runner's per-turn hooks" and avoiding the beta dependency. A graded
  provider-neutral requirement is that kind of case.
- **So we keep the spec's design** (§7.2–7.3): a small loop of our own behind
  `LLMProvider.turn()`, with `AnthropicProvider` and `ScriptedProvider`. A new vendor is one new
  class.
- **We keep the runner's lessons** in `AnthropicProvider`:
  - handle `stop_reason` `max_tokens` and `refusal` (never run tools from a truncated or refused
    turn);
  - return all of a turn's tool results in one user message;
  - `tool_choice` `auto`, plus a check that `submit_answer` was called (Opus 5.5 rejects forced
    tool choice);
  - `strict: true` with `anthropic.transform_schema(AnswerCard)`;
  - `cache_control` on the last tool definition and on the system prompt (prompt caching);
  - explicit SDK `max_retries`.
- **Testing:**
  - `AnthropicProvider` is tested at the HTTP boundary with `httpx2.MockTransport`, the technique
    the spike proved;
  - orchestration is tested with `ScriptedProvider`.

## Agent frameworks: LangGraph and Google ADK, verified against official sources (2026-12-04)

Checked against the package metadata on PyPI, the official docs and repos, and the installed
source, in a scratch project next to our `mcp==2.3.0`. An earlier draft of this section tested
the **archived** adapter. This version corrects it.

**LangGraph 1.2.25 with the official MCP integration**
- **The old adapter is dead.** `langchain-mcp-adapters` is archived (repo archived
  2026-09-17; README: "no longer actively maintained… migrate to `langchain[mcp]`"). Its last
  release, 0.3.2, pins `mcp<2.0.0` (#590, "cap mcp below 2.0.0 to prevent import failures"), and
  0.3.1 fails to import on v2. Source: https://github.com/langchain-ai/langchain-mcp-adapters
- **The official replacement works:** `langchain[mcp]` (1.5.2, built on `fastmcp` 4.2.6)
  **installs and works with `mcp==2.3.0`**. Docs:
  https://docs.langchain.com/oss/python/langchain/mcp
- **Gap 1, trace ids:** `langchain/mcp/tools.py` calls `client.call_tool(tool.name, arguments,
  raise_on_error=False)` with **no request `_meta`**, so our trace, conversation and client ids
  don't travel (MCP-09).
- **Gap 2, raw records:** results become `(content, MCPToolArtifact(structured_content=...))`.
  The result `_meta` (our `upstream` raw records, GUI-06) is **dropped**, and error results raise,
  dropping everything but the text.
- **Custom tools are fine:** LangGraph agents accept any LangChain tool, so we *could* write our
  own MCP tool wrapper and still use LangGraph (with checkpointer memory, a provider abstraction
  and streaming).

**Google ADK 2.16.0** (docs moved to https://adk.dev)
- **What works:**
  - it installs; it supports `mcp<3` (so v2); `McpToolset` connects over streamable HTTP with
    headers;
  - Claude works over the direct Anthropic API through `AnthropicLlm` (`google-adk[extensions]`,
    `ANTHROPIC_API_KEY`). https://adk.dev/agents/models/anthropic/
- **Trace ids:** the documented `header_provider` sets headers on every invocation from the
  `ReadonlyContext` (https://adk.dev/tools-custom/mcp-tools/advanced/). The `meta=` it sends
  holds only the OpenTelemetry carrier (source), so our `conversation_id` would travel as a
  header, which needs a small change to our MCP server.
- **Raw records:** the documented `after_tool_callback` can replace a tool response before the
  model sees it (https://adk.dev/callbacks/types-of-callbacks/), so the raw records could be
  captured and stripped there.
- **Testing:** a scripted or fake model for tests is not documented (a `BaseLlm` subclass would be
  needed).

**Conclusion**
- **Both frameworks *can* be used.** Neither is impossible.
- **Neither meets our MCP needs out of the box:** trace context in, raw records out. Both need
  custom code for MCP-09 and GUI-06 (a custom MCP tool for LangGraph; `header_provider`, a server
  change and callbacks for ADK), plus a heavy dependency stack.
- **What a framework would add:** memory, sessions, a provider abstraction, streaming. All are
  small to write ourselves for one agent.
- **Decision under the user's rule** ("use a framework only if it passes cleanly, otherwise our own
  Python"): own provider-neutral loop (DD-09). It is a trade-off, recorded honestly, not a claim
  that the frameworks don't work.

## GUI: does an always-visible tool trace add cognitive load? (researched 2026-12-05, before Plan 5)

Question from the user: is a live trace side by side with the answer a cognitive load for
operators? Decision: yes, so the answer comes first and the trace is one click away (spec
`2026-12-05-gui-design.md`, approach A).

- **Control-room practice (ISA-101 high-performance HMI):**
  - designed from human factors for fast interpretation, not decoration;
  - neutral backgrounds, colour limited to alarms;
  - task analysis decides what the operator needs in a situation; screens that show
    everything become congested.

  Sources: Yokogawa, "ISA-101: Toward a More Effective HMI Strategy"
  (https://www.yokogawa.com/ca/library/resources/media-publications/isa-101-toward-a-more-effective-hmi-strategy/);
  ISA blog, "The High Performance HMI" (https://blog.isa.org/the-high-performance-hmi). Both are
  secondary summaries, not the standard text.
- **Alarm response:**
  - an alarm should carry its priority, a likely cause and a recommended response;
  - data without context causes overload, and poor HMI design is a failure point at the detect,
    diagnose and respond stages.

  Sources: Yokogawa on ISA-18.2
  (https://yokogawa.com/library/resources/media-publications/implementing-alarm-management-per-the-ansi-isa-182-standard-control-engineering);
  ABB, "The key to operator effectiveness"
  (https://new.abb.com/power-generation/in-control/01-2016/the-key-to-operator-effectiveness);
  Emerson, "Plug holes in the Swiss cheese model" (CEP, Sept 2017). These are vendor sources.
- **AI agent interfaces:**
  - the prevailing pattern is layered disclosure: the answer always visible, reasoning and tool
    calls one click away, the full trace behind a deeper toggle;
  - Claude, ChatGPT and Cursor keep reasoning collapsed by default.

  Sources: https://kagan.ai/catalog/vol-13/,
  https://www.setproduct.com/blog/ai-agent-ui-design-patterns. These are practitioner sources,
  not controlled studies.
- **Trust:** a 2026 study (N=68) varied when LLM rationales appear (instant, delayed, on demand)
  and recommends rationales that are tied to evidence, easy to check and available on demand
  (https://arxiv.org/html/2603.07306v1).
- **Honest gap:** no controlled study was found that tests "trace open" against "trace
  collapsed" directly. The decision rests on the agreement of the three lines above.
- **ui-ux-pro-max review** (design-system search "industrial monitoring control room
  dashboard", density 8):
  - adopted: dense but calm, colour never the only signal (icon + word), WCAG contrast,
    visible focus, reduced motion;
  - rejected: a green accent and a monospace heading font, because ISA-101 keeps colour for
    alarm states.

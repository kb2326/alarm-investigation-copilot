# Architecture

This page explains how a request moves through the copilot, which parts own which job, and where
the boundaries are. It covers ARCH-01 to ARCH-04 and DOC-02.

![Request flow: the GUI, Chat API, guided agent loop, Claude API, tool registry, retriever, MCP client, MCP server and Alarm API, with the checker and the offline ingestion path](architecture-diagram.png)

Every request runs through the guided agent. It reaches both data sources through one tool
registry: alarm data through the MCP client and our MCP server (red), and manuals through the
retriever over the hybrid index. The numbers match the request flow below.

The figure is exported from the [handbook page](handbook/index.html) by
[`scripts/export_diagram.py`](../scripts/export_diagram.py) as
[`architecture-diagram.svg`](architecture-diagram.svg). `npm run diagram` in `apps/frontend`
renders the PNG with Playwright. A unit test
([`tests/unit/test_docs.py`](../tests/unit/test_docs.py)) fails if the SVG drifts from the handbook.

## Components and boundaries

Each part has one job and talks to its neighbours through a typed interface.

| Part | Job | Where |
|---|---|---|
| GUI | Alarm list with an Investigate button, chat, answer card, citations, live trace, raw JSON | [`apps/frontend`](../apps/frontend) (React, Vite) |
| Chat API | Starts a conversation, streams one run as Server-Sent Events (SSE) | [`apps/backend/copilot/api/app.py`](../apps/backend/copilot/api/app.py) |
| Guided agent loop | Asks the model for the next tool, runs it, records evidence, enforces limits, runs the checker | [`agent/loop.py`](../apps/backend/copilot/agent/loop.py) |
| Playbook | The system prompt: what good evidence looks like. It fixes no sequence of tools | [`agent/playbook.py`](../apps/backend/copilot/agent/playbook.py) |
| Tool registry | One list of tools. It validates arguments against each JSON Schema and refuses writes without confirmation | [`agent/registry.py`](../apps/backend/copilot/agent/registry.py) |
| Local tools | `search_procedures`, plus the agent's own `state_plan` and `submit_answer` | [`agent/local_tools.py`](../apps/backend/copilot/agent/local_tools.py) |
| Evidence ledger | Gives every tool result an id (E1, E2...) and every passage an id (D1, D2...). Citations resolve from here | [`agent/ledger.py`](../apps/backend/copilot/agent/ledger.py) |
| Checker | Deterministic checks on the draft answer: cited, enough evidence, conflicts handled | [`agent/checker.py`](../apps/backend/copilot/agent/checker.py) |
| LLM provider | A provider-neutral interface; the Anthropic provider sits behind it, and a scripted provider is used in tests | [`apps/backend/copilot/llm/`](../apps/backend/copilot/llm) |
| MCP client | Discovers the server's tools at the start of every run and calls them with trace context | [`connectors/toolsources/toolsources/mcp_source.py`](../connectors/toolsources/toolsources/mcp_source.py) |
| Retrieval client | Calls the retrieval service over HTTP | [`connectors/toolsources/toolsources/retrieval.py`](../connectors/toolsources/toolsources/retrieval.py) |
| MCP server | Typed tools over the Alarm API. It holds the API token, adds retry and timeout, and validates outputs | [`mcp-servers/alarm-management/alarm_mcp`](../mcp-servers/alarm-management/alarm_mcp) |
| Alarm API simulator | The 15 endpoints of the supplied Postman collections: paths, schemas, bearer auth, pagination | [`apps/alarm-api-simulator`](../apps/alarm-api-simulator) |
| Ingestion | Chunks the manuals by heading, labels them, embeds them and builds the hybrid index. It runs offline | [`rag/ingestion`](../rag/ingestion) |
| Retrieval service | Hybrid search (keyword plus vectors, fused with RRF), filters, and a screen for instruction-like text | [`rag/retrieval`](../rag/retrieval) |
| Manuals | The synthetic corpus the index is built from | [`rag/documents`](../rag/documents) |
| Typed contracts | Run events and the answer card, shared by the backend and the GUI | [`connectors/contracts`](../connectors/contracts) |
| Observability | Structured logs. The trace middleware covers the simulator, the Chat API and the retrieval service. The MCP server logs the ids itself | [`connectors/obs`](../connectors/obs) |

Three boundaries matter most:

- **The auth boundary.** Only the MCP server holds the Alarm API token. The backend holds a
  separate token for the MCP server. The copilot never calls the Alarm API directly. In the
  diagram this is the dashed box. In Compose it is also a network boundary: the simulator sits
  on an internal `alarm-net` shared only with the MCP server, so the backend has no route to it.
- **The provider boundary.** The loop only sees the `LLMProvider` interface
  ([`llm/base.py`](../apps/backend/copilot/llm/base.py)). The model is replaceable.
- **The trust boundary for documents.** Retrieved text is data. The ledger wraps passages as
  untrusted, the retrieval service flags instruction-like text, and the checker rejects an action
  that rests only on a flagged passage.

## Request flow

The numbers match the diagram.

1. **Operator to GUI.** The operator clicks **Investigate** on an alarm, or types a question in
   the chat. The GUI sends the text, and the alarm id if there is one.
2. **GUI and Chat API.** The GUI posts the message to
   `POST /api/conversations/{id}/messages`. The Chat API answers with an SSE stream, so the trace
   fills in live. A second message to a busy conversation gets `409`.
3. **Chat API to agent loop.** The Chat API starts one run of the agent. At the start of the run
   the registry is built: the MCP client discovers the tools, and the local tools are added. The
   run's events (plan, tool calls, passages, checker result, answer) are queued and streamed.
4. **Agent and Claude API.** Each turn sends the messages and the tool schemas to the model, which
   returns the next tool call. The playbook ([`agent/playbook.py`](../apps/backend/copilot/agent/playbook.py)) tells the model to call `state_plan` first, then the tools it needs. The code does not enforce that
   order. It only fixes the evidence standard, the turn and tool-call limits and the time limit.
5. **Agent and tool registry.** The loop passes each tool call to the registry. The registry
   checks the arguments against the tool's JSON Schema, then routes the call. Every result gets an
   evidence id in the ledger.
6. **Registry to the two sources.**
   - *Alarm data (red path):* the registry calls the MCP client, which calls the MCP server over
     streamable HTTP with a bearer token. The MCP server calls the Alarm API with its own token,
     retries on timeouts, `429` and `5xx`, and returns the typed result with the raw request and
     response records for the GUI inspector.
   - *Manuals:* `search_procedures` calls the retriever, which searches the hybrid index the
     ingestion pipeline built offline. Each passage comes back with its document, section, revision
     and score, wrapped as untrusted data.
7. **Agent to checker.** When the model calls `submit_answer`, the loop validates the card and
   runs the checker. If a check fails, the issues go back to the model once more. If the second
   try fails too, `sanitize` removes anything that cites evidence that was never retrieved, and the
   status becomes `partial`.
8. **Checker to Chat API.** The checked answer goes out as the final events. The GUI shows the
   answer in the ISA-18.2 shape (what we saw, likely cause, consequence, actions, evidence), the
   document citations and the full tool trace.

The run events are defined in
[`connectors/contracts/contracts/events.py`](../connectors/contracts/contracts/events.py) and the
answer card in [`answer.py`](../connectors/contracts/contracts/answer.py).

## Trace ids

One run has one `trace_id`. It travels through every hop, so a log line anywhere can be tied to the
answer that caused it.

| Hop | How the ids travel |
|---|---|
| GUI to Chat API | The GUI does not send a `trace_id`. The Chat API takes an incoming one if present, otherwise creates one, and returns it in the `trace_id` response header and in every event |
| Backend to MCP server | In the MCP request `_meta`: `trace_id`, `conversation_id`, `client_id` |
| Backend to retrieval service | HTTP headers `trace_id`, `x-client-id`, `x-metadata-tag` |
| MCP server to Alarm API | The same three headers, literally `trace_id`, `x-client-id`, `x-metadata-tag` |
| Logging | The trace middleware (simulator, Chat API, retrieval) binds the ids to each log line and echoes them on the response. The MCP server has no such middleware: it reads the ids from `_meta` or headers and logs them on every `tool_call` line |

The code is in [`agent/registry.py`](../apps/backend/copilot/agent/registry.py) (`RunContext`),
[`alarm_mcp/trace.py`](../mcp-servers/alarm-management/alarm_mcp/trace.py) and
[`connectors/obs/obs/asgi.py`](../connectors/obs/obs/asgi.py). The MCP server only forwards short,
safe tokens, because the values come from the caller.

## Reusable connectors and typed contracts

These live outside the app so another agent could reuse them:

- [`connectors/toolsources`](../connectors/toolsources): the MCP client, the retrieval client and
  the shared `ToolDef` and `ToolOutcome` types. Every source returns the same outcome shape.
- [`connectors/contracts`](../connectors/contracts): the run events and the answer card, as
  Pydantic models.
- [`connectors/obs`](../connectors/obs): logging setup and the trace middleware (used by the simulator, the Chat API and retrieval).

The GUI types are generated, not written by hand:

1. [`scripts/export_schemas.py`](../scripts/export_schemas.py) exports the models as one JSON
   Schema, `apps/frontend/src/api/contracts.schema.json`.
2. `npm run gen:types` in `apps/frontend` turns it into `src/api/contracts.ts`.
3. Drift is caught twice. [`tests/unit/test_schema_export.py`](../tests/unit/test_schema_export.py)
   fails if the committed schema is stale. `npm run check:types` fails if `contracts.ts` is not
   what the schema generates.

The GUI tests replay event streams captured from the real backend app with a scripted model
([`tests/gui`](../tests/gui)). They need no API key.

## Degraded paths

The run does not stop when a source is down. It says what is missing.

- **MCP server down.** Tool discovery fails, so the registry is built from the local tools only.
  The run starts with a `ToolsDiscovered` event that says it is degraded, and the GUI shows that.
  The model can still search the manuals. The answer can be at most `partial`, with the gap listed.
- **Retrieval service down.** `search_procedures` returns an error outcome that tells the model to
  continue without procedures and list that as a gap. The checker requires every failed tool to be
  named in `gaps`, and a `complete` status is not allowed.
- **One MCP tool fails.** The Alarm API errors come back as a failed result that keeps the raw
  records, so the inspector shows the failed and retried calls too. The same gap rules apply.
- **Limits.** If the turn limit, tool-call limit or deadline is reached, the loop asks the model to
  submit what it has as `partial`. If the model call itself fails, the run ends with an error event.

The tests for these paths are in [`tests/unit/backend`](../tests/unit/backend).

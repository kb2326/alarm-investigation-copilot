# alarm-management MCP server

An MCP server, built on the official `mcp` Python SDK 2.3.0 (`MCPServer`), that exposes the
Alarm Management API as **12 read-only tools**. The copilot reaches the Alarm API only through
this server.

- **Transport:** stateless streamable HTTP with JSON responses, at `http://<host>:<port>/mcp`.
- **Health:** `GET /healthz` returns `{"status": "ok"}` and needs no auth.
- **Tools:** full reference in [`docs/mcp-tool-catalog.md`](../../docs/mcp-tool-catalog.md).

## Run it on its own

From the repo root, with the Alarm API simulator running (`make sim`, port 8000):

```bash
export MCP_SERVER_TOKEN=change-me-local-mcp-token   # required; callers must send it
uv run python -m alarm_mcp                          # or: make mcp
curl http://127.0.0.1:9000/healthz                  # {"status":"ok"}
```

Without `MCP_SERVER_TOKEN` the server refuses to start. Every path except `/healthz` answers
`401` unless the request carries `Authorization: Bearer <MCP_SERVER_TOKEN>`.

## Configuration

All values come from environment variables (or `.env`, see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `ALARM_API_BASE_URL` | `http://localhost:8000` | Where the Alarm API lives |
| `ALARM_API_TOKEN` | `demo-token` | Bearer token the server sends to the Alarm API. Never returned or logged |
| `ALARM_API_TIMEOUT_S` | `10` | Timeout per Alarm API request, in seconds |
| `ALARM_API_MAX_ATTEMPTS` | `3` | Total attempts on a timeout, connection error, 429 or 5xx (1–5) |
| `MCP_SERVER_TOKEN` | *(required)* | Token callers must send as `Authorization: Bearer …` |
| `MCP_HOST` | `127.0.0.1` | Bind address (`0.0.0.0` in a container) |
| `MCP_PORT` | `9000` | Port |
| `MCP_ALLOWED_HOSTS` | `localhost:*,127.0.0.1:*` | `Host` headers accepted (DNS-rebinding protection); `host:*` means any port |
| `LOG_LEVEL` | `INFO` | JSON log level |

## Connect a client

**Claude Code:**

```bash
claude mcp add --transport http alarm-management http://localhost:9000/mcp \
  --header "Authorization: Bearer $MCP_SERVER_TOKEN"
```

**MCP Inspector:**
1. Run `npx @modelcontextprotocol/inspector`.
2. Choose the "Streamable HTTP" transport with URL `http://localhost:9000/mcp`.
3. Add an `Authorization: Bearer …` header.

**Python (as the backend does):**

```python
import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"})
async with Client(streamable_http_client("http://localhost:9000/mcp", http_client=http)) as c:
    tools = await c.list_tools()
    result = await c.call_tool(
        "search_assets",
        {"query": "Boiler Feed Pump 101"},
        meta={"trace_id": "t-1", "conversation_id": "c-1", "client_id": "backend"},
    )
```

## What the server handles

| Concern | How |
|---|---|
| Validation | Typed inputs: the SDK rejects bad arguments before the handler runs. The handler checks time windows. The output is validated against each tool's published output schema |
| Auth | The service token is checked at the door. The Alarm API token is added server-side and never exposed |
| Errors | Upstream errors become readable `is_error` results that say what to do next (see the catalogue) |
| Timeouts and retries | 10 s timeout. Retries only on timeouts, connection errors, 429 and 5xx: waits of 0.5 s then 1 s with jitter, honouring `Retry-After` (capped at 10 s) |
| Trace | `_meta` `trace_id`, `conversation_id` and `client_id` (or the HTTP headers) become the upstream headers `trace_id`, `x-client-id` and `x-metadata-tag` |
| Pagination | `list_alarms` follows pages up to `max_items` (at most 10 pages per call) and reports `total_items`, `returned` and `truncated` |
| Bounded calls | Each tool call has a 60 s deadline, retries and pages included. Unexpected failures still return a traced `is_error` result |
| Raw record | Each result's `_meta.upstream` lists every upstream request (method, path, query, body, status, timing, attempts, response headers). It never includes credentials |
| Logging | Every stdout line is JSON, including uvicorn and SDK lines. One `tool_call` line per call that reaches the handler: tool, trace ids, outcome, error kind, duration, attempts, upstream status. Calls the SDK rejects for bad arguments are logged by the SDK. Secret-looking keys are redacted |

## Tests

```bash
uv run pytest tests/unit/mcp tests/integration/mcp -q
```

- **Unit:** the upstream client (retries, backoff, `Retry-After`, error kinds), trace
  sanitising, and the tool pipeline (error texts, upstream records, one log event per call).
- **Integration:** every tool against the real simulator in process; the tool surface and the
  catalogue; end to end over HTTP with both services in uvicorn (trace propagation, retries on an
  injected fault, a scan for leaked secrets).

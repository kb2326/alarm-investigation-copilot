import { apiBaseUrl } from "./config";
import type { AlarmListOut, ToolsResponse } from "./contracts";
import type { RunEventT } from "./events";
import { parseSse } from "./sse";

/** Body of GET /api/health (apps/backend/copilot/api/app.py). */
export interface Health {
  status: string;
  llm: { provider: string; model: string; configured: boolean };
  mcp: { reachable: boolean; tools: number };
  retrieval: { ready: boolean };
}

/** A failed API call. `status` is 0 and `code` is "network" when no response arrived. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly traceId: string;

  constructor(status: number, code: string, message: string, traceId = "") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.traceId = traceId;
  }
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl()}${path}`, init);
  } catch (cause) {
    // An abort is the caller's doing, not a network fault; let it through untouched.
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    const message = cause instanceof Error ? cause.message : "network error";
    throw new ApiError(0, "network", message);
  }
  if (response.ok) return response;
  let code = `http_${response.status}`;
  let message = response.statusText || code;
  let traceId = response.headers.get("trace_id") ?? "";
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string; trace_id?: string };
    };
    if (body.error) {
      code = body.error.code ?? code;
      message = body.error.message ?? message;
      traceId = body.error.trace_id ?? traceId;
    }
  } catch {
    // Not a JSON envelope (a proxy error page, say): keep the http_<status> fallback.
  }
  throw new ApiError(response.status, code, message, traceId);
}

async function readJson<T>(response: Response): Promise<T> {
  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(response.status, "bad_response", "response body is not valid JSON");
  }
}

async function getJson<T>(path: string): Promise<T> {
  return readJson<T>(await send(path));
}

export const getHealth = (): Promise<Health> => getJson<Health>("/api/health");
export const getTools = (): Promise<ToolsResponse> => getJson<ToolsResponse>("/api/tools");
export const getAlarms = (): Promise<AlarmListOut> => getJson<AlarmListOut>("/api/alarms");

export async function createConversation(): Promise<string> {
  const response = await send("/api/conversations", { method: "POST" });
  return (await readJson<{ conversation_id: string }>(response)).conversation_id;
}

/**
 * POST a message and yield the run events as they arrive. Throws ApiError on a non-2xx status
 * before any event. Frames whose data is not valid JSON are skipped. A read failure other than an abort throws ApiError(0, "network"). Aborting `signal` ends
 * the stream by throwing the signal's AbortError to the caller.
 */
export async function* streamMessage(
  conversationId: string,
  body: { text: string; alarm_id?: string },
  signal: AbortSignal,
): AsyncGenerator<RunEventT> {
  const response = await send(`/api/conversations/${encodeURIComponent(conversationId)}/messages`, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.body) throw new ApiError(response.status, "no_body", "response has no body");
  const reader = response.body.getReader();
  const stop = () => void reader.cancel(signal.reason).catch(() => undefined);
  signal.addEventListener("abort", stop, { once: true });
  const decoder = new TextDecoder();
  async function* texts(): AsyncGenerator<string> {
    for (;;) {
      let chunk: ReadableStreamReadResult<Uint8Array>;
      try {
        chunk = await reader.read();
      } catch (cause) {
        signal.throwIfAborted();
        const message = cause instanceof Error ? cause.message : "connection lost";
        throw new ApiError(0, "network", message);
      }
      signal.throwIfAborted();
      if (chunk.done) {
        const rest = decoder.decode();
        if (rest) yield rest;
        return;
      }
      yield decoder.decode(chunk.value, { stream: true });
    }
  }
  try {
    for await (const frame of parseSse(texts())) {
      let event: RunEventT;
      try {
        event = JSON.parse(frame.data) as RunEventT;
      } catch {
        continue; // unparseable frame: skip rather than break the stream
      }
      yield event;
    }
  } finally {
    signal.removeEventListener("abort", stop);
    void reader.cancel().catch(() => undefined);
  }
}

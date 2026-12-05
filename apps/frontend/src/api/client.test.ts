import {
  ApiError,
  createConversation,
  getAlarms,
  getHealth,
  getTools,
  streamMessage,
} from "./client";
import type { RunEventT } from "./events";

const enc = new TextEncoder();

function sseResponse(frames: string[], status = 200): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const f of frames) controller.enqueue(enc.encode(f));
      controller.close();
    },
  });
  return new Response(body, { status, headers: { "content-type": "text/event-stream" } });
}

function envelope(status: number, code: string, message = "boom"): Response {
  return new Response(JSON.stringify({ error: { code, message, trace_id: "t-1", details: {} } }), {
    status,
    headers: { "content-type": "application/json", trace_id: "t-1" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.__APP_CONFIG__ = undefined;
});

describe("REST client", () => {
  it("409 envelope becomes ApiError busy", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(envelope(409, "busy")));
    const err = await getHealth().catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: "busy", traceId: "t-1", message: "boom" });
  });

  it("503 llm_not_configured", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(envelope(503, "llm_not_configured")));
    await expect(createConversation()).rejects.toMatchObject({
      status: 503,
      code: "llm_not_configured",
    });
  });

  it("falls back to http_<status> when the body is not an envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>", { status: 502 })));
    await expect(getTools()).rejects.toMatchObject({ status: 502, code: "http_502" });
  });

  it("network failure is status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(getAlarms()).rejects.toMatchObject({ status: 0, code: "network" });
  });

  it("a 2xx with a non-JSON body is bad_response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>", { status: 200 })));
    await expect(getTools()).rejects.toMatchObject({ status: 200, code: "bad_response" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("nope", { status: 201 })));
    await expect(createConversation()).rejects.toMatchObject({ status: 201, code: "bad_response" });
  });

  it("uses apiBaseUrl prefix", async () => {
    window.__APP_CONFIG__ = { apiBaseUrl: "http://api.test/" };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(Response.json({ conversation_id: "c1" }))
      .mockResolvedValueOnce(Response.json({ tools: [] }));
    vi.stubGlobal("fetch", fetchMock);
    expect(await createConversation()).toBe("c1");
    await getTools();
    expect(fetchMock.mock.calls[0]?.[0]).toBe("http://api.test/api/conversations");
    expect((fetchMock.mock.calls[0]?.[1] as RequestInit).method).toBe("POST");
    expect(fetchMock.mock.calls[1]?.[0]).toBe("http://api.test/api/tools");
  });
});

describe("streamMessage", () => {
  const frames = [
    'event: run_started\ndata: {"type":"run_started","seq":1}\n\n',
    "event: bad\ndata: not-json\n\n",
    'event: run_finished\ndata: {"type":"run_finished","seq":2}\n\n',
  ];

  it("yields typed events in order, skipping unparseable frames", async () => {
    const fetchMock = vi.fn().mockResolvedValue(sseResponse(frames));
    vi.stubGlobal("fetch", fetchMock);
    const got: RunEventT[] = [];
    const ctl = new AbortController();
    for await (const e of streamMessage("c1", { text: "hi", alarm_id: "A1" }, ctl.signal)) {
      got.push(e);
    }
    expect(got.map((e) => e.type)).toEqual(["run_started", "run_finished"]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/conversations/c1/messages");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ text: "hi", alarm_id: "A1" });
    expect(init.signal).toBe(ctl.signal);
  });

  it("throws ApiError on a non-2xx status before streaming", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(envelope(409, "busy")));
    const gen = streamMessage("c1", { text: "hi" }, new AbortController().signal);
    await expect(gen.next()).rejects.toMatchObject({ status: 409, code: "busy" });
  });

  it("a mid-stream read failure is ApiError network", async () => {
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(enc.encode(frames[0] ?? ""));
      },
      pull() {
        throw new TypeError("connection reset");
      },
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body)));
    const gen = streamMessage("c1", { text: "hi" }, new AbortController().signal);
    expect((await gen.next()).value).toMatchObject({ type: "run_started" });
    await expect(gen.next()).rejects.toMatchObject({ status: 0, code: "network" });
  });

  it("propagates AbortError when aborted mid-stream", async () => {
    const ctl = new AbortController();
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(enc.encode(frames[0] ?? ""));
      },
    });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body)));
    const gen = streamMessage("c1", { text: "hi" }, ctl.signal);
    expect((await gen.next()).value).toMatchObject({ type: "run_started" });
    ctl.abort();
    await expect(gen.next()).rejects.toMatchObject({ name: "AbortError" });
  });
});

import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as client from "../api/client";
import type { RunEventT } from "../api/events";
import { makeAlarm } from "../test/alarms";
import happy from "../test/fixtures/happy.json";
import { useConversation } from "./useConversation";

const happyEvents = happy as unknown as RunEventT[];

async function* stream(events: RunEventT[]): AsyncGenerator<RunEventT> {
  for (const event of events) yield event;
}

beforeEach(() => {
  vi.spyOn(client, "createConversation").mockResolvedValue("conv-1");
});
afterEach(() => vi.restoreAllMocks());

describe("useConversation", () => {
  it("investigate posts the exact message text and alarm_id in a new conversation", async () => {
    const spy = vi.spyOn(client, "streamMessage").mockImplementation(() => stream(happyEvents));
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.investigate(makeAlarm()));
    expect(client.createConversation).toHaveBeenCalledTimes(1);
    expect(spy).toHaveBeenCalledTimes(1);
    const [id, body] = spy.mock.calls[0]!;
    expect(id).toBe("conv-1");
    expect(body).toEqual({
      text: "Investigate alarm ALM-000101: Discharge Pressure Low on BFP-101",
      alarm_id: "ALM-000101",
    });
    expect(result.current.state.runs).toHaveLength(1);
    expect(result.current.state.runs[0]!.status).not.toBe("running");
  });

  it("send creates a conversation on first use and reuses it after", async () => {
    const spy = vi.spyOn(client, "streamMessage").mockImplementation(() => stream(happyEvents));
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.send("first"));
    await act(() => result.current.send("second"));
    expect(client.createConversation).toHaveBeenCalledTimes(1);
    expect(spy.mock.calls.map(([id]) => id)).toEqual(["conv-1", "conv-1"]);
    expect(spy.mock.calls[1]![1]).toEqual({ text: "second", alarm_id: undefined });
  });

  it("is busy during the stream and not busy after", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    vi.spyOn(client, "streamMessage").mockImplementation(async function* () {
      yield happyEvents[0]!;
      await gate;
      yield* happyEvents.slice(1);
    });
    const { result } = renderHook(() => useConversation());
    let done!: Promise<void>;
    act(() => {
      done = result.current.send("hello");
    });
    await waitFor(() => expect(result.current.busy).toBe(true));
    expect(result.current.state.runs[0]!.status).toBe("running");
    release();
    await act(() => done);
    expect(result.current.busy).toBe(false);
  });

  it("fails the run with Connection lost when the stream ends without run_finished", async () => {
    vi.spyOn(client, "streamMessage").mockImplementation(() => stream(happyEvents.slice(0, 3)));
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.send("hello"));
    const run = result.current.state.runs[0]!;
    expect(run.status).toBe("failed");
    expect(run.error?.message).toMatch(/^Connection lost/);
    expect(result.current.busy).toBe(false);
  });

  it.each([
    [new client.ApiError(409, "busy", "server busy"), "Still answering the previous message"],
    [
      new client.ApiError(503, "llm_not_configured", "no key"),
      "The copilot needs an LLM API key (LLM_API_KEY)",
    ],
    [new client.ApiError(0, "network", "fetch failed"), "Backend unreachable"],
    [new client.ApiError(500, "internal", "Boom happened"), "Boom happened"],
  ])("maps %s to the text the user sees", async (error, message) => {
    // eslint-disable-next-line require-yield
    vi.spyOn(client, "streamMessage").mockImplementation(async function* () {
      throw error;
    });
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.send("hello"));
    const run = result.current.state.runs[0]!;
    expect(run.status).toBe("failed");
    expect(run.error?.message).toBe(message);
    expect(result.current.busy).toBe(false);
  });

  it("shows Backend unreachable when the conversation cannot be created", async () => {
    vi.spyOn(client, "createConversation").mockRejectedValue(
      new client.ApiError(0, "network", "x"),
    );
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.investigate(makeAlarm()));
    expect(result.current.state.runs[0]!.error?.message).toBe("Backend unreachable");
    expect(result.current.busy).toBe(false);
  });

  it("retry re-sends the same text and alarm_id in the same conversation", async () => {
    const spy = vi
      .spyOn(client, "streamMessage")
      // eslint-disable-next-line require-yield
      .mockImplementationOnce(async function* () {
        throw new client.ApiError(0, "network", "x");
      })
      .mockImplementation(() => stream(happyEvents));
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.investigate(makeAlarm()));
    await act(() => result.current.retry());
    expect(spy).toHaveBeenCalledTimes(2);
    expect(spy.mock.calls[1]![0]).toBe("conv-1");
    expect(spy.mock.calls[1]![1]).toEqual(spy.mock.calls[0]![1]);
    expect(client.createConversation).toHaveBeenCalledTimes(1);
  });

  it("aborts the stream on unmount", async () => {
    let signal!: AbortSignal;
    vi.spyOn(client, "streamMessage").mockImplementation(async function* (_id, _body, s) {
      signal = s;
      yield happyEvents[0]!;
      await new Promise(() => {});
    });
    const { result, unmount } = renderHook(() => useConversation());
    act(() => {
      void result.current.send("hello");
    });
    await waitFor(() => expect(signal).toBeDefined());
    unmount();
    expect(signal.aborted).toBe(true);
  });

  it("aborts the running stream on reset and clears the runs", async () => {
    let signal!: AbortSignal;
    vi.spyOn(client, "streamMessage").mockImplementation(async function* (_id, _body, s) {
      signal = s;
      yield happyEvents[0]!;
      await new Promise(() => {});
    });
    const { result } = renderHook(() => useConversation());
    act(() => {
      void result.current.send("hello");
    });
    await waitFor(() => expect(result.current.busy).toBe(true));
    act(() => result.current.reset());
    expect(signal.aborted).toBe(true);
    expect(result.current.state.runs).toHaveLength(0);
    expect(result.current.busy).toBe(false);
  });

  it("ignores send and investigate while a run is in flight (one run only)", async () => {
    const spy = vi.spyOn(client, "streamMessage").mockImplementation(async function* () {
      yield happyEvents[0]!;
      await new Promise(() => {});
    });
    const { result } = renderHook(() => useConversation());
    act(() => {
      void result.current.investigate(makeAlarm());
      void result.current.investigate(makeAlarm());
      void result.current.send("again");
    });
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(1));
    expect(client.createConversation).toHaveBeenCalledTimes(1);
    expect(result.current.state.runs).toHaveLength(1);
  });

  it("does not resurrect the conversation when reset happens during createConversation", async () => {
    let resolveCreate!: (id: string) => void;
    vi.mocked(client.createConversation).mockImplementationOnce(
      () => new Promise<string>((resolve) => (resolveCreate = resolve)),
    );
    const spy = vi.spyOn(client, "streamMessage").mockImplementation(() => stream(happyEvents));
    const { result } = renderHook(() => useConversation());
    let first!: Promise<void>;
    act(() => {
      first = result.current.send("hello");
    });
    act(() => result.current.reset());
    resolveCreate("old-conv");
    await act(() => first);
    expect(spy).not.toHaveBeenCalled();
    expect(result.current.state.runs).toHaveLength(0);
    await act(() => result.current.send("next"));
    expect(client.createConversation).toHaveBeenCalledTimes(2);
    expect(spy.mock.calls[0]![0]).toBe("conv-1");
  });

  it("does not mark the run failed when aborted just as the stream closes", async () => {
    vi.spyOn(client, "streamMessage").mockImplementation(async function* (_id, _body, s) {
      yield happyEvents[0]!;
      Object.defineProperty(s, "aborted", { value: true });
    });
    const { result } = renderHook(() => useConversation());
    await act(() => result.current.send("hello"));
    expect(result.current.state.runs[0]!.error).toBeUndefined();
  });
});

import { describe, expect, it } from "vitest";
import type { RunEventT } from "../api/events";
import happy from "../test/fixtures/happy.json";
import followUp from "../test/fixtures/follow-up.json";
import toolError from "../test/fixtures/tool-error.json";
import { toolLabel } from "./labels";
import {
  conversationReducer,
  errorCount,
  findEvidence,
  progressText,
  traceCount,
  type ConversationState,
  type RunState,
} from "./runReducer";

const RUN = "run-1";
let seq = 0;
function ev(type: string, fields: Record<string, unknown> = {}, runId = RUN): RunEventT {
  seq += 1;
  return {
    run_id: runId,
    trace_id: "t",
    seq,
    ts: "2026-12-05T00:00:00Z",
    type,
    ...fields,
  } as unknown as RunEventT;
}

function fold(events: RunEventT[], start: ConversationState = { runs: [] }): ConversationState {
  return events.reduce((s, event) => conversationReducer(s, { type: "event", event }), start);
}

describe("conversationReducer", () => {
  it("folds a full run", () => {
    const state = fold([
      ev("run_started", { conversation_id: "c1", question: "Why?" }),
      ev("plan", { intent: "look", steps: ["a", "b"] }),
      ev("tool_call_started", {
        call_id: "k1",
        tool: "list_alarms",
        source: "mcp",
        args: { x: 1 },
      }),
      ev("tool_call_finished", {
        call_id: "k1",
        tool: "list_alarms",
        status: "ok",
        duration_ms: 12,
        attempts: 1,
        evidence_id: "E1",
        result: "r",
        upstream: [],
      }),
      ev("retrieval", {
        call_id: "k2",
        query: "q",
        filters: {},
        passages: [],
        low_confidence: false,
      }),
      ev("answer", { card: { question: "Why?" }, citations: [], checker_warnings: [] }),
      ev("run_finished", { duration_ms: 99, status: "complete" }),
    ]);
    const run = state.runs[0]!;
    expect(state.conversationId).toBe("c1");
    expect(run.status).toBe("complete");
    expect(run.question).toBe("Why?");
    expect(run.steps).toHaveLength(1);
    expect(run.steps[0]).toMatchObject({
      status: "ok",
      evidenceId: "E1",
      label: "Reading alarm history",
    });
    expect(run.plan?.steps).toEqual(["a", "b"]);
    expect(run.retrievals).toHaveLength(1);
    expect(run.answer).toBeDefined();
    expect(traceCount(run)).toBe(1);
  });

  it("error step counts and retry text", () => {
    const failed = fold([
      ev("run_started", { conversation_id: "c", question: "q" }),
      ev("tool_call_started", { call_id: "k1", tool: "list_alarms", source: "mcp", args: {} }),
      ev("tool_call_finished", {
        call_id: "k1",
        tool: "list_alarms",
        status: "error",
        duration_ms: 5,
        attempts: 3,
        evidence_id: null,
        result: "boom",
        upstream: [],
      }),
    ]).runs[0]!;
    expect(errorCount(failed)).toBe(1);

    const running: RunState = {
      runId: "r",
      question: "q",
      status: "running",
      retrievals: [],
      modelTurns: [],
      checker: [],
      steps: [
        {
          callId: "k",
          tool: "list_alarms",
          label: "Reading alarm history",
          source: "mcp",
          args: {},
          status: "running",
          attempts: 2,
        },
      ],
    };
    expect(progressText(running)).toContain("retrying (2/3)");
    expect(progressText({ ...running, steps: [] })).toBe("Planning…");
  });

  const baseRun: RunState = {
    runId: "r",
    question: "q",
    status: "running",
    retrievals: [],
    modelTurns: [],
    checker: [],
    steps: [],
  };

  it('progressText is "Planning…" before any step', () => {
    expect(progressText(baseRun)).toBe("Planning…");
  });

  it('progressText says "Reviewing the evidence…" between steps', () => {
    const run: RunState = {
      ...baseRun,
      steps: [
        {
          callId: "k",
          tool: "list_alarms",
          label: "Reading alarm history",
          source: "mcp",
          args: {},
          status: "ok",
        },
      ],
    };
    expect(progressText(run)).toBe("Reviewing the evidence…");
  });

  it("stream_closed while running fails the run with a retryable error", () => {
    const state = fold([ev("run_started", { conversation_id: "c", question: "q" })]);
    const next = conversationReducer(state, { type: "stream_closed" });
    expect(next.runs[0]).toMatchObject({
      status: "failed",
      error: { message: "Connection lost before the answer arrived", retryable: true },
    });
  });

  it("stream_closed after run_finished changes nothing", () => {
    const state = fold([
      ev("run_started", { conversation_id: "c", question: "q" }),
      ev("run_finished", { duration_ms: 1, status: "complete" }),
    ]);
    expect(conversationReducer(state, { type: "stream_closed" })).toEqual(state);
  });

  it("user_message adopts the first run_id seen", () => {
    let state = conversationReducer({ runs: [] }, { type: "user_message", question: "hi" });
    expect(state.runs[0]).toMatchObject({ question: "hi", status: "running" });
    state = fold([ev("run_started", { conversation_id: "c", question: "hi" }, "r9")], state);
    expect(state.runs).toHaveLength(1);
    expect(state.runs[0]!.runId).toBe("r9");
  });

  it("request_failed fails the pending run; reset clears runs", () => {
    let state = conversationReducer({ runs: [] }, { type: "user_message", question: "hi" });
    state = conversationReducer(state, { type: "request_failed", message: "offline" });
    expect(state.runs[0]).toMatchObject({
      status: "failed",
      error: { message: "offline", retryable: true },
    });
    expect(conversationReducer(state, { type: "reset", conversationId: "n" })).toEqual({
      conversationId: "n",
      runs: [],
    });
  });

  it("events for a second run append a new run; findEvidence finds E1 in the earlier run", () => {
    const state = fold([
      ev("run_started", { conversation_id: "c", question: "one" }, "r1"),
      ev(
        "tool_call_started",
        { call_id: "a", tool: "search_assets", source: "mcp", args: {} },
        "r1",
      ),
      ev(
        "tool_call_finished",
        {
          call_id: "a",
          tool: "search_assets",
          status: "ok",
          duration_ms: 1,
          attempts: 1,
          evidence_id: "E1",
          result: "",
          upstream: [],
        },
        "r1",
      ),
      ev("run_finished", { duration_ms: 1, status: "complete" }, "r1"),
      ev("run_started", { conversation_id: "c", question: "two" }, "r2"),
    ]);
    expect(state.runs).toHaveLength(2);
    expect(findEvidence(state, "E1")).toEqual({ runIndex: 0, kind: "step", key: "a" });
  });

  it("findEvidence matches D ids on passages and split step ids, null otherwise", () => {
    const state = fold([
      ev("run_started", { conversation_id: "c", question: "q" }),
      ev("retrieval", {
        call_id: "s",
        query: "q",
        filters: {},
        low_confidence: false,
        passages: [{ d_id: "D1" }, { d_id: "D2" }],
      }),
    ]);
    expect(findEvidence(state, "D2")).toEqual({ runIndex: 0, kind: "passage", key: "D2" });
    expect(findEvidence(state, "E99")).toBeNull();
    const withStep = fold([
      ev("tool_call_started", { call_id: "s", tool: "search_procedures", source: "rag", args: {} }),
      ev("tool_call_finished", {
        call_id: "s",
        tool: "search_procedures",
        status: "ok",
        duration_ms: 0,
        attempts: 0,
        evidence_id: "D1, D2",
        result: "",
        upstream: [],
      }),
    ]);
    expect(findEvidence(withStep, "D2")).toEqual({ runIndex: 0, kind: "step", key: "s" });
  });

  it("folds the captured happy then follow-up runs", () => {
    const state = fold([...(happy as RunEventT[]), ...(followUp as RunEventT[])]);
    expect(state.runs).toHaveLength(2);
    expect(state.runs.map((r) => r.status)).toEqual(["complete", "complete"]);
    expect(findEvidence(state, "E1")?.runIndex).toBe(0);
  });

  it("folds the captured tool-error run as partial with one error", () => {
    const run = fold(toolError as RunEventT[]).runs[0]!;
    expect(errorCount(run)).toBe(1);
    expect(run.status).toBe("partial");
  });
});

describe("reducer edge cases", () => {
  it("stream_closed keeps an existing server error", () => {
    const state = fold([
      ev("run_started", { conversation_id: "c", question: "q" }),
      ev("error", { message: "model refused", retryable: false }),
    ]);
    const next = conversationReducer(state, { type: "stream_closed" });
    expect(next.runs[0]).toMatchObject({
      status: "failed",
      error: { message: "model refused", retryable: false },
    });
  });

  it("a finished call with no start infers its source", () => {
    const fin = (call_id: string, tool: string) =>
      ev("tool_call_finished", {
        call_id,
        tool,
        status: "ok",
        duration_ms: 1,
        attempts: 1,
        evidence_id: null,
        result: "",
        upstream: [],
      });
    const run = fold([fin("a", "search_procedures"), fin("b", "list_alarms")]).runs[0]!;
    expect(run.steps.map((s) => s.source)).toEqual(["rag", "mcp"]);
  });

  it("a duplicate retrieval with the same call_id replaces the earlier one", () => {
    const retr = (query: string) =>
      ev("retrieval", { call_id: "s", query, filters: {}, passages: [], low_confidence: false });
    const run = fold([retr("first"), retr("second")]).runs[0]!;
    expect(run.retrievals).toHaveLength(1);
    expect(run.retrievals[0]!.query).toBe("second");
  });
});

describe("toolLabel", () => {
  it("unknown tool label is its name", () => {
    expect(toolLabel("mystery_tool")).toBe("mystery_tool");
    expect(toolLabel("get_alarm")).toBe("Reading the alarm");
    expect(toolLabel("constructor")).toBe("constructor");
  });
});

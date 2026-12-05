import type { Answer, CheckerResult, ModelTurn, Retrieval } from "../api/contracts";
import type { RunEventT } from "../api/events";
import { toolLabel } from "./labels";

export interface Step {
  callId: string;
  tool: string;
  label: string;
  source: "mcp" | "rag" | "agent";
  args: Record<string, unknown>;
  status: "running" | "ok" | "error";
  durationMs?: number;
  attempts?: number;
  evidenceId?: string;
  result?: string;
  upstream?: Record<string, unknown>[];
}

export interface RunState {
  runId: string;
  question: string;
  plan?: { intent: string; steps: string[] };
  steps: Step[];
  retrievals: Retrieval[];
  modelTurns: ModelTurn[];
  checker: CheckerResult[];
  answer?: Answer;
  error?: { message: string; retryable: boolean };
  status: "running" | "complete" | "partial" | "failed";
  durationMs?: number;
  toolsDegraded?: string;
}

export interface ConversationState {
  conversationId?: string;
  runs: RunState[];
}

export type Action =
  | { type: "event"; event: RunEventT }
  | { type: "user_message"; question: string }
  | { type: "stream_closed" }
  | { type: "request_failed"; message: string }
  | { type: "reset"; conversationId: string };

const newRun = (runId: string, question: string): RunState => ({
  runId,
  question,
  steps: [],
  retrievals: [],
  modelTurns: [],
  checker: [],
  status: "running",
});

function failLast(state: ConversationState, message: string): ConversationState {
  const last = state.runs[state.runs.length - 1];
  if (!last || last.status !== "running") return state;
  const failed: RunState = {
    ...last,
    status: "failed",
    error: last.error ?? { message, retryable: true },
  };
  return { ...state, runs: [...state.runs.slice(0, -1), failed] };
}

/** Apply one event to its run, leaving the run untouched for event types it does not track. */
function applyEvent(run: RunState, event: RunEventT): RunState {
  switch (event.type) {
    case "run_started":
      return { ...run, question: run.question || event.question };
    case "tools_discovered":
      return event.degraded
        ? { ...run, toolsDegraded: event.message ?? "Some tools are unavailable" }
        : run;
    case "plan":
      return { ...run, plan: { intent: event.intent, steps: event.steps } };
    case "tool_call_started": {
      const step: Step = {
        callId: event.call_id,
        tool: event.tool,
        label: toolLabel(event.tool),
        source: event.source,
        args: event.args,
        status: "running",
      };
      return { ...run, steps: [...run.steps.filter((s) => s.callId !== step.callId), step] };
    }
    case "tool_call_finished": {
      const existing = run.steps.find((s) => s.callId === event.call_id);
      const base: Step = existing ?? {
        callId: event.call_id,
        tool: event.tool,
        label: toolLabel(event.tool),
        source: event.tool === "search_procedures" ? "rag" : "mcp",
        args: {},
        status: "running",
      };
      const done: Step = {
        ...base,
        status: event.status,
        durationMs: event.duration_ms,
        attempts: event.attempts,
        evidenceId: event.evidence_id ?? undefined,
        result: event.result,
        upstream: event.upstream,
      };
      const steps = existing
        ? run.steps.map((s) => (s.callId === event.call_id ? done : s))
        : [...run.steps, done];
      return { ...run, steps };
    }
    case "retrieval":
      return {
        ...run,
        retrievals: [...run.retrievals.filter((r) => r.call_id !== event.call_id), event],
      };
    case "model_turn":
      return { ...run, modelTurns: [...run.modelTurns, event] };
    case "checker":
      return { ...run, checker: [...run.checker, event] };
    case "answer":
      return { ...run, answer: event };
    case "error":
      return { ...run, error: { message: event.message, retryable: event.retryable } };
    case "run_finished":
      return { ...run, status: event.status, durationMs: event.duration_ms };
  }
}

function reduceEvent(state: ConversationState, event: RunEventT): ConversationState {
  let runs = state.runs;
  let index = runs.findIndex((r) => r.runId === event.run_id);
  if (index === -1) {
    const last = runs[runs.length - 1];
    if (last && last.runId === "") {
      index = runs.length - 1;
      runs = [...runs.slice(0, -1), { ...last, runId: event.run_id }];
    } else {
      runs = [...runs, newRun(event.run_id, "")];
      index = runs.length - 1;
    }
  }
  const updated = applyEvent(runs[index]!, event);
  const next = runs.map((r, i) => (i === index ? updated : r));
  const conversationId =
    event.type === "run_started" ? event.conversation_id : state.conversationId;
  return { ...state, conversationId, runs: next };
}

export function conversationReducer(state: ConversationState, action: Action): ConversationState {
  switch (action.type) {
    case "event":
      return reduceEvent(state, action.event);
    case "user_message":
      return { ...state, runs: [...state.runs, newRun("", action.question)] };
    case "stream_closed":
      return failLast(state, "Connection lost before the answer arrived");
    case "request_failed":
      return failLast(state, action.message);
    case "reset":
      return { conversationId: action.conversationId, runs: [] };
  }
}

export function progressText(run: RunState): string {
  const running = [...run.steps].reverse().find((s) => s.status === "running");
  if (!running) return run.steps.length === 0 ? "Planning…" : "Reviewing the evidence…";
  const retry = (running.attempts ?? 0) > 1 ? ` — retrying (${running.attempts}/3)` : "";
  return `${running.label}${retry}`;
}

export const traceCount = (run: RunState): number =>
  run.steps.length + run.modelTurns.length + run.checker.length;

export const errorCount = (run: RunState): number =>
  run.steps.filter((s) => s.status === "error").length;

export interface EvidenceRef {
  runIndex: number;
  kind: "step" | "passage";
  key: string;
}

/** Locate an evidence id (E# on a step, D# on a passage or a step's id list), newest run first. */
export function findEvidence(state: ConversationState, id: string): EvidenceRef | null {
  for (let runIndex = state.runs.length - 1; runIndex >= 0; runIndex--) {
    const run = state.runs[runIndex]!;
    if (id.startsWith("D")) {
      for (const retrieval of run.retrievals) {
        const passage = retrieval.passages.find((p) => p.d_id === id);
        if (passage) return { runIndex, kind: "passage", key: passage.d_id };
      }
    }
    const step = run.steps.find((s) => s.evidenceId?.split(", ").includes(id));
    if (step) return { runIndex, kind: "step", key: step.callId };
  }
  return null;
}

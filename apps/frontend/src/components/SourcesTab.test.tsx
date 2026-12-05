import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RunEventT } from "../api/events";
import { conversationReducer, type ConversationState } from "../state/runReducer";
import happy from "../test/fixtures/happy.json";
import toolError from "../test/fixtures/tool-error.json";
import { SourcesTab } from "./SourcesTab";

function fold(events: unknown[]): ConversationState {
  let state: ConversationState = { runs: [] };
  for (const event of events) {
    state = conversationReducer(state, { type: "event", event: event as RunEventT });
  }
  return state;
}

describe("SourcesTab", () => {
  it("groups passages under their query with doc id, revision, score and excerpt", () => {
    const state = fold(happy);
    const retrieval = state.runs[0]!.retrievals[0]!;
    const first = retrieval.passages[0]!;
    render(<SourcesTab state={state} target={null} />);
    expect(screen.getByRole("heading", { name: `Search: ${retrieval.query}` })).toBeInTheDocument();
    const item = document.getElementById(`passage-${first.d_id}`)!;
    expect(within(item).getByText(first.d_id)).toBeInTheDocument();
    expect(within(item).getByText(first.doc_id)).toBeInTheDocument();
    expect(item).toHaveTextContent(`revision ${first.revision}`);
    expect(item).toHaveTextContent(`score ${first.score.toFixed(2)}`);
    expect(item).toHaveTextContent(first.excerpt.slice(0, 30));
  });

  it("shows the low-confidence note", () => {
    const state = fold(happy);
    const run = state.runs[0]!;
    const retrievals = run.retrievals.map((r) => ({ ...r, low_confidence: true }));
    render(<SourcesTab state={{ ...state, runs: [{ ...run, retrievals }] }} target={null} />);
    expect(screen.getByText("Low confidence: weak matches")).toBeInTheDocument();
  });

  it("flags a suspicious passage and shows its text as plain text", () => {
    const state = fold(happy);
    render(<SourcesTab state={state} target={null} />);
    expect(screen.getAllByText(/Suspicious:/)).toHaveLength(1);
    const d2 = document.getElementById("passage-D2")!;
    expect(d2).toHaveTextContent("Suspicious:");
    expect(d2.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    expect(d2.textContent).not.toContain("⚠");
  });

  it("highlights every passage of a document when the target is a doc id", () => {
    const state = fold(happy);
    const doc = state.runs[0]!.retrievals[0]!.passages[0]!.doc_id;
    const expected = state.runs[0]!.retrievals.flatMap((r) => r.passages).filter(
      (p) => p.doc_id === doc,
    ).length;
    render(<SourcesTab state={state} target={{ tab: "sources", key: doc }} />);
    expect(document.querySelectorAll('[data-highlight="true"]')).toHaveLength(expected);
  });

  it("shows the empty state", () => {
    render(<SourcesTab state={fold(toolError)} target={null} />);
    expect(screen.getByText("No documents retrieved in this conversation")).toBeInTheDocument();
  });
});

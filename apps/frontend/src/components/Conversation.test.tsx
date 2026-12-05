import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Answer } from "../api/contracts";
import type { ConversationState, RunState } from "../state/runReducer";
import { Conversation } from "./Conversation";

function run(overrides: Partial<RunState> = {}): RunState {
  return {
    runId: "r1",
    question: "Why is BFP-101 tripping?",
    steps: [],
    retrievals: [],
    modelTurns: [],
    checker: [],
    status: "running",
    ...overrides,
  };
}

function answerWith(card: Partial<Answer["card"]>): Answer {
  return {
    card: {
      status: "complete",
      question: "q",
      asset: null,
      what_we_saw: "Strainer fouling seen",
      alarm_summary: null,
      likely_causes: [],
      consequence: null,
      recommended_actions: [],
      consistency: [],
      procedures: [],
      gaps: [],
      clarifying_question: null,
      ...card,
    },
    citations: [],
    checker_warnings: [],
  } as unknown as Answer;
}

function setup(state: ConversationState, busy = false) {
  const handlers = {
    onSend: vi.fn(),
    onRetry: vi.fn(),
    onReset: vi.fn(),
    onOpenTrace: vi.fn(),
  };
  render(<Conversation state={state} busy={busy} {...handlers} />);
  return handlers;
}

describe("Conversation", () => {
  it("shows the first-visit hint when there are no runs", () => {
    setup({ runs: [] });
    expect(
      screen.getByText("Pick an alarm and press Investigate, or ask a question"),
    ).toBeInTheDocument();
  });

  it("shows the question and the progress block while running", () => {
    setup({ runs: [run()] }, true);
    expect(screen.getByText("Why is BFP-101 tripping?")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    expect(screen.queryByText("Pick an alarm and press Investigate, or ask a question")).toBeNull();
  });

  it("shows the answer instead of progress when the run is done", () => {
    setup({ runs: [run({ status: "complete", answer: answerWith({}) })] });
    expect(screen.getByText("Strainer fouling seen")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  it("announces Answer ready in a persistent live region", () => {
    const answer = answerWith({});
    const { container } = render(
      <Conversation
        state={{ runs: [run({ status: "complete", answer })] }}
        busy={false}
        onSend={() => {}}
        onRetry={() => {}}
        onReset={() => {}}
        onOpenTrace={() => {}}
      />,
    );
    expect(container.querySelectorAll("[aria-live='polite']")).toHaveLength(1);
    expect(container.querySelector("[aria-live='polite']")).toHaveTextContent("Answer ready");
  });

  it("focuses the composer when the answer needs clarification", () => {
    const answer = answerWith({
      status: "needs_clarification",
      clarifying_question: "Which pump do you mean?",
    });
    setup({ runs: [run({ status: "complete", answer })] });
    expect(screen.getByText("Which pump do you mean?")).toBeInTheDocument();
    expect(screen.getByLabelText("Ask a follow-up")).toHaveFocus();
  });

  it("shows the error with Retry that re-sends", async () => {
    const h = setup({
      runs: [run({ status: "failed", error: { message: "Backend unreachable", retryable: true } })],
    });
    expect(screen.getByText("Backend unreachable")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(h.onRetry).toHaveBeenCalledTimes(1);
  });

  it("offers Retry only on the last run", () => {
    setup({
      runs: [
        run({ runId: "r1", status: "failed", error: { message: "first failed", retryable: true } }),
        run({
          runId: "r2",
          status: "failed",
          error: { message: "second failed", retryable: true },
        }),
      ],
    });
    expect(screen.getByText("first failed")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Retry" })).toHaveLength(1);
  });

  it("hides Retry when the error is not retryable", () => {
    setup({
      runs: [run({ status: "failed", error: { message: "model refused", retryable: false } })],
    });
    expect(screen.getByText("model refused")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });

  it("sends the composer text and clears it", async () => {
    const h = setup({ runs: [] });
    const box = screen.getByLabelText("Ask a follow-up");
    await userEvent.type(box, "what about BFP-102?");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(h.onSend).toHaveBeenCalledWith("what about BFP-102?");
    expect(box).toHaveValue("");
  });

  it("does not send an empty message", async () => {
    const h = setup({ runs: [] });
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(h.onSend).not.toHaveBeenCalled();
  });

  it("disables the composer and Send while busy", () => {
    setup({ runs: [run()] }, true);
    expect(screen.getByLabelText("Ask a follow-up")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });

  it("New investigation resets", async () => {
    const h = setup({ runs: [run({ status: "complete" })] });
    await userEvent.click(screen.getByRole("button", { name: "New investigation" }));
    expect(h.onReset).toHaveBeenCalledTimes(1);
  });
});

describe("Conversation plan line", () => {
  it("keeps the plan line above the answer after the run finishes", async () => {
    const answer = answerWith({});
    setup({
      runs: [
        run({
          status: "complete",
          answer,
          plan: { intent: "check the pump", steps: ["read alarms", "find procedure"] },
        }),
      ],
    });
    const toggle = screen.getByRole("button", { name: /Plan: check the pump \(2 steps\)/ });
    await userEvent.click(toggle);
    expect(screen.getByText("read alarms")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });
});

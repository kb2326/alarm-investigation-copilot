import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Answer } from "../api/contracts";
import type { RunEventT } from "../api/events";
import { conversationReducer, traceCount, type ConversationState } from "../state/runReducer";
import followUp from "../test/fixtures/follow-up.json";
import happy from "../test/fixtures/happy.json";
import toolError from "../test/fixtures/tool-error.json";
import { AnswerCard } from "./AnswerCard";

function fold(events: unknown[]): ConversationState {
  let state: ConversationState = { runs: [] };
  for (const event of events) {
    state = conversationReducer(state, { type: "event", event: event as RunEventT });
  }
  return state;
}

function setup(state: ConversationState, runIndex = state.runs.length - 1) {
  const onOpenTrace = vi.fn();
  const run = state.runs[runIndex]!;
  render(
    <AnswerCard run={run} runIndex={runIndex} conversation={state} onOpenTrace={onOpenTrace} />,
  );
  return { onOpenTrace, run };
}

/** Rebuild the conversation with the answer card edited by `edit`. */
function withCard(
  state: ConversationState,
  edit: (card: Answer["card"]) => Partial<Answer["card"]>,
): ConversationState {
  const run = state.runs[0]!;
  const answer = run.answer!;
  return {
    ...state,
    runs: [{ ...run, answer: { ...answer, card: { ...answer.card, ...edit(answer.card) } } }],
  };
}

const headings = () => screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);

describe("AnswerCard", () => {
  it("renders sections in the spec order", () => {
    setup(fold(happy));
    expect(headings()).toEqual([
      "What we saw",
      "Alarm summary",
      "Likely causes",
      "Consequence",
      "Recommended actions",
      "API vs procedure",
      "Procedures",
    ]);
  });

  it("puts gaps after procedures", () => {
    setup(withCard(fold(happy), () => ({ gaps: ["Alarm history unavailable"] })));
    expect(headings().slice(-2)).toEqual(["Procedures", "Gaps"]);
    expect(screen.getByText("Alarm history unavailable")).toBeInTheDocument();
  });

  it("shows the conflict block with its verdict text and both sides", () => {
    setup(fold(happy));
    expect(screen.getByText("Procedure governs; the operator decides")).toBeInTheDocument();
    expect(screen.getByText("Acknowledge, monitor, notify the supervisor")).toBeInTheDocument();
    expect(
      screen.getByText("Clean the strainer after three recurrences in 24 hours"),
    ).toBeInTheDocument();
  });

  it("groups actions under the three urgency headings with basis tags", () => {
    setup(fold(happy));
    const actions = screen.getByRole("region", { name: "Recommended actions" });
    expect(
      within(actions)
        .getAllByRole("heading", { level: 4 })
        .map((h) => h.textContent),
    ).toEqual(["Immediate", "Short term", "Follow-up"]);
    expect(within(actions).getByText("API")).toBeInTheDocument();
    expect(within(actions).getByText("Procedure")).toBeInTheDocument();
    expect(within(actions).getByText("Both")).toBeInTheDocument();
  });

  it("shows confidence as a word within likely causes", () => {
    setup(fold(happy));
    const causes = screen.getByRole("region", { name: "Likely causes" });
    expect(within(causes).getByText("high")).toBeInTheDocument();
    expect(within(causes).getByText("low")).toBeInTheDocument();
    expect(screen.getByText("Discharge Pressure Low")).toBeInTheDocument();
  });

  it("gives every severity bar a shape, a word and a count", () => {
    setup(fold(happy));
    const summary = screen.getByRole("region", { name: "Alarm summary" });
    const rows = within(summary).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    const expected = [
      ["critical", "1"],
      ["high", "2"],
      ["medium", "1"],
    ];
    rows.forEach((row, i) => {
      expect(row.querySelector("svg")).not.toBeNull();
      expect(row).toHaveTextContent(expected[i]![0]!);
      expect(within(row).getByText(expected[i]![1]!)).toBeInTheDocument();
    });
  });

  it("hides the alarm summary when it is null", () => {
    setup(withCard(fold(happy), () => ({ alarm_summary: null })));
    expect(screen.queryByRole("heading", { name: "Alarm summary" })).toBeNull();
  });

  it("shows the trace count and an error badge for failed steps", () => {
    const state = fold(toolError);
    const { run } = setup(state);
    const button = screen.getByRole("button", {
      name: new RegExp(`Trace \\(${traceCount(run)}\\)`),
    });
    expect(button).toBeInTheDocument();
    expect(screen.getByLabelText("1 failed step")).toBeInTheDocument();
  });

  it("opens the steps tab for the run from the Trace button", async () => {
    const state = fold(happy);
    const { onOpenTrace, run } = setup(state);
    await userEvent.click(screen.getByRole("button", { name: `Trace (${traceCount(run)})` }));
    expect(onOpenTrace).toHaveBeenCalledWith({ tab: "steps", runIndex: 0 });
    expect(screen.queryByLabelText(/failed step/)).toBeNull();
  });

  it("routes chips: E to steps, D to sources, procedures to the document", async () => {
    const state = fold(happy);
    const { onOpenTrace } = setup(state);
    const causes = screen.getByRole("region", { name: "Likely causes" });
    await userEvent.click(within(causes).getAllByRole("button", { name: /E4/ })[0]!);
    expect(onOpenTrace).toHaveBeenLastCalledWith(
      expect.objectContaining({ tab: "steps", runIndex: 0, key: expect.any(String) }),
    );
    await userEvent.click(within(causes).getAllByRole("button", { name: /D1/ })[0]!);
    expect(onOpenTrace).toHaveBeenLastCalledWith({ tab: "sources", runIndex: 0, key: "D1" });
    await userEvent.click(screen.getByRole("button", { name: /MM-BFP-010/ }));
    expect(onOpenTrace).toHaveBeenLastCalledWith({ tab: "sources", key: "MM-BFP-010" });
  });

  it("shows the clarifying question for a needs_clarification card", () => {
    const state = withCard(fold(happy), () => ({
      status: "needs_clarification" as const,
      clarifying_question: "Which pump do you mean?",
    }));
    setup(state);
    expect(screen.getByText("Which pump do you mean?")).toBeInTheDocument();
  });

  it("shows the partial banner with gaps", () => {
    const state = fold(happy);
    const partial = withCard(state, () => ({
      status: "partial" as const,
      gaps: ["Procedure search failed"],
    }));
    setup(partial);
    expect(screen.getByText("Partial answer: some sources were unavailable")).toBeInTheDocument();
  });

  it("shows the checker-warning banner", () => {
    const state = fold(happy);
    const run = state.runs[0]!;
    const answer = { ...run.answer!, checker_warnings: ["dropped cause"] };
    setup({ ...state, runs: [{ ...run, answer }] });
    expect(
      screen.getByText("Some items were removed because their evidence did not check out"),
    ).toBeInTheDocument();
  });

  it("renders injected HTML in a passage as literal text", () => {
    const state = fold(happy);
    const run = state.runs[0]!;
    const evil = "<img src=x onerror=alert(1)>";
    const answer: Answer = {
      ...run.answer!,
      card: { ...run.answer!.card, what_we_saw: `Saw ${evil} [D1]` },
      citations: run.answer!.citations.map((c) => (c.id === "D1" ? { ...c, excerpt: evil } : c)),
    };
    const { container } = render(
      <AnswerCard
        run={{ ...run, answer }}
        runIndex={0}
        conversation={{ ...state, runs: [{ ...run, answer }] }}
        onOpenTrace={() => {}}
      />,
    );
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain(evil);
  });

  it("flags a chip whose passage the retriever marked suspicious", () => {
    const state = fold(happy);
    const run = state.runs[0]!;
    const retrievals = run.retrievals.map((r) => ({
      ...r,
      passages: r.passages.map((p) => (p.d_id === "D1" ? { ...p, suspicious: true } : p)),
    }));
    setup({ ...state, runs: [{ ...run, retrievals }] });
    expect(screen.getAllByText("flagged: possible injected instructions").length).toBeGreaterThan(
      0,
    );
  });

  it("renders a follow-up run without crashing", () => {
    setup(fold(followUp));
    expect(screen.getAllByRole("heading").length).toBeGreaterThan(0);
  });

  it("renders nothing without an answer", () => {
    const state: ConversationState = {
      runs: [
        {
          runId: "r",
          question: "q",
          steps: [],
          retrievals: [],
          modelTurns: [],
          checker: [],
          status: "running",
        },
      ],
    };
    const { container } = render(
      <AnswerCard run={state.runs[0]!} runIndex={0} conversation={state} onOpenTrace={() => {}} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  describe("inline markers", () => {
    const sawWith = (text: string, extra: Partial<Answer["card"]> = {}) =>
      setup(withCard(fold(happy), () => ({ what_we_saw: text, ...extra })));

    it("matches whole markers only: [E10] is not [E1]", () => {
      const state = fold(happy);
      const run = state.runs[0]!;
      const answer = {
        ...run.answer!,
        card: { ...run.answer!.card, what_we_saw: "see [E10] and [D1]" },
        citations: [
          ...run.answer!.citations,
          { ...run.answer!.citations[0]!, id: "E10", label: "ten" },
        ],
      };
      setup({ ...state, runs: [{ ...run, answer }] });
      const saw = screen.getByRole("region", { name: "What we saw" });
      expect(within(saw).getByRole("button", { name: /E10/ })).toBeInTheDocument();
      expect(within(saw).queryByRole("button", { name: /\[E1\]/ })).toBeNull();
    });

    it("leaves bracketed non-markers as text", () => {
      sawWith("check [see note] and (E-stop) first");
      const saw = screen.getByRole("region", { name: "What we saw" });
      expect(saw).toHaveTextContent("check [see note] and (E-stop) first");
      expect(within(saw).queryByRole("button")).toBeNull();
    });

    it("renders an unresolvable inline marker as plain text", () => {
      sawWith("odd [E99] marker");
      const saw = screen.getByRole("region", { name: "What we saw" });
      expect(within(saw).queryByRole("button")).toBeNull();
      expect(saw).toHaveTextContent("odd [E99] marker");
    });

    it("parses markers in causes, actions, consistency and gaps", () => {
      sawWith("x", {
        likely_causes: [{ cause: "Cause with [D1]", confidence: "high", evidence: ["E4"] }],
        recommended_actions: [
          { action: "Act on [D1]", urgency: "immediate", basis: "api", evidence: ["E5"] },
        ],
        consistency: [
          {
            api_recommendation: "API says [E5]",
            document_guidance: "Doc says [D1]",
            verdict: "consistent",
            evidence: ["E5"],
          },
        ],
        gaps: ["Gap about [E3]"],
      });
      for (const name of ["Likely causes", "Recommended actions", "API vs procedure", "Gaps"]) {
        const region = screen.getByRole("region", { name });
        const inline = within(region)
          .getAllByRole("button")
          .filter((b) => /^\[(D1|E5|E3)\]$/.test(b.textContent ?? ""));
        expect(inline.length).toBeGreaterThan(0);
      }
    });
  });
});

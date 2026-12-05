import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as client from "../api/client";
import type { RunEventT } from "../api/events";
import { conversationReducer, type ConversationState } from "../state/runReducer";
import type { TraceTarget } from "../state/trace";
import happy from "../test/fixtures/happy.json";
import toolError from "../test/fixtures/tool-error.json";
import { TraceDrawer, type DrawerMode } from "./TraceDrawer";

function fold(events: unknown[]): ConversationState {
  let state: ConversationState = { runs: [] };
  for (const event of events) {
    state = conversationReducer(state, { type: "event", event: event as RunEventT });
  }
  return state;
}

function wrap(node: React.ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={queryClient}>{node}</QueryClientProvider>;
}

function Harness({
  state,
  target,
  mode = "wide",
}: {
  state: ConversationState;
  target: TraceTarget | null;
  mode?: DrawerMode;
}) {
  const [open, setOpen] = useState(false);
  return wrap(
    <>
      <button type="button" onClick={() => setOpen(true)}>
        opener
      </button>
      <TraceDrawer
        open={open}
        mode={mode}
        target={target}
        state={state}
        onClose={() => setOpen(false)}
      />
    </>,
  );
}

beforeEach(() => {
  vi.spyOn(client, "getTools").mockResolvedValue({ tools: [], degraded: null });
});
afterEach(() => vi.restoreAllMocks());

describe("TraceDrawer", () => {
  it("opens at a target row, expanded, with Request, Response and Raw upstream records", () => {
    render(
      wrap(
        <TraceDrawer
          open
          target={{ tab: "steps", runIndex: 0, key: "E1" }}
          state={fold(happy)}
          onClose={() => {}}
        />,
      ),
    );
    const row = document.getElementById("step-0-toolu_s2_0")!;
    expect(row).toHaveAttribute("aria-expanded", "true");
    expect(row).toHaveFocus();
    expect(screen.getByRole("heading", { name: "Request" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Response" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Raw upstream records" })).toBeInTheDocument();
    expect(row.closest("li")).toHaveAttribute("data-highlight", "true");
  });

  it("closes on Esc and returns focus to the opener", async () => {
    render(<Harness state={fold(happy)} target={null} />);
    const opener = screen.getByRole("button", { name: "opener" });
    await userEvent.click(opener);
    expect(screen.getByRole("dialog", { name: "Trace" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("closes with the close button and returns focus to the opener", async () => {
    render(<Harness state={fold(happy)} target={null} />);
    const opener = screen.getByRole("button", { name: "opener" });
    await userEvent.click(opener);
    await userEvent.click(screen.getByRole("button", { name: "Close trace" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("is modal only when it overlays", () => {
    const state = fold(happy);
    const { rerender } = render(
      wrap(<TraceDrawer open mode="wide" target={null} state={state} onClose={() => {}} />),
    );
    expect(screen.getByRole("dialog")).not.toHaveAttribute("aria-modal");
    rerender(
      wrap(<TraceDrawer open mode="medium" target={null} state={state} onClose={() => {}} />),
    );
    expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "true");
  });

  it("wraps Shift+Tab from the dialog container to the last focusable", async () => {
    render(
      wrap(<TraceDrawer open mode="medium" target={null} state={fold(happy)} onClose={() => {}} />),
    );
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveFocus();
    await userEvent.tab({ shift: true });
    expect(dialog).not.toHaveFocus();
    const items = dialog.querySelectorAll<HTMLElement>('button, [tabindex]:not([tabindex="-1"])');
    expect(document.activeElement).toBe(items[items.length - 1]);
  });

  it("uses svg icons, not emoji-prone glyphs, for status", () => {
    render(wrap(<TraceDrawer open target={null} state={fold(toolError)} onClose={() => {}} />));
    const row = document.getElementById("step-0-toolu_s2_0")!;
    expect(row.querySelector("svg[aria-hidden='true']")).not.toBeNull();
    expect(row.textContent).not.toMatch(/[✓✕⚠]/u);
  });

  it("counts steps and errors across the conversation in the tab header", () => {
    render(wrap(<TraceDrawer open target={null} state={fold(toolError)} onClose={() => {}} />));
    expect(screen.getByRole("tab", { name: "Steps (2 · 1 errors)" })).toBeInTheDocument();
  });

  it("shows the retry badge and the error word on a failed, retried step", async () => {
    render(wrap(<TraceDrawer open target={null} state={fold(toolError)} onClose={() => {}} />));
    const row = document.getElementById("step-0-toolu_s2_0")!;
    expect(within(row).getByText("⟳\uFE0E3")).toBeInTheDocument();
    expect(within(row).getByText(/error/)).toBeInTheDocument();
  });

  it("notes truncation at 8 KB and says when there was no Alarm API call", async () => {
    const state = fold(happy);
    const run = state.runs[0]!;
    const steps = run.steps.map((s) =>
      s.callId === "toolu_s2_0" ? { ...s, result: "x".repeat(8000) } : s,
    );
    render(
      wrap(
        <TraceDrawer
          open
          target={{ tab: "steps", runIndex: 0, key: "E1" }}
          state={{ ...state, runs: [{ ...run, steps }] }}
          onClose={() => {}}
        />,
      ),
    );
    expect(screen.getByText("Response truncated at 8 KB")).toBeInTheDocument();
    await userEvent.click(document.getElementById("step-0-toolu_s4_3")!);
    expect(screen.getByText("No Alarm API call")).toBeInTheDocument();
  });

  it("collapses earlier runs unless the target is in them", () => {
    const first = fold(happy);
    const second = fold(toolError);
    const state: ConversationState = {
      conversationId: "c",
      runs: [first.runs[0]!, second.runs[0]!],
    };
    const { rerender } = render(
      wrap(<TraceDrawer open target={null} state={state} onClose={() => {}} />),
    );
    expect(document.getElementById("run-0")).toHaveAttribute("aria-expanded", "false");
    expect(document.getElementById("run-1")).toHaveAttribute("aria-expanded", "true");
    rerender(
      wrap(
        <TraceDrawer
          open
          target={{ tab: "steps", runIndex: 0, key: "E3" }}
          state={state}
          onClose={() => {}}
        />,
      ),
    );
    expect(document.getElementById("run-0")).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("step-0-toolu_s4_0")).toHaveFocus();
  });

  it("opens the Sources tab at a document target", () => {
    render(
      wrap(
        <TraceDrawer
          open
          target={{ tab: "sources", key: "D1" }}
          state={fold(happy)}
          onClose={() => {}}
        />,
      ),
    );
    expect(screen.getByRole("tab", { name: "Sources" })).toHaveAttribute("aria-selected", "true");
    expect(document.getElementById("passage-D1")).toHaveFocus();
  });

  it("copies a block with the Copy button", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(
      wrap(
        <TraceDrawer
          open
          target={{ tab: "steps", runIndex: 0, key: "E1" }}
          state={fold(happy)}
          onClose={() => {}}
        />,
      ),
    );
    await userEvent.click(screen.getByRole("button", { name: "Copy request" }));
    expect(writeText).toHaveBeenCalledOnce();
    expect(writeText.mock.calls[0]![0]).toContain("{");
  });
});

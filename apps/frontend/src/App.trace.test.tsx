import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as client from "./api/client";
import type { RunEventT } from "./api/events";
import App from "./App";
import { conversationReducer, type ConversationState } from "./state/runReducer";
import happy from "./test/fixtures/happy.json";
import { makeAlarmList } from "./test/alarms";
import { mockMatchMedia } from "./test/matchMedia";

let conversationState: ConversationState = { runs: [] };

vi.mock("./state/useConversation", () => ({
  useConversation: () => ({
    state: conversationState,
    busy: false,
    send: vi.fn(),
    investigate: vi.fn(),
    retry: vi.fn(),
    reset: vi.fn(),
  }),
}));

function fold(events: unknown[]): ConversationState {
  let state: ConversationState = { runs: [] };
  for (const event of events) {
    state = conversationReducer(state, { type: "event", event: event as RunEventT });
  }
  return state;
}

const toggleButton = () => document.getElementById("trace-toggle")!;

function renderApp() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  conversationState = fold(happy);
  mockMatchMedia(1400);
  vi.spyOn(client, "getTools").mockResolvedValue({ tools: [], degraded: null });
  vi.spyOn(client, "getAlarms").mockResolvedValue(makeAlarmList([]));
  vi.spyOn(client, "getHealth").mockResolvedValue({
    status: "ok",
    llm: { provider: "anthropic", model: "m", configured: true },
    mcp: { reachable: true, tools: 12 },
    retrieval: { ready: true },
  });
});
afterEach(() => vi.restoreAllMocks());

describe("App trace drawer from the answer", () => {
  it("opens from a chip without touching the saved preference", async () => {
    renderApp();
    await userEvent.click(screen.getAllByRole("button", { name: "[E3]" })[0]!);
    expect(screen.getByRole("dialog", { name: "Trace" })).toBeInTheDocument();
    expect(window.localStorage.getItem("trace-drawer-open")).toBeNull();
  });

  it("opens from a procedure on the Sources tab without touching the preference", async () => {
    renderApp();
    await userEvent.click(screen.getAllByRole("button", { name: /^MM-BFP/ })[0]!);
    expect(screen.getByRole("tab", { name: "Sources" })).toHaveAttribute("aria-selected", "true");
    expect(window.localStorage.getItem("trace-drawer-open")).toBeNull();
  });

  it("closing a chip-opened drawer while the preference is true saves false", async () => {
    window.localStorage.setItem("trace-drawer-open", "true");
    renderApp();
    await userEvent.click(screen.getAllByRole("button", { name: "[E3]" })[0]!);
    expect(window.localStorage.getItem("trace-drawer-open")).toBe("true");
    await userEvent.click(screen.getByRole("button", { name: "Close trace" }));
    expect(window.localStorage.getItem("trace-drawer-open")).toBe("false");
  });

  it("does not crash when localStorage throws", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    renderApp();
    await userEvent.click(toggleButton());
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close trace" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("returns focus to the header toggle when the opener is gone", async () => {
    window.localStorage.setItem("trace-drawer-open", "true");
    renderApp();
    await userEvent.click(screen.getByRole("button", { name: "Close trace" }));
    expect(toggleButton()).toHaveFocus();
  });

  it("points the toggle's aria-controls at the dialog only while it is open", async () => {
    renderApp();
    const toggle = toggleButton();
    expect(toggle).not.toHaveAttribute("aria-controls");
    await userEvent.click(toggle);
    const dialog = screen.getByRole("dialog");
    expect(toggle.getAttribute("aria-controls")).toBe(dialog.id);
    expect(dialog.id).not.toBe("");
  });
});

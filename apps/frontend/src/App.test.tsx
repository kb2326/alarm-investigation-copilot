import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as client from "./api/client";
import App from "./App";
import { makeAlarm, makeAlarmList } from "./test/alarms";
import { mockMatchMedia } from "./test/matchMedia";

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

describe("App shell", () => {
  it("shows the title and the alarms and investigation regions on a wide screen", () => {
    mockMatchMedia(1400);
    renderApp();
    expect(
      screen.getByRole("heading", { name: "Alarm Investigation Copilot" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Alarms" })).toBeInTheDocument();
    expect(screen.getByRole("main", { name: "Investigation" })).toBeInTheDocument();
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(screen.queryByRole("button", { name: /^Alarms/ })).toBeNull();
  });

  it("shows Alarms and Investigation tabs on a narrow screen", async () => {
    mockMatchMedia(360);
    renderApp();
    const tablist = screen.getByRole("tablist");
    expect(tablist).toBeInTheDocument();
    const alarms = screen.getByRole("tab", { name: "Alarms" });
    const investigation = screen.getByRole("tab", { name: "Investigation" });
    expect(investigation).toHaveAttribute("aria-selected", "true");
    await userEvent.click(alarms);
    expect(alarms).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("complementary", { name: "Alarms" })).toBeVisible();
  });

  it("keeps header and tabs in one row so the body gets the constrained row (narrow)", () => {
    mockMatchMedia(360);
    const { container } = renderApp();
    const shell = container.firstElementChild as HTMLElement;
    expect(shell).toHaveAttribute("data-layout", "narrow");
    expect(shell.children).toHaveLength(2);
    const top = shell.children[0] as HTMLElement;
    expect(top).toContainElement(screen.getByRole("banner"));
    expect(top).toContainElement(screen.getByRole("tablist"));
  });

  it("wires tabs to mounted tabpanels and switches with the arrow keys", async () => {
    mockMatchMedia(360);
    renderApp();
    const tabs = screen.getAllByRole("tab");
    for (const tab of tabs) {
      const id = tab.getAttribute("aria-controls") ?? "";
      const panel = document.getElementById(id);
      expect(panel).not.toBeNull();
      expect(panel).toHaveAttribute("role", "tabpanel");
      expect(panel).toHaveAttribute("aria-labelledby", tab.id);
    }
    const [alarms, investigation] = tabs as [HTMLElement, HTMLElement];
    expect(investigation).toHaveAttribute("tabindex", "0");
    expect(alarms).toHaveAttribute("tabindex", "-1");
    investigation.focus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(alarms).toHaveAttribute("aria-selected", "true");
    expect(alarms).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    expect(investigation).toHaveAttribute("aria-selected", "true");
    expect(investigation).toHaveFocus();
  });

  it("toggles the alarm side sheet from the header button on a medium screen", async () => {
    mockMatchMedia(1000);
    renderApp();
    expect(screen.queryByRole("complementary", { name: "Alarms" })).toBeNull();
    const button = screen.getByRole("button", { name: "Alarms (0)" });
    expect(document.getElementById(button.getAttribute("aria-controls") ?? "")).not.toBeNull();
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("complementary", { name: "Alarms" })).toBeInTheDocument();
  });

  it("closes the medium alarm sheet when Investigate is pressed", async () => {
    mockMatchMedia(1000);
    vi.mocked(client.getAlarms).mockResolvedValue(makeAlarmList([makeAlarm()]));
    vi.spyOn(client, "createConversation").mockReturnValue(new Promise(() => {}));
    renderApp();
    const toggle = await screen.findByRole("button", { name: "Alarms (1)" });
    await userEvent.click(toggle);
    await userEvent.click(await screen.findByRole("button", { name: /^Investigate BFP-101/ }));
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("complementary", { name: "Alarms" })).toBeNull();
  });

  it("closes the medium alarm sheet on Esc and returns focus to its toggle", async () => {
    mockMatchMedia(1000);
    renderApp();
    const toggle = screen.getByRole("button", { name: "Alarms (0)" });
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await userEvent.keyboard("{Escape}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveFocus();
  });

  it("ignores the saved drawer preference on medium and narrow screens", () => {
    window.localStorage.setItem("trace-drawer-open", "true");
    mockMatchMedia(1000);
    const { unmount } = renderApp();
    expect(screen.queryByRole("dialog")).toBeNull();
    unmount();
    mockMatchMedia(360);
    renderApp();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("remembers the drawer's open state only from the header toggle and the close button", async () => {
    mockMatchMedia(1400);
    renderApp();
    expect(screen.queryByRole("dialog")).toBeNull();
    const toggle = screen.getByRole("button", { name: /^Trace/ });
    await userEvent.click(toggle);
    expect(screen.getByRole("dialog", { name: "Trace" })).toBeInTheDocument();
    expect(window.localStorage.getItem("trace-drawer-open")).toBe("true");
    await userEvent.click(screen.getByRole("button", { name: "Close trace" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.localStorage.getItem("trace-drawer-open")).toBe("false");
  });

  it("starts open when the saved preference says so", () => {
    window.localStorage.setItem("trace-drawer-open", "true");
    mockMatchMedia(1400);
    renderApp();
    expect(screen.getByRole("dialog", { name: "Trace" })).toBeInTheDocument();
  });

  it("makes the drawer modal on a medium screen and a full sheet on a narrow one", async () => {
    mockMatchMedia(1000);
    const { unmount } = renderApp();
    await userEvent.click(screen.getByRole("button", { name: /^Trace/ }));
    expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "true");
    unmount();
    window.localStorage.clear();
    mockMatchMedia(360);
    renderApp();
    await userEvent.click(screen.getByRole("button", { name: /^Trace/ }));
    expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "true");
  });
});

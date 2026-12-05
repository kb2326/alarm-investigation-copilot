import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as client from "../api/client";
import { makeAlarm, makeAlarmList } from "../test/alarms";
import { AlarmList } from "./AlarmList";

function renderList(props: { disabled?: boolean; onInvestigate?: () => void } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const onInvestigate = props.onInvestigate ?? vi.fn();
  const view = render(
    <QueryClientProvider client={queryClient}>
      <AlarmList onInvestigate={onInvestigate} disabled={props.disabled ?? false} />
    </QueryClientProvider>,
  );
  return { ...view, queryClient, onInvestigate };
}

afterEach(() => vi.restoreAllMocks());

describe("AlarmList", () => {
  it("shows four skeleton rows while loading", () => {
    vi.spyOn(client, "getAlarms").mockReturnValue(new Promise(() => {}));
    renderList();
    expect(screen.getAllByTestId("alarm-skeleton")).toHaveLength(4);
  });

  it("renders rows in API order with badge, value against limit and age", async () => {
    vi.spyOn(client, "getAlarms").mockResolvedValue(
      makeAlarmList([
        makeAlarm({
          alarm_id: "ALM-1",
          asset_id: "BFP-102",
          alarm_name: "Motor Current High",
          severity: "critical",
        }),
        makeAlarm({ alarm_id: "ALM-2", asset_id: "BFP-101", alarm_name: "Discharge Pressure Low" }),
      ]),
    );
    renderList();
    const rows = await screen.findAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]!).getByText("BFP-102")).toBeInTheDocument();
    expect(within(rows[0]!).getByText("critical")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("high")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("Discharge Pressure Low")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("38.2 / 45.0 bar")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("12 min")).toBeInTheDocument();
  });

  it("shows the empty state", async () => {
    vi.spyOn(client, "getAlarms").mockResolvedValue(makeAlarmList([]));
    renderList();
    expect(await screen.findByText("No active alarms")).toBeInTheDocument();
  });

  it("shows the banner and Retry when the first load fails, and Retry refetches", async () => {
    const spy = vi
      .spyOn(client, "getAlarms")
      .mockRejectedValue(new client.ApiError(0, "network", "x"));
    renderList();
    expect(await screen.findByText("Alarm list unavailable (MCP server down)")).toBeInTheDocument();
    spy.mockResolvedValue(makeAlarmList([makeAlarm()]));
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Discharge Pressure Low")).toBeInTheDocument();
    expect(screen.queryByText("Alarm list unavailable (MCP server down)")).toBeNull();
  });

  it("keeps the rows and shows a stale note when a refresh fails", async () => {
    const spy = vi.spyOn(client, "getAlarms").mockResolvedValue(makeAlarmList([makeAlarm()]));
    renderList();
    await screen.findByText("Discharge Pressure Low");
    spy.mockRejectedValue(new client.ApiError(0, "network", "x"));
    await userEvent.click(screen.getByRole("button", { name: "Refresh alarms" }));
    expect(await screen.findByText("Stale: last refresh failed")).toBeInTheDocument();
    expect(screen.getByText("Discharge Pressure Low")).toBeInTheDocument();
    expect(screen.queryByText("Alarm list unavailable (MCP server down)")).toBeNull();
  });

  it("shows the updated time", async () => {
    vi.spyOn(client, "getAlarms").mockResolvedValue(makeAlarmList([makeAlarm()]));
    renderList();
    await screen.findByText("Discharge Pressure Low");
    expect(screen.getByText(/^updated \d{2}:\d{2}:\d{2}$/)).toBeInTheDocument();
  });

  it("calls onInvestigate once with the alarm when enabled", async () => {
    const alarm = makeAlarm();
    vi.spyOn(client, "getAlarms").mockResolvedValue(makeAlarmList([alarm]));
    const { onInvestigate } = renderList();
    await userEvent.click(await screen.findByRole("button", { name: /^Investigate/ }));
    expect(onInvestigate).toHaveBeenCalledTimes(1);
    expect(onInvestigate).toHaveBeenCalledWith(alarm);
  });

  it("does nothing when disabled", async () => {
    vi.spyOn(client, "getAlarms").mockResolvedValue(makeAlarmList([makeAlarm()]));
    const { onInvestigate } = renderList({ disabled: true });
    const button = await screen.findByRole("button", { name: /^Investigate/ });
    await userEvent.click(button);
    await userEvent.click(button);
    expect(onInvestigate).toHaveBeenCalledTimes(0);
  });
});

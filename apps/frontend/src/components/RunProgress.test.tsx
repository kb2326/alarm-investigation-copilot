import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { RunState, Step } from "../state/runReducer";
import { RunProgress } from "./RunProgress";

function step(overrides: Partial<Step> = {}): Step {
  return {
    callId: "c1",
    tool: "list_alarms",
    label: "Reading alarm history",
    source: "mcp",
    args: {},
    status: "running",
    ...overrides,
  };
}

function run(overrides: Partial<RunState> = {}): RunState {
  return {
    runId: "r1",
    question: "q",
    steps: [],
    retrievals: [],
    modelTurns: [],
    checker: [],
    status: "running",
    ...overrides,
  };
}

const plan = {
  intent: "investigate recurring alarms",
  steps: ["find asset", "read alarms", "search procedures"],
};

describe("RunProgress", () => {
  it("expands the plan line to the steps", async () => {
    render(<RunProgress run={run({ plan })} onOpenTrace={() => {}} />);
    const toggle = screen.getByRole("button", {
      name: /Plan: investigate recurring alarms \(3 steps\)/,
    });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("read alarms")).toBeNull();
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("find asset")).toBeInTheDocument();
    expect(screen.getByText("read alarms")).toBeInTheDocument();
  });

  it("shows the plain-language label of the running step and a step count", () => {
    render(
      <RunProgress
        run={run({ plan, steps: [step({ callId: "a", status: "ok" }), step({ callId: "b" })] })}
        onOpenTrace={() => {}}
      />,
    );
    expect(screen.getByText("Reading alarm history")).toBeInTheDocument();
    expect(screen.getByText("1 of 3 steps")).toBeInTheDocument();
  });

  it("shows a determinate bar with a plan and an indeterminate bar without one", () => {
    const { rerender } = render(
      <RunProgress run={run({ plan, steps: [step({ status: "ok" })] })} onOpenTrace={() => {}} />,
    );
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "1");
    expect(bar).toHaveAttribute("aria-valuemax", "3");
    rerender(<RunProgress run={run({ steps: [step()] })} onOpenTrace={() => {}} />);
    expect(screen.getByRole("progressbar")).not.toHaveAttribute("aria-valuenow");
  });

  it("announces only Investigation started while running, in a polite live region", () => {
    const { container } = render(<RunProgress run={run()} onOpenTrace={() => {}} />);
    const live = container.querySelector("[aria-live='polite']");
    expect(live).not.toBeNull();
    expect(live).toHaveTextContent(/^Investigation started$/);
  });

  it("notes failed steps and opens the trace on click", async () => {
    const onOpenTrace = vi.fn();
    render(
      <RunProgress
        run={run({ steps: [step({ callId: "a", status: "error" }), step({ callId: "b" })] })}
        onOpenTrace={onOpenTrace}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "1 step failed" }));
    expect(onOpenTrace).toHaveBeenCalledTimes(1);
  });

  it("pluralises the failure note", () => {
    render(
      <RunProgress
        run={run({
          steps: [step({ callId: "a", status: "error" }), step({ callId: "b", status: "error" })],
        })}
        onOpenTrace={() => {}}
      />,
    );
    expect(screen.getByRole("button", { name: "2 steps failed" })).toBeInTheDocument();
  });
});

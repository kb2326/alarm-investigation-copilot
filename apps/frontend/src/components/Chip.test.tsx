import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Citation } from "../api/contracts";
import { Chip } from "./Chip";

const d1: Citation = {
  id: "D1",
  kind: "document",
  label: "MM-BFP-010 rev B, Inspection criteria",
  tool: null,
  chunk_id: "MM-BFP-010#inspection-criteria-1",
  doc_id: "MM-BFP-010",
  title: "Maintenance Manual",
  section_path: "Inspection criteria",
  revision: "B",
  excerpt: "Inspect and clean the strainer after three recurrences.",
};

describe("Chip", () => {
  it("is a button whose tooltip carries the label and excerpt", () => {
    render(<Chip id="D1" citations={[d1]} onOpen={() => {}} />);
    const button = screen.getByRole("button", { name: /D1/ });
    expect(button).toHaveTextContent("[D1]");
    expect(button).not.toHaveAttribute("title");
    const tip = screen.getByRole("tooltip");
    expect(tip).toHaveTextContent("MM-BFP-010 rev B, Inspection criteria");
    expect(button).toHaveAttribute("aria-describedby", tip.id);
  });

  it("calls onOpen with its id on click", async () => {
    const onOpen = vi.fn();
    render(<Chip id="D1" citations={[d1]} onOpen={onOpen} />);
    await userEvent.click(screen.getByRole("button"));
    expect(onOpen).toHaveBeenCalledWith("D1");
  });

  it("truncates a long excerpt to 300 characters", () => {
    const long = { ...d1, excerpt: "x".repeat(500) };
    render(<Chip id="D1" citations={[long]} onOpen={() => {}} />);
    expect(screen.getByRole("tooltip").textContent).not.toContain("x".repeat(301));
  });

  it("renders an unknown id as plain text", () => {
    render(<Chip id="E9" citations={[d1]} onOpen={() => {}} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("[E9]")).toBeInTheDocument();
  });

  it("is still a button when the id resolves in the run but has no citation", () => {
    render(<Chip id="E9" citations={[]} resolvable onOpen={() => {}} />);
    expect(screen.getByRole("button")).toHaveTextContent("[E9]");
    expect(screen.getByRole("button")).not.toHaveAttribute("aria-describedby");
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("flags a suspicious passage", () => {
    render(<Chip id="D1" citations={[d1]} suspicious onOpen={() => {}} />);
    expect(screen.getByRole("tooltip")).toHaveTextContent(
      "flagged: possible injected instructions",
    );
    expect(screen.getByRole("button").textContent).toContain("flagged");
  });
});

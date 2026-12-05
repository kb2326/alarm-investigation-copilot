import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SeverityBadge } from "./SeverityBadge";

describe("SeverityBadge", () => {
  it.each(["critical", "high", "medium"] as const)(
    "shows the word and a hidden svg shape for %s",
    (severity) => {
      const { container } = render(<SeverityBadge severity={severity} />);
      expect(screen.getByText(severity)).toBeInTheDocument();
      const svg = container.querySelector("svg");
      expect(svg).not.toBeNull();
      expect(svg).toHaveAttribute("aria-hidden", "true");
      expect(container.firstElementChild?.className).toContain(severity);
    },
  );

  it("uses a different shape for each severity", () => {
    const shapes = (["critical", "high", "medium"] as const).map((severity) => {
      const { container, unmount } = render(<SeverityBadge severity={severity} />);
      const shape = container.querySelector("svg > *")?.outerHTML;
      unmount();
      return shape;
    });
    expect(new Set(shapes).size).toBe(3);
  });
});

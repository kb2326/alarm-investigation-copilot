import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as client from "../api/client";
import type { Health } from "../api/client";
import { StatusChips } from "./StatusChips";

function health(overrides: Partial<Health> = {}): Health {
  return {
    status: "ok",
    llm: { provider: "anthropic", model: "claude-opus-4-5", configured: true },
    mcp: { reachable: true, tools: 12 },
    retrieval: { ready: true },
    ...overrides,
  };
}

function renderChips() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <StatusChips />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe("StatusChips", () => {
  it("shows ready states with tool count, documents and the model name", async () => {
    vi.spyOn(client, "getHealth").mockResolvedValue(health());
    renderChips();
    expect(await screen.findByText("MCP ready (12 tools)")).toBeInTheDocument();
    expect(screen.getByText("Documents ready")).toBeInTheDocument();
    expect(screen.getByText("claude-opus-4-5")).toBeInTheDocument();
  });

  it("says MCP unavailable when the MCP server is unreachable", async () => {
    vi.spyOn(client, "getHealth").mockResolvedValue(
      health({ mcp: { reachable: false, tools: 0 }, retrieval: { ready: false } }),
    );
    renderChips();
    expect(await screen.findByText("MCP unavailable")).toBeInTheDocument();
    expect(screen.getByText("Documents unavailable")).toBeInTheDocument();
  });

  it("says LLM not configured when no key is set", async () => {
    vi.spyOn(client, "getHealth").mockResolvedValue(
      health({ llm: { provider: "anthropic", model: "claude-opus-4-5", configured: false } }),
    );
    renderChips();
    expect(await screen.findByText("LLM not configured")).toBeInTheDocument();
  });

  it("says the backend is unreachable when the health call fails", async () => {
    vi.spyOn(client, "getHealth").mockRejectedValue(new Error("down"));
    renderChips();
    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();
  });

  it("uses no alarm colour classes on any chip", async () => {
    vi.spyOn(client, "getHealth").mockResolvedValue(
      health({ mcp: { reachable: false, tools: 0 } }),
    );
    const { container } = renderChips();
    await screen.findByText("MCP unavailable");
    expect(container.innerHTML).not.toMatch(/critical|high|medium/);
  });
});

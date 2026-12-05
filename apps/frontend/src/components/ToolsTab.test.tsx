import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as client from "../api/client";
import type { ToolsResponse } from "../api/contracts";
import { ToolsTab } from "./ToolsTab";

function renderTab() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToolsTab />
    </QueryClientProvider>,
  );
}

const response: ToolsResponse = {
  degraded: null,
  tools: [
    {
      name: "list_alarms",
      description: "List alarms for an asset",
      source: "mcp",
      read_only: true,
      input_schema: { type: "object", properties: { asset_id: { type: "string" } } },
    },
    {
      name: "search_procedures",
      description: "Search operating procedures",
      source: "rag",
      read_only: true,
      input_schema: { type: "object" },
    },
  ],
};

afterEach(() => vi.restoreAllMocks());

describe("ToolsTab", () => {
  it("shows static loading text while loading", () => {
    vi.spyOn(client, "getTools").mockReturnValue(new Promise(() => {}));
    renderTab();
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Loading tools");
    expect(status.querySelector("[aria-hidden]")).toBeNull();
  });

  it("lists the tools with their source and read-only flag", async () => {
    vi.spyOn(client, "getTools").mockResolvedValue(response);
    renderTab();
    expect(await screen.findByText("list_alarms")).toBeInTheDocument();
    expect(screen.getByText("MCP · read-only")).toBeInTheDocument();
    expect(screen.getByText("RAG · read-only")).toBeInTheDocument();
    expect(screen.getByText("List alarms for an asset")).toBeInTheDocument();
  });

  it("shows the degraded message", async () => {
    vi.spyOn(client, "getTools").mockResolvedValue({
      tools: [],
      degraded: "MCP server unreachable",
    });
    renderTab();
    expect(await screen.findByText("MCP server unreachable")).toBeInTheDocument();
    expect(screen.getByText("No tools discovered")).toBeInTheDocument();
  });

  it("expands a schema to show its JSON", async () => {
    vi.spyOn(client, "getTools").mockResolvedValue(response);
    renderTab();
    await screen.findByText("list_alarms");
    const [button] = screen.getAllByRole("button", { name: "Input schema" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button!);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("list_alarms input schema")).toHaveTextContent('"asset_id"');
  });
});

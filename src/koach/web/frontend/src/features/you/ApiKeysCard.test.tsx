import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiKeysCard } from "./ApiKeysCard";
import { ConnectionsCard } from "./ConnectionsCard";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const row = {
  id: "00000000-0000-4000-8000-000000000001",
  name: "Claude Code",
  created_at: "2026-11-29T15:00:00Z",
  last_used_at: null,
  revoked_at: null,
};

function renderCard(...responses: Response[]) {
  const fetch = vi.fn();
  for (const response of responses) fetch.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ConnectionsCard />
      <ApiKeysCard />
    </QueryClientProvider>,
  );
  return fetch;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ApiKeysCard", () => {
  it("shows a new key once, and not after Done", async () => {
    const fetch = renderCard(
      json(200, { keys: [], connections: [] }),
      json(200, { ...row, key: "synthetic-key-shown-once" }),
      json(200, { keys: [row], connections: [] }),
    );
    expect(await screen.findByText("No agents connected yet.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Agent's name"), { target: { value: "Claude Code" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByLabelText("API key")).toHaveTextContent("synthetic-key-shown-once");
    const sent = JSON.parse(fetch.mock.calls[1][1].body);
    expect(sent.name).toBe("Claude Code");
    expect(sent.id).toMatch(/^[0-9a-f-]{36}$/);
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByText("synthetic-key-shown-once")).not.toBeInTheDocument();
    expect(await screen.findByText("Claude Code")).toBeInTheDocument();
  });

  it("keeps the name and the same ID when a create fails, so a retry repeats it", async () => {
    const fetch = renderCard(
      json(200, { keys: [], connections: [] }),
      json(503, { error: { code: "storage_unavailable", message: "Try again.", details: [] } }),
      json(200, { ...row, key: "synthetic-key" }),
      json(200, { keys: [row], connections: [] }),
    );
    await screen.findByText("No agents connected yet.");
    fireEvent.change(screen.getByLabelText("Agent's name"), { target: { value: "Codex" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again.");
    expect(screen.getByLabelText("Agent's name")).toHaveValue("Codex");
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    await screen.findByLabelText("API key");
    const first = JSON.parse(fetch.mock.calls[1][1].body);
    const second = JSON.parse(fetch.mock.calls[2][1].body);
    expect(second.id).toBe(first.id);
  });

  it("says so when a retried create had already worked, and a new name gets a new ID", async () => {
    const fetch = renderCard(
      json(200, { keys: [], connections: [] }),
      json(503, { error: { code: "storage_unavailable", message: "Try again.", details: [] } }),
      json(200, { ...row, key: null }),
      json(200, { keys: [row], connections: [] }),
    );
    await screen.findByText("No agents connected yet.");
    const field = screen.getByLabelText("Agent's name");
    fireEvent.change(field, { target: { value: "Claud" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    await screen.findByRole("alert");
    fireEvent.change(field, { target: { value: "Claude Code" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByRole("status")).toHaveTextContent("can't show it again");
    const first = JSON.parse(fetch.mock.calls[1][1].body);
    const second = JSON.parse(fetch.mock.calls[2][1].body);
    expect(second.id).not.toBe(first.id);
  });
});

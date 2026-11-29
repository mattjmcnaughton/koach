import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { ConnectionsCard } from "./ConnectionsCard";
import { type Agent, agentLine, agentsOf } from "./apiKeys";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

// Midday UTC, so the day is the same in any test machine's zone.
const key = {
  id: "00000000-0000-4000-8000-00000000000a",
  name: "Codex",
  created_at: "2026-11-20T12:00:00Z",
  last_used_at: "2026-11-27T12:00:00Z",
  revoked_at: null,
};
const connection = {
  id: "00000000-0000-4000-8000-00000000000c",
  name: "Claude",
  client_host: "claude.example.test",
  created_at: "2026-11-29T12:00:00Z",
  last_used_at: null,
  revoked_at: null,
};

beforeAll(() => {
  // jsdom has <dialog> without its modal methods.
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
    this.open = true;
  };
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("rows' wording", () => {
  const as = (row: object) => row as Agent;

  it("says how each joined, from where, and when it was last used, to the day", () => {
    expect(agentLine(as({ kind: "connection", ...connection }))).toBe(
      "Connected Nov 29 · claude.example.test · not used yet",
    );
    expect(agentLine(as({ kind: "key", ...key }))).toBe("Key · created Nov 20 · last used Nov 27");
  });

  it("says when each ended", () => {
    const ended = "2026-11-30T12:00:00Z";
    expect(agentLine(as({ kind: "connection", ...connection, revoked_at: ended }))).toBe(
      "Disconnected Nov 30 · claude.example.test",
    );
    expect(agentLine(as({ kind: "key", ...key, revoked_at: ended }))).toBe("Key · revoked Nov 30");
  });

  it("lists connections and keys together, newest first", () => {
    const older = { ...connection, id: "c-old", name: "Old", created_at: "2026-11-10T12:00:00Z" };
    const names = agentsOf({ keys: [key], connections: [older, connection] }).map((a) => a.name);
    expect(names).toEqual(["Claude", "Codex", "Old"]);
  });
});

describe("ConnectionsCard", () => {
  function renderCard(...responses: Response[]) {
    const fetch = vi.fn();
    for (const response of responses) fetch.mockResolvedValueOnce(response);
    vi.stubGlobal("fetch", fetch);
    const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ConnectionsCard />
      </QueryClientProvider>,
    );
    return fetch;
  }

  it("disconnects only after the person confirms, then shows it ended", async () => {
    const revoked = { ...connection, revoked_at: "2026-11-29T13:00:00Z" };
    const fetch = renderCard(
      json(200, { keys: [key], connections: [connection] }),
      json(200, revoked),
      json(200, { keys: [key], connections: [revoked] }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Disconnect Claude" }));
    const sheet = screen.getByRole("dialog", { name: "Disconnect Claude?" });
    // Asking changes nothing.
    expect(fetch).toHaveBeenCalledTimes(1);
    fireEvent.click(within(sheet).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetch).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Disconnect Claude" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Disconnect" }));
    expect(
      await screen.findByText("Disconnected Nov 29 · claude.example.test"),
    ).toBeInTheDocument();
    expect(fetch.mock.calls[1][0]).toBe(`/api/api-keys/${connection.id}`);
    expect(fetch.mock.calls[1][1].method).toBe("DELETE");
    expect(screen.queryByRole("button", { name: "Disconnect Claude" })).not.toBeInTheDocument();
    // The key is untouched.
    expect(screen.getByRole("button", { name: "Revoke Codex's key" })).toBeInTheDocument();
  });

  it("keeps the sheet open with the failure when revoking fails", async () => {
    renderCard(
      json(200, { keys: [key], connections: [] }),
      json(503, { error: { code: "storage_unavailable", message: "Try again.", details: [] } }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Revoke Codex's key" }));
    const sheet = screen.getByRole("dialog", { name: "Revoke Codex's key?" });
    fireEvent.click(within(sheet).getByRole("button", { name: "Revoke" }));
    expect(await within(sheet).findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("shows the MCP URL to add in Claude", async () => {
    renderCard(json(200, { keys: [], connections: [] }));
    expect(screen.getByLabelText("MCP URL")).toHaveTextContent(`${window.location.origin}/mcp`);
    expect(await screen.findByText("No agents connected yet.")).toBeInTheDocument();
  });
});

import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ModelKeyCard } from "./ModelKeyCard";
import { limitLine } from "./modelKey";

const none = { source: null, hint: null, limit_usd: null, limit_reset: null };
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function renderCard(...responses: Response[]) {
  const fetch = vi.fn();
  for (const response of responses) fetch.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ModelKeyCard />
    </QueryClientProvider>,
  );
  return fetch;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ModelKeyCard", () => {
  it("keeps the pasted key when OpenRouter refuses it", async () => {
    const fetch = renderCard(
      json(200, none),
      json(422, {
        error: {
          code: "model_key_rejected",
          message: "OpenRouter didn't accept this key.",
          details: [],
        },
      }),
    );
    const field = await screen.findByLabelText("OpenRouter key");
    fireEvent.change(field, { target: { value: "sk-or-synthtypo" } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("OpenRouter didn't accept");
    expect(field).toHaveValue("sk-or-synthtypo");
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ key: "sk-or-synthtypo" });
  });

  it("clears the field and shows only the hint once the key is saved", async () => {
    renderCard(
      json(200, none),
      json(200, { source: "own", hint: "ab12", limit_usd: null, limit_reset: null }),
    );
    const field = await screen.findByLabelText("OpenRouter key");
    fireEvent.change(field, { target: { value: "sk-or-synthown01ab12" } });
    fireEvent.click(screen.getByRole("button", { name: "Save key" }));
    expect(await screen.findByRole("heading", { name: "Your own key" })).toBeVisible();
    expect(screen.getByLabelText("OpenRouter key")).toHaveValue("");
    expect(document.body).not.toHaveTextContent("sk-or-synthown01");
  });

  it("offers no way to change a key Koach provides", async () => {
    renderCard(
      json(200, {
        source: "provisioned",
        hint: "wxyz",
        limit_usd: "10.00",
        limit_reset: "monthly",
      }),
    );
    expect(await screen.findByText(/Up to \$10 a month/)).toBeVisible();
    expect(screen.queryByLabelText("OpenRouter key")).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove key" })).toBeNull();
  });

  it("shows a failed load as a failure, never as no key", async () => {
    renderCard(json(500, { error: { code: "internal_error", message: "x", details: [] } }));
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load your key");
    expect(screen.queryByText("No key yet")).toBeNull();
  });
});

describe("limitLine", () => {
  it("reads a one-off allowance and cents", () => {
    expect(
      limitLine({ source: "provisioned", hint: "abcd", limit_usd: "1.00", limit_reset: null }),
    ).toBe("Up to $1 in all");
    expect(
      limitLine({ source: "provisioned", hint: "abcd", limit_usd: "2.50", limit_reset: "weekly" }),
    ).toBe("Up to $2.50 a week");
  });
});

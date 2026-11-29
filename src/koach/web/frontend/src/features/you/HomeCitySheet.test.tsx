import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { HomeCitySheet } from "./HomeCitySheet";

// Synthetic places in Open-Meteo's shape, as GET /api/places returns them.
const brooklyn = { id: 5110302, name: "Brooklyn", area: "New York, United States" };
const elsewhere = { id: 4001, name: "Brooklyn", area: "Synthetic County 1, United States" };
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const failure = (status: number, code: string) =>
  json(status, { error: { code, message: "x", details: [] } });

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

function renderSheet(place: typeof brooklyn | null, ...responses: Response[]) {
  const fetch = vi.fn();
  for (const response of responses) fetch.mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetch);
  // Koach never asks for the device's location (R4 TDD 6.2).
  const getCurrentPosition = vi.fn();
  vi.stubGlobal("navigator", { ...navigator, geolocation: { getCurrentPosition } });
  const onClose = vi.fn();
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <HomeCitySheet place={place} onClose={onClose} />
    </QueryClientProvider>,
  );
  return { fetch, onClose, client, getCurrentPosition };
}

const field = () => screen.getByLabelText("Search for your city");

describe("HomeCitySheet", () => {
  it("lists the places and saves the one chosen by its ID and the text that found it", async () => {
    const profile = { home_place: elsewhere };
    const { fetch, onClose, client, getCurrentPosition } = renderSheet(
      null,
      json(200, { places: [brooklyn, elsewhere] }),
      json(200, profile),
    );
    expect(
      screen.getByText("Koach sends only this city to Open-Meteo, for forecasts."),
    ).toBeVisible();
    fireEvent.change(field(), { target: { value: "  brooklyn " } });
    const places = await screen.findByRole("list", { name: "Places" });
    expect(within(places).getAllByRole("button")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Place data by Open-Meteo.com" })).toHaveAttribute(
      "href",
      "https://open-meteo.com/",
    );
    expect(String(fetch.mock.calls[0][0])).toBe("/api/places?q=brooklyn");
    // The second Brooklyn, so a mix-up with the first would show.
    fireEvent.click(within(places).getByRole("button", { name: /Synthetic County 1/ }));
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(fetch.mock.calls[1][1].method).toBe("PATCH");
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({
      // The text searched, not the result's name: the server repeats that search.
      home_place: { id: 4001, name: "brooklyn" },
    });
    expect(client.getQueryData(["profile"])).toEqual(profile);
    expect(getCurrentPosition).not.toHaveBeenCalled();
  });

  it("says when no places match", async () => {
    renderSheet(null, json(200, { places: [] }));
    fireEvent.change(field(), { target: { value: "Nowhere" } });
    expect(await screen.findByText("No places match “Nowhere”.")).toBeVisible();
  });

  it("keeps what was typed when the provider is unavailable, and searches again", async () => {
    const { fetch } = renderSheet(
      null,
      failure(502, "weather_unavailable"),
      json(200, { places: [brooklyn] }),
    );
    fireEvent.change(field(), { target: { value: "Brooklyn" } });
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't reach the place search");
    expect(field()).toHaveValue("Brooklyn");
    expect(screen.queryByText(/No places match/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Search again" }));
    expect(await screen.findByRole("list", { name: "Places" })).toBeVisible();
    expect(fetch).toHaveBeenCalledTimes(2);
  });

  it("keeps the sheet open and says so when the place is no longer found, and Enter retries", async () => {
    const { fetch, onClose } = renderSheet(
      null,
      failure(502, "weather_unavailable"),
      json(200, { places: [brooklyn] }),
      failure(422, "place_not_found"),
    );
    fireEvent.change(field(), { target: { value: "Brooklyn" } });
    await screen.findByRole("alert");
    // Enter with the same text searches again rather than doing nothing.
    fireEvent.submit(field());
    const places = await screen.findByRole("list", { name: "Places" });
    fireEvent.click(within(places).getByRole("button", { name: /New York/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That place isn't in the search any more. Search again.",
    );
    expect(onClose).not.toHaveBeenCalled();
    expect(field()).toHaveValue("Brooklyn");
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("asks once before Remove clears the home city, and Keep it changes nothing", async () => {
    const { fetch, onClose } = renderSheet(brooklyn, json(200, { home_place: null }));
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(screen.getByText(/Remove Brooklyn, New York, United States\?/)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Keep it" }));
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove home city" }));
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ home_place: null });
  });
});

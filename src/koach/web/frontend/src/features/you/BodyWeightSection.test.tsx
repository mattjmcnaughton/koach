import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BodyWeightSection } from "./BodyWeightSection";

// Synthetic weights, oldest first as GET /api/entries returns them.
const weight = (id: string, local_date: string, value: string) => ({
  id,
  kind: "measurement",
  local_date,
  local_time: null,
  source: "person",
  agent_id: null,
  created_at: `${local_date}T12:00:00Z`,
  measurement: { kind: "body_weight", value, estimated: [] },
});
const weights = [
  weight("00000000-0000-4000-8000-000000000001", "2026-11-20", "86.4"),
  weight("00000000-0000-4000-8000-000000000002", "2026-11-27", "85.1"),
];
const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** Renders Body weight; each read of the weights waits for the test to answer it. */
function renderWeights() {
  const reads: URL[] = [];
  const answers: ((response: Response | Error) => void)[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string) => {
      const url = new URL(input, "http://koach.test");
      reads.push(url);
      if (url.pathname === "/api/profile") {
        return Promise.resolve(json({ time_zone: "America/New_York", units: "metric" }));
      }
      return new Promise<Response>((resolve, reject) =>
        answers.push((answer) => (answer instanceof Error ? reject(answer) : resolve(answer))),
      );
    }),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <BodyWeightSection />
    </QueryClientProvider>,
  );
  const answer = async (response: Response | Error) => {
    await vi.waitFor(() => expect(answers.length).toBeGreaterThan(0));
    answers.shift()?.(response);
  };
  return { reads, answer };
}

describe("BodyWeightSection", () => {
  it("asks only for the newest five weights, and shows them newest first", async () => {
    const { reads, answer } = renderWeights();
    await answer(json({ entries: weights }));
    const list = await screen.findByRole("list");
    expect(
      within(list)
        .getAllByRole("button")
        .map((b) => b.textContent),
    ).toEqual(["Nov 2785.1 kg", "Nov 2086.4 kg"]);
    // Two reads, and the weights' read names its kind and how many: never the
    // year's whole log, which grows with everything the person records.
    expect(reads.map((url) => url.pathname)).toEqual(["/api/profile", "/api/entries"]);
    const asked = reads[1].searchParams;
    expect([asked.get("measurement_kind"), asked.get("limit")]).toEqual(["body_weight", "5"]);
  });

  it("shows Loading until a slow read answers", async () => {
    const { answer } = renderWeights();
    expect(await screen.findByText("Loading…")).toBeVisible();
    await answer(json({ entries: weights }));
    expect(await screen.findByText("85.1 kg")).toBeVisible();
    expect(screen.queryByText("Loading…")).toBeNull();
  });

  it("says a lost read failed, and Load again reads the weights again", async () => {
    const { reads, answer } = renderWeights();
    await answer(new TypeError("Synthetic lost response"));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Koach couldn't load your weights.");
    expect(screen.queryByText("No weight recorded in the last year.")).toBeNull();
    fireEvent.click(within(alert).getByRole("button", { name: "Load again" }));
    await answer(json({ entries: weights }));
    expect(await screen.findByText("85.1 kg")).toBeVisible();
    expect(reads.filter((url) => url.pathname === "/api/entries")).toHaveLength(2);
  });
});

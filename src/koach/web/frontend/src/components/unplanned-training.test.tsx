import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { UnplannedTraining } from "./unplanned-training";

const sessionId = "00000000-0000-4000-8000-000000000088";
const seasons = [
  {
    id: "current",
    name: "Current season",
    starts_on: "2026-01-01",
    ends_on: null,
    is_current: true,
  },
  {
    id: "previous",
    name: "Previous season",
    starts_on: "2025-01-01",
    ends_on: "2025-12-31",
    is_current: false,
  },
];

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderForm(currentSeasonId?: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <UnplannedTraining sessions={[]} defaultDate="2026-09-21" currentSeasonId={currentSeasonId} />
    </QueryClientProvider>,
  );
  return queryClient;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("UnplannedTraining", () => {
  it("defaults Today to current season and retains exact cardio retry body", async () => {
    const randomUUID = vi.fn(() => sessionId);
    vi.stubGlobal("crypto", { randomUUID });
    const bodies: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string, init?: RequestInit) => {
        if (path === "/api/v1/seasons") return response(seasons);
        bodies.push(String(init?.body));
        if (bodies.length === 1) return response({ detail: "connection interrupted" }, 503);
        const body = JSON.parse(bodies[1]);
        return response(
          {
            id: body.session_id,
            season_id: body.season_id,
            season_name: "Current season",
            performed_on: body.performed_on,
            name: body.name,
            activity_type: body.activity_type,
            performance: body.performance,
            note: body.note,
          },
          201,
        );
      }),
    );
    renderForm("current");

    fireEvent.click(screen.getByRole("button", { name: "Record unplanned activity" }));
    await screen.findByRole("option", { name: "Current season" });
    expect((screen.getByLabelText("Season") as HTMLSelectElement).value).toBe("current");
    fireEvent.change(screen.getByLabelText("Activity name"), {
      target: { value: "Morning ride" },
    });
    fireEvent.change(screen.getByLabelText("Activity type"), { target: { value: "ride" } });
    fireEvent.change(screen.getByLabelText("Actual duration in minutes"), {
      target: { value: "25" },
    });
    fireEvent.change(screen.getByLabelText("Actual distance"), {
      target: { value: "6.500" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save activity" }));

    expect((await screen.findByRole("alert")).textContent).toContain("connection interrupted");
    expect((screen.getByLabelText("Actual distance") as HTMLInputElement).value).toBe("6.500");
    fireEvent.click(screen.getByRole("button", { name: "Save activity" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).toBe(bodies[0]);
    expect(JSON.parse(bodies[0])).toEqual({
      session_id: sessionId,
      season_id: "current",
      performed_on: "2026-09-21",
      name: "Morning ride",
      activity_type: "ride",
      performance: {
        schema_version: 1,
        duration_minutes: 25,
        distance: { value: "6.500", unit: "km" },
      },
      note: null,
    });
    expect(randomUUID).toHaveBeenCalledTimes(1);
  });

  it("requires an explicit season when there is no current season", async () => {
    vi.stubGlobal("crypto", { randomUUID: vi.fn(() => sessionId) });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => response(seasons)),
    );
    renderForm();

    fireEvent.click(screen.getByRole("button", { name: "Record unplanned activity" }));
    expect(await screen.findByText("Choose the season this training belongs to.")).not.toBeNull();
    await screen.findByRole("option", { name: "Previous season" });
    expect((screen.getByLabelText("Season") as HTMLSelectElement).value).toBe("");
    fireEvent.change(screen.getByLabelText("Season"), { target: { value: "previous" } });
    expect((screen.getByLabelText("Season") as HTMLSelectElement).value).toBe("previous");
  });
});

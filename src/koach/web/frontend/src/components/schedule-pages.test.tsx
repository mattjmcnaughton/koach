import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TodayPage } from "./today-page";
import { WeekPage } from "./week-page";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ to, ...props }: React.AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) => (
    <a {...props} href={to} />
  ),
}));

const current = {
  id: "current",
  name: "Current season",
  starts_on: "2026-09-01",
  ends_on: null,
  is_current: true,
  goals: [
    {
      id: "goal",
      season_id: "current",
      description: "Ride steadily",
      strategy: "Keep rides easy",
    },
  ],
};

const emptyDays = Array.from({ length: 7 }, (_, index) => ({
  date: `2026-09-${String(20 + index).padStart(2, "0")}`,
  planned_workouts: [],
  planned_rest: null,
  unplanned_sessions: [],
}));

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderWithQuery(ui: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
  return queryClient;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("TodayPage", () => {
  it("shows current goals and every due season without converting its literal date", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({
          local_date: "2026-09-20",
          current_season: current,
          day: {
            date: "2026-09-20",
            planned_rest: null,
            unplanned_sessions: [],
            planned_workouts: [
              {
                id: "plan",
                season_id: "prior",
                season_name: "Prior season",
                template_id: null,
                planned_on: "2026-09-20",
                name: "Strength work",
                activity_type: "strength",
                prescription: {
                  schema_version: 1,
                  duration_minutes: 50,
                  exercises: [
                    {
                      name: "Squat",
                      sets: [
                        {
                          reps: 5,
                          load: { value: "100.500", unit: "lb", basis: "per_hand" },
                        },
                        {
                          reps: 8,
                          load: { value: "80.250", unit: "kg", basis: "total" },
                        },
                      ],
                    },
                  ],
                },
                outcome: null,
                outcome_note: null,
              },
              {
                id: "open-plan",
                season_id: "current",
                season_name: "Current season",
                template_id: null,
                planned_on: "2026-09-20",
                name: "Open ride",
                activity_type: "ride",
                prescription: { schema_version: 1 },
                outcome: null,
                outcome_note: null,
              },
            ],
          },
        }),
      ),
    );
    renderWithQuery(<TodayPage />);
    expect(await screen.findByRole("heading", { name: "Today" })).not.toBeNull();
    expect(screen.getByText("2026-09-20")).not.toBeNull();
    expect(screen.getByText("Ride steadily")).not.toBeNull();
    expect(screen.getByText("Keep rides easy")).not.toBeNull();
    const commitment = screen.getByText("Strength work").closest("li");
    expect(commitment?.textContent).toContain("Prior season");
    expect(commitment?.textContent).toContain("50 min");
    expect(commitment?.textContent).toContain("Squat");
    expect(commitment?.textContent).toContain("Set 1: 5 reps · 100.500 lb · per hand");
    expect(commitment?.textContent).toContain("Set 2: 8 reps · 80.250 kg · total");
    expect(screen.getByText("Targets left open")).not.toBeNull();
  });
});

describe("WeekPage", () => {
  it("sends exact template, direct and rest requests and keeps a conflict draft", async () => {
    const week = {
      starts_on: "2026-09-20",
      ends_on: "2026-09-26",
      current_season: current,
      days: emptyDays,
    };
    let restAttempts = 0;
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path === "/api/v1/week?starts_on=2026-09-20") return Promise.resolve(jsonResponse(week));
      if (path === "/api/v1/seasons")
        return Promise.resolve(
          jsonResponse([
            { ...current, goals: undefined },
            {
              id: "prior",
              name: "Prior season",
              starts_on: "2026-01-01",
              ends_on: null,
              is_current: false,
            },
          ]),
        );
      if (path === "/api/v1/templates")
        return Promise.resolve(
          jsonResponse([
            {
              id: "ride-template",
              name: "Easy ride",
              activity_type: "ride",
              prescription: {
                schema_version: 1,
                distance: { value: "12.250", unit: "mi" },
              },
              archived_at: null,
            },
          ]),
        );
      if (path === "/api/v1/schedule/workouts" && init?.method === "POST")
        return Promise.resolve(jsonResponse({ id: "created" }, 201));
      if (path === "/api/v1/schedule/rest") {
        restAttempts += 1;
        return Promise.resolve(
          restAttempts === 1
            ? jsonResponse({ detail: "remove planned workouts first" }, 409)
            : jsonResponse({ id: "rest" }, 201),
        );
      }
      return Promise.reject(new Error(`unexpected ${path}`));
    });
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<WeekPage initialStart="2026-09-20" />);
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    expect(await screen.findByText("2026-09-20")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Plan 2026-09-20" }));
    expect(await screen.findByRole("option", { name: "Easy ride" })).not.toBeNull();
    fireEvent.change(screen.getByLabelText("Workout template"), {
      target: { value: "ride-template" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add to schedule" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/schedule/workouts",
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            season_id: "current",
            planned_on: "2026-09-20",
            template_id: "ride-template",
          }),
        }),
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "Plan 2026-09-21" }));
    fireEvent.click(screen.getByLabelText("Enter a workout directly"));
    fireEvent.change(screen.getByLabelText("Workout name"), {
      target: { value: "Windy ride" },
    });
    fireEvent.change(screen.getByLabelText("Activity type"), { target: { value: "ride" } });
    fireEvent.change(screen.getByLabelText("Distance (optional)"), {
      target: { value: "8.750" },
    });
    fireEvent.change(screen.getByLabelText("Distance unit"), { target: { value: "mi" } });
    fireEvent.click(screen.getByRole("button", { name: "Add to schedule" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/schedule/workouts",
        expect.objectContaining({
          body: JSON.stringify({
            season_id: "current",
            planned_on: "2026-09-21",
            name: "Windy ride",
            activity_type: "ride",
            prescription: {
              schema_version: 1,
              distance: { value: "8.750", unit: "mi" },
            },
          }),
        }),
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "Plan 2026-09-22" }));
    fireEvent.click(screen.getByLabelText("Mark planned rest"));
    fireEvent.change(screen.getByLabelText("Season"), { target: { value: "prior" } });
    fireEvent.click(screen.getByRole("button", { name: "Mark planned rest" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "remove planned workouts first",
    );
    expect((screen.getByLabelText("Season") as HTMLSelectElement).value).toBe("prior");
    expect((screen.getByLabelText("Mark planned rest") as HTMLInputElement).checked).toBe(true);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["schedule"] });
  });

  it("removes plans and rest through their exact owner-scoped resources", async () => {
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path === "/api/v1/week?starts_on=2026-09-20") {
        return Promise.resolve(
          jsonResponse({
            starts_on: "2026-09-20",
            ends_on: "2026-09-26",
            current_season: current,
            days: [
              {
                ...emptyDays[0],
                planned_workouts: [
                  {
                    id: "plan-id",
                    season_id: "current",
                    season_name: "Current season",
                    template_id: null,
                    planned_on: "2026-09-20",
                    name: "Strength work",
                    activity_type: "strength",
                    prescription: {
                      schema_version: 1,
                      duration_minutes: 40,
                      exercises: [
                        {
                          name: "Bench",
                          sets: [
                            {
                              reps: 6,
                              load: { value: "75.125", unit: "kg", basis: "total" },
                            },
                          ],
                        },
                      ],
                    },
                    outcome: null,
                    outcome_note: null,
                    actual_session: null,
                  },
                  {
                    id: "recorded-plan-id",
                    season_id: "current",
                    season_name: "Current season",
                    template_id: null,
                    planned_on: "2026-09-20",
                    name: "Recorded ride",
                    activity_type: "ride",
                    prescription: { schema_version: 1, duration_minutes: 30 },
                    outcome: "skipped",
                    outcome_note: "Recovery",
                    actual_session: null,
                  },
                ],
              },
              {
                ...emptyDays[1],
                planned_rest: {
                  id: "rest-id",
                  season_id: "current",
                  season_name: "Current season",
                  planned_on: "2026-09-21",
                },
                unplanned_sessions: [],
              },
              ...emptyDays.slice(2),
            ],
          }),
        );
      }
      if (init?.method === "DELETE") return Promise.resolve(new Response(null, { status: 204 }));
      return Promise.reject(new Error(`unexpected ${path}`));
    });
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<WeekPage initialStart="2026-09-20" />);
    expect(
      (await screen.findByText("Strength work")).closest(".schedule-row")?.textContent,
    ).toContain("Set 1: 6 reps · 75.125 kg · total");
    expect(screen.getByText("Recorded ride")).not.toBeNull();
    expect(screen.queryByRole("button", { name: "Remove Recorded ride 2026-09-20" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Remove Strength work 2026-09-20" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/schedule/workouts/plan-id",
        expect.objectContaining({ method: "DELETE" }),
      ),
    );
    fireEvent.click(screen.getByRole("button", { name: "Remove planned rest 2026-09-21" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/schedule/rest/rest-id",
        expect.objectContaining({ method: "DELETE" }),
      ),
    );
  });
});

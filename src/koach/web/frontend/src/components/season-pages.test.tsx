import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { scheduleKeys } from "../lib/schedule";
import { seasonKeys } from "../lib/seasons";
import { SeasonDetailPage } from "./season-detail-page";
import { SeasonsPage } from "./season-list-page";

vi.mock("@tanstack/react-router", () => ({
  Link: ({
    to,
    params,
    ...props
  }: React.AnchorHTMLAttributes<HTMLAnchorElement> & {
    to: string;
    params?: { seasonId: string };
  }) => <a {...props} href={to.replace("$seasonId", params?.seasonId ?? "")} />,
}));

const account = { id: "owner-id", time_zone: "America/New_York" };

function renderWithQuery(ui: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
  return queryClient;
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("SeasonsPage", () => {
  it("shows setup, preserves a failed creation, and refreshes season queries", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(null))
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(jsonResponse({ detail: [{ msg: "name is too long" }] }, 422))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            id: "season-1",
            name: "2026 Q3",
            starts_on: "2026-07-01",
            ends_on: "2026-09-30",
            is_current: false,
          },
          201,
        ),
      )
      .mockResolvedValueOnce(jsonResponse(null))
      .mockResolvedValueOnce(
        jsonResponse([
          {
            id: "season-1",
            name: "2026 Q3",
            starts_on: "2026-07-01",
            ends_on: "2026-09-30",
            is_current: false,
          },
        ]),
      );
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<SeasonsPage account={account} />);
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");

    expect(
      await screen.findByRole("heading", { name: "Set the season you’re in." }),
    ).not.toBeNull();
    const name = screen.getByLabelText("Season name");
    fireEvent.change(name, { target: { value: "2026 Q3" } });
    fireEvent.change(screen.getByLabelText("Start date"), {
      target: { value: "2026-07-01" },
    });
    fireEvent.change(screen.getByLabelText("End date (optional)"), {
      target: { value: "2026-09-30" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create season" }));
    expect((await screen.findByRole("alert")).textContent).toContain("name is too long");
    expect((name as HTMLInputElement).value).toBe("2026 Q3");

    fireEvent.click(screen.getByRole("button", { name: "Create season" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "2026 Q3" })).not.toBeNull());
    expect((name as HTMLInputElement).value).toBe("");
    expect(
      fetchMock.mock.calls.filter(([path]) => path === "/api/v1/seasons/current"),
    ).toHaveLength(2);
    expect(
      fetchMock.mock.calls.filter(
        ([path, init]) => path === "/api/v1/seasons" && init === undefined,
      ),
    ).toHaveLength(2);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/seasons",
      expect.objectContaining({ method: "POST" }),
    );
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: seasonKeys.all });
  });

  it("selects the listed season and refetches the current summary and list", async () => {
    const current = {
      id: "current",
      name: "2026 Q3",
      starts_on: "2026-07-01",
      ends_on: null,
      is_current: true,
    };
    const previous = {
      id: "previous",
      name: "2026 Q2",
      starts_on: "2026-04-01",
      ends_on: "2026-06-30",
      is_current: false,
    };
    let selectedPrevious = false;
    const fetchMock = vi.fn((path: string, _init?: RequestInit) => {
      if (path === "/api/v1/seasons/previous/select-current") {
        selectedPrevious = true;
        return Promise.resolve(jsonResponse({ ...previous, is_current: true }));
      }
      if (path.endsWith("/current")) {
        return Promise.resolve(
          jsonResponse(
            selectedPrevious
              ? { ...previous, is_current: true, goals: [] }
              : {
                  ...current,
                  goals: [
                    {
                      id: "goal",
                      season_id: "current",
                      description: "Start cycling",
                      strategy: "Short rides",
                    },
                  ],
                },
          ),
        );
      }
      return Promise.resolve(
        jsonResponse([
          { ...current, is_current: !selectedPrevious },
          { ...previous, is_current: selectedPrevious },
        ]),
      );
    });
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<SeasonsPage account={account} />);
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");

    expect(await screen.findByRole("heading", { name: "2026 Q3" })).not.toBeNull();
    expect(screen.getByText("Start cycling")).not.toBeNull();
    expect(screen.getByRole("link", { name: "2026 Q2" }).getAttribute("href")).toBe(
      "/seasons/previous",
    );
    fireEvent.click(screen.getByRole("button", { name: "Make current" }));

    expect(await screen.findByRole("heading", { name: "2026 Q2" })).not.toBeNull();
    expect(screen.getByRole("link", { name: "2026 Q2" }).closest("li")?.textContent).toContain(
      "Current",
    );
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/seasons/previous/select-current",
      expect.objectContaining({ method: "POST" }),
    );
    expect(
      fetchMock.mock.calls.filter(([path]) => path === "/api/v1/seasons/current"),
    ).toHaveLength(2);
    expect(
      fetchMock.mock.calls.filter(
        ([path, init]) => path === "/api/v1/seasons" && init === undefined,
      ),
    ).toHaveLength(2);
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: seasonKeys.all });
  });
});

describe("SeasonDetailPage", () => {
  it("cancels or saves a season edit and refetches its detail", async () => {
    const season = {
      id: "season-1",
      name: "2026 Q3",
      starts_on: "2026-07-01",
      ends_on: null,
      is_current: false,
      goals: [
        {
          id: "goal-1",
          season_id: "season-1",
          description: "Start cycling",
          strategy: "Short rides",
        },
      ],
    };
    const updatedSeason = { ...season, name: "2026 summer", ends_on: "2026-10-01" };
    let detailReads = 0;
    let patchAttempts = 0;
    let saved = false;
    let historyReads = 0;
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.startsWith("/api/v1/history?season_id=")) {
        historyReads += 1;
        return Promise.resolve(
          jsonResponse({
            entries: [
              {
                kind: "planned",
                effective_on: "2026-09-20",
                workout: {
                  id: "history-plan",
                  season_id: season.id,
                  season_name: saved ? updatedSeason.name : season.name,
                  template_id: null,
                  planned_on: "2026-09-20",
                  name: "History walk",
                  activity_type: "walk",
                  prescription: { schema_version: 1 },
                  outcome: "skipped",
                  outcome_note: null,
                  actual_session: null,
                },
              },
            ],
          }),
        );
      }
      if (init?.method === "PATCH") {
        patchAttempts += 1;
        if (patchAttempts === 2) saved = true;
        return Promise.resolve(
          patchAttempts === 1
            ? jsonResponse({ detail: [{ msg: "end date is invalid" }] }, 422)
            : jsonResponse(updatedSeason),
        );
      }
      detailReads += 1;
      return Promise.resolve(jsonResponse(detailReads === 1 ? season : updatedSeason));
    });
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<SeasonDetailPage seasonId="season-1" />);
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");

    fireEvent.click(await screen.findByRole("button", { name: "Edit season" }));
    fireEvent.change(screen.getByLabelText("Season name"), {
      target: { value: "discarded draft" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cancel season edit" }));
    expect(screen.getByRole("heading", { name: "2026 Q3" })).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Edit season" }));
    const name = screen.getByLabelText("Season name");
    expect((name as HTMLInputElement).value).toBe("2026 Q3");
    fireEvent.change(name, { target: { value: "2026 summer" } });
    fireEvent.change(screen.getByLabelText("End date (optional)"), {
      target: { value: "2026-10-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save season" }));
    expect((await screen.findByRole("alert")).textContent).toContain("end date is invalid");
    expect((name as HTMLInputElement).value).toBe("2026 summer");
    expect((screen.getByLabelText("End date (optional)") as HTMLInputElement).value).toBe(
      "2026-10-01",
    );
    fireEvent.click(screen.getByRole("button", { name: "Save season" }));

    expect(await screen.findByRole("heading", { name: "2026 summer" })).not.toBeNull();
    expect(screen.getByText("2026-07-01 to 2026-10-01")).not.toBeNull();
    await waitFor(() =>
      expect(document.querySelector(".history-date")?.textContent).toContain("2026 summer"),
    );
    expect(historyReads).toBe(2);
    expect(
      fetchMock.mock.calls.filter(
        ([path, init]) => path === "/api/v1/seasons/season-1" && init === undefined,
      ),
    ).toHaveLength(2);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/seasons/season-1",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({
          name: "2026 summer",
          starts_on: "2026-07-01",
          ends_on: "2026-10-01",
        }),
      }),
    );
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: seasonKeys.all });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: scheduleKeys.all });
  });

  it("cancels a goal edit, preserves a failed draft, then saves and refetches detail", async () => {
    const season = {
      id: "season-1",
      name: "2026 Q3",
      starts_on: "2026-07-01",
      ends_on: null,
      is_current: false,
      goals: [
        {
          id: "goal-1",
          season_id: "season-1",
          description: "Start cycling",
          strategy: "Short rides",
        },
      ],
    };
    const savedSeason = {
      ...season,
      goals: [{ ...season.goals[0], strategy: "Weekend café rides" }],
    };
    let detailReads = 0;
    let patchAttempts = 0;
    const fetchMock = vi.fn((path: string, init?: RequestInit) => {
      if (path.startsWith("/api/v1/history?season_id=")) {
        return Promise.resolve(jsonResponse({ entries: [] }));
      }
      if (init?.method === "PATCH") {
        patchAttempts += 1;
        return Promise.resolve(
          patchAttempts === 1
            ? jsonResponse({ detail: [{ msg: "strategy is too long" }] }, 422)
            : jsonResponse(savedSeason.goals[0]),
        );
      }
      detailReads += 1;
      return Promise.resolve(jsonResponse(detailReads === 1 ? season : savedSeason));
    });
    vi.stubGlobal("fetch", fetchMock);
    const queryClient = renderWithQuery(<SeasonDetailPage seasonId="season-1" />);
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");

    fireEvent.click(await screen.findByRole("button", { name: "Edit Start cycling" }));
    let strategy = screen.getByLabelText("Strategy (optional)", {
      selector: "#goal-goal-1-strategy",
    });
    fireEvent.change(strategy, { target: { value: "discarded draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel goal edit" }));
    expect(screen.getByText("Short rides")).not.toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Edit Start cycling" }));
    strategy = screen.getByLabelText("Strategy (optional)", {
      selector: "#goal-goal-1-strategy",
    });
    expect((strategy as HTMLTextAreaElement).value).toBe("Short rides");
    fireEvent.change(strategy, { target: { value: "A strategy that should remain" } });
    fireEvent.click(screen.getByRole("button", { name: "Save goal" }));
    expect((await screen.findByRole("alert")).textContent).toContain("strategy is too long");
    expect((strategy as HTMLTextAreaElement).value).toBe("A strategy that should remain");

    fireEvent.change(strategy, { target: { value: "Weekend café rides" } });
    fireEvent.click(screen.getByRole("button", { name: "Save goal" }));
    expect(await screen.findByText("Weekend café rides")).not.toBeNull();
    expect(
      fetchMock.mock.calls.filter(
        ([path, init]) => path === "/api/v1/seasons/season-1" && init === undefined,
      ),
    ).toHaveLength(2);
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/seasons/season-1/goals/goal-1",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({
          description: "Start cycling",
          strategy: "Weekend café rides",
        }),
      }),
    );
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: seasonKeys.all });
  });
});

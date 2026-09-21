import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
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

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("SeasonsPage", () => {
  it("shows setup, preserves a failed creation, and refreshes season queries", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response("null", { status: 200 }))
      .mockResolvedValueOnce(
        new Response("[]", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: [{ msg: "name is too long" }] }), {
          status: 422,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "season-1",
            name: "2026 Q3",
            starts_on: "2026-07-01",
            ends_on: "2026-09-30",
            is_current: false,
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        ),
      )
      .mockResolvedValueOnce(new Response("null", { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "season-1",
              name: "2026 Q3",
              starts_on: "2026-07-01",
              ends_on: "2026-09-30",
              is_current: false,
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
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

  it("renders a compact current summary and previous season access", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((path: string) =>
        Promise.resolve(
          new Response(
            JSON.stringify(
              path.endsWith("/current")
                ? {
                    id: "current",
                    name: "2026 Q3",
                    starts_on: "2026-07-01",
                    ends_on: null,
                    is_current: true,
                    goals: [
                      {
                        id: "goal",
                        season_id: "current",
                        description: "Start cycling",
                        strategy: "Short rides",
                      },
                    ],
                  }
                : [
                    {
                      id: "current",
                      name: "2026 Q3",
                      starts_on: "2026-07-01",
                      ends_on: null,
                      is_current: true,
                    },
                    {
                      id: "previous",
                      name: "2026 Q2",
                      starts_on: "2026-04-01",
                      ends_on: "2026-06-30",
                      is_current: false,
                    },
                  ],
            ),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        ),
      ),
    );
    renderWithQuery(<SeasonsPage account={account} />);

    expect(await screen.findByRole("heading", { name: "2026 Q3" })).not.toBeNull();
    expect(screen.getByText("Start cycling")).not.toBeNull();
    expect(screen.getByRole("link", { name: "2026 Q2" }).getAttribute("href")).toBe(
      "/seasons/previous",
    );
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
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify(season), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: [{ msg: "end date is invalid" }] }), {
          status: 422,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(updatedSeason), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(updatedSeason), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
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
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify(season), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: [{ msg: "strategy is too long" }] }), {
          status: 422,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(savedSeason.goals[0]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(savedSeason), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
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

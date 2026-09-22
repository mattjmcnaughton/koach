import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HistoryPage } from "./history-page";

const plan = {
  id: "plan-id",
  season_id: "previous",
  season_name: "Previous season",
  template_id: "template-id",
  planned_on: "2026-09-20",
  name: "Strength A",
  activity_type: "strength",
  prescription: {
    schema_version: 1,
    exercises: [
      {
        name: "Squat",
        sets: [{ reps: 5, load: { value: "100.500", unit: "lb", basis: "per_hand" } }],
      },
    ],
  },
  outcome: "partial",
  outcome_note: null,
  actual_session: {
    id: "session-id",
    performed_on: "2026-09-22",
    name: "Strength A",
    activity_type: "strength",
    performance: {
      schema_version: 1,
      exercises: [
        {
          name: "Carry",
          sets: [{ load: { value: "80.250", unit: "kg", basis: "total" } }],
        },
      ],
    },
    note: "Original note",
  },
} as const;

const skipped = {
  ...plan,
  id: "skipped-id",
  planned_on: "2026-09-21",
  name: "Recovery run",
  activity_type: "run",
  prescription: { schema_version: 1 },
  outcome: "skipped",
  outcome_note: "Needed recovery.",
  actual_session: null,
} as const;

const unplanned = {
  id: "unplanned-id",
  season_id: "current",
  season_name: "Current season",
  performed_on: "2026-09-19",
  name: "Morning ride",
  activity_type: "ride",
  performance: {
    schema_version: 1,
    duration_minutes: 25,
    distance: { value: "6.500", unit: "km" },
  },
  note: "Cool morning.",
} as const;

const history = {
  entries: [
    { kind: "planned", effective_on: "2026-09-22", workout: plan },
    { kind: "planned", effective_on: "2026-09-21", workout: skipped },
    { kind: "unplanned", effective_on: "2026-09-19", session: unplanned },
  ],
};

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderHistory(seasonId?: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  render(
    <QueryClientProvider client={queryClient}>
      <HistoryPage seasonId={seasonId} />
    </QueryClientProvider>,
  );
  return invalidate;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("HistoryPage", () => {
  it("renders reverse-effective records once with original and actual details", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response(history));
    vi.stubGlobal("fetch", fetchMock);
    renderHistory("previous");

    expect(await screen.findByRole("heading", { name: "Training history" })).not.toBeNull();
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/history?season_id=previous", undefined);
    const records = screen.getAllByRole("listitem");
    expect(records).toHaveLength(3);
    expect(records[0].textContent).toContain("Strength A");
    expect(records[0].textContent).toContain("Planned 2026-09-20");
    expect(records[0].textContent).toContain("Performed 2026-09-22");
    expect(records[0].textContent).toContain("Previous season");
    expect(records[0].textContent).toContain("100.500 lb");
    expect(records[0].textContent).toContain("80.250 kg");
    expect(records[1].textContent).toContain("Skipped");
    expect(records[2].textContent).toContain("6.500 km");
  });

  it("keeps a planned edit draft after failure, retries the same ID, and never prefills targets", async () => {
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      if (!init) return response(history);
      bodies.push(String(init.body));
      if (bodies.length === 1) return response({ detail: "connection interrupted" }, 503);
      return response({ ...plan, actual_session: { ...plan.actual_session, note: "Raw edit" } });
    });
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderHistory();
    await screen.findByText("Strength A");

    fireEvent.click(screen.getByRole("button", { name: "Edit Strength A" }));
    expect((screen.getByLabelText("Actual exercise 1 set 1 load") as HTMLInputElement).value).toBe(
      "80.250",
    );
    expect(screen.queryByDisplayValue("100.500")).toBeNull();
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 load"), {
      target: { value: "81.250" },
    });
    fireEvent.change(screen.getByLabelText("Note (optional)"), {
      target: { value: "  Raw edit  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));

    expect((await screen.findByRole("alert")).textContent).toContain("connection interrupted");
    expect((screen.getByLabelText("Actual exercise 1 set 1 load") as HTMLInputElement).value).toBe(
      "81.250",
    );
    expect((screen.getByLabelText("Note (optional)") as HTMLTextAreaElement).value).toBe(
      "  Raw edit  ",
    );
    expect(invalidate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).toBe(bodies[0]);
    expect(JSON.parse(bodies[0])).toEqual({
      outcome: "partial",
      session_id: "session-id",
      performed_on: "2026-09-22",
      performance: {
        schema_version: 1,
        exercises: [
          {
            name: "Carry",
            sets: [{ load: { value: "81.250", unit: "kg", basis: "total" } }],
          },
        ],
      },
      note: "  Raw edit  ",
    });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["schedule"] });
    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("cancels without mutation and requires explicit discard confirmation", async () => {
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      if (!init) return response(history);
      return response({
        ...plan,
        outcome: "skipped",
        outcome_note: "Recovery",
        actual_session: null,
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderHistory();
    await screen.findByText("Strength A");

    fireEvent.click(screen.getByRole("button", { name: "Edit Strength A" }));
    fireEvent.change(screen.getByLabelText("Note (optional)"), { target: { value: "Changed" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel correction" }));
    expect(screen.getByText("Original note")).not.toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(invalidate).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Edit Strength A" }));
    fireEvent.click(screen.getByLabelText("Skipped"));
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Confirm discarding the existing actual session",
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByLabelText("Confirm discarding existing actual details"));
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "PATCH")).toHaveLength(1),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/schedule/workouts/plan-id/record",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ outcome: "skipped", reason: "Original note", discard_actual: true }),
      }),
    );
    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("requires the same explicit confirmation before returning a session to unrecorded", async () => {
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      if (!init) return response({ entries: [history.entries[0]] });
      return response({ ...plan, outcome: null, actual_session: null });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderHistory();
    await screen.findByText("Strength A");
    fireEvent.click(screen.getByRole("button", { name: "Edit Strength A" }));
    fireEvent.click(screen.getByLabelText("Unrecorded"));
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Confirm discarding the existing actual session",
    );
    fireEvent.click(screen.getByLabelText("Confirm discarding existing actual details"));
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/schedule/workouts/plan-id/record",
        expect.objectContaining({
          method: "PATCH",
          body: JSON.stringify({ outcome: "unrecorded", discard_actual: true }),
        }),
      ),
    );
  });

  it("keeps one new UUID across a failed skipped-to-session retry", async () => {
    const randomUUID = vi.fn(() => "00000000-0000-4000-8000-000000000099");
    vi.stubGlobal("crypto", { randomUUID });
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      if (!init) return response({ entries: [history.entries[1]] });
      bodies.push(String(init.body));
      if (bodies.length === 1) return response({ detail: "lost response" }, 503);
      const sent = JSON.parse(String(init.body));
      return response({
        ...skipped,
        outcome: "completed",
        outcome_note: null,
        actual_session: {
          id: sent.session_id,
          performed_on: sent.performed_on,
          name: skipped.name,
          activity_type: skipped.activity_type,
          performance: sent.performance,
          note: sent.note,
        },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderHistory();
    await screen.findByText("Recovery run");
    fireEvent.click(screen.getByRole("button", { name: "Edit Recovery run" }));
    fireEvent.click(screen.getByLabelText("Completed"));
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).toBe(bodies[0]);
    expect(JSON.parse(bodies[0]).session_id).toBe("00000000-0000-4000-8000-000000000099");
    expect(randomUUID).toHaveBeenCalledTimes(1);
  });

  it("edits an unplanned session in place without sending identity or season", async () => {
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      if (!init) return response({ entries: [history.entries[2]] });
      bodies.push(String(init.body));
      return response({ ...unplanned, ...JSON.parse(String(init.body)) });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderHistory();
    await screen.findByText("Morning ride");
    fireEvent.click(screen.getByRole("button", { name: "Edit Morning ride" }));
    expect((screen.getByLabelText("Actual distance") as HTMLInputElement).value).toBe("6.500");
    fireEvent.change(screen.getByLabelText("Actual distance"), { target: { value: "6.750" } });
    fireEvent.change(screen.getByLabelText("Activity name"), { target: { value: "Evening ride" } });
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/training/sessions/unplanned-id",
      expect.objectContaining({ method: "PATCH" }),
    );
    expect(JSON.parse(bodies[0])).toEqual({
      performed_on: "2026-09-19",
      name: "Evening ride",
      activity_type: "ride",
      performance: {
        schema_version: 1,
        duration_minutes: 25,
        distance: { value: "6.750", unit: "km" },
      },
      note: "Cool morning.",
    });
  });

  it("preserves every unplanned draft field after failure and cancel restores saved display", async () => {
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      if (!init) return response({ entries: [history.entries[2]] });
      bodies.push(String(init.body));
      if (bodies.length === 1) return response({ detail: "save failed" }, 503);
      const sent = JSON.parse(String(init.body));
      return response({
        ...unplanned,
        ...sent,
        season_id: unplanned.season_id,
        season_name: unplanned.season_name,
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderHistory();
    await screen.findByText("Morning ride");
    fireEvent.click(screen.getByRole("button", { name: "Edit Morning ride" }));
    fireEvent.change(screen.getByLabelText("Activity name"), { target: { value: "Discard me" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel correction" }));
    expect(screen.getByText("Morning ride")).not.toBeNull();
    expect(bodies).toHaveLength(0);
    expect(invalidate).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Edit Morning ride" }));
    fireEvent.change(screen.getByLabelText("Performed date"), {
      target: { value: "2026-09-26" },
    });
    fireEvent.change(screen.getByLabelText("Activity name"), {
      target: { value: "  Corrected lift  " },
    });
    fireEvent.change(screen.getByLabelText("Activity type"), { target: { value: "strength" } });
    expect(screen.queryByLabelText("Actual distance")).toBeNull();
    expect((screen.getByLabelText("Actual duration in minutes") as HTMLInputElement).value).toBe(
      "",
    );
    fireEvent.click(screen.getByRole("button", { name: "Add actual exercise" }));
    fireEvent.change(screen.getByLabelText("Actual exercise 1 name"), {
      target: { value: "Carry" },
    });
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 load"), {
      target: { value: "70.500" },
    });
    fireEvent.change(screen.getByLabelText("Note (optional)"), {
      target: { value: "  Raw correction  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    expect((await screen.findByRole("alert")).textContent).toContain("save failed");
    expect((screen.getByLabelText("Performed date") as HTMLInputElement).value).toBe("2026-09-26");
    expect((screen.getByLabelText("Activity name") as HTMLInputElement).value).toBe(
      "  Corrected lift  ",
    );
    expect((screen.getByLabelText("Activity type") as HTMLSelectElement).value).toBe("strength");
    expect((screen.getByLabelText("Actual exercise 1 set 1 load") as HTMLInputElement).value).toBe(
      "70.500",
    );
    expect((screen.getByLabelText("Note (optional)") as HTMLTextAreaElement).value).toBe(
      "  Raw correction  ",
    );
    expect(invalidate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).toBe(bodies[0]);
    expect(JSON.parse(bodies[0])).toEqual({
      performed_on: "2026-09-26",
      name: "  Corrected lift  ",
      activity_type: "strength",
      performance: {
        schema_version: 1,
        exercises: [
          {
            name: "Carry",
            sets: [{ load: { value: "70.500", unit: "kg", basis: "total" } }],
          },
        ],
      },
      note: "  Raw correction  ",
    });
    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("renders quick unknown actuals and replacement identity beside the untouched plan", async () => {
    const quick = {
      ...plan,
      id: "quick-id",
      outcome: "completed",
      actual_session: {
        ...plan.actual_session,
        id: "quick-session",
        performance: { schema_version: 1, exercises: [] },
        note: null,
      },
    };
    const replacement = {
      ...plan,
      id: "replacement-id",
      outcome: "replaced",
      actual_session: {
        id: "replacement-session",
        performed_on: "2026-09-23",
        name: "Evening ride",
        activity_type: "ride",
        performance: { schema_version: 1 },
        note: null,
      },
    };
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        response({
          entries: [
            { kind: "planned", effective_on: "2026-09-23", workout: replacement },
            { kind: "planned", effective_on: "2026-09-22", workout: quick },
          ],
        }),
      ),
    );
    renderHistory();
    const records = await screen.findAllByRole("listitem");
    expect(records[0].textContent).toContain("Strength A");
    expect(records[0].textContent).toContain("Evening ride");
    expect(records[0].textContent).toContain("Replaced");
    expect(records[1].textContent).toContain("Detailed measurements not recorded");
    expect(records[1].textContent).toContain("100.500 lb");
  });
});

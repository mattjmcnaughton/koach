import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PlannedWorkout } from "../lib/schedule";
import { WorkoutRecord } from "./workout-record";

const plan: PlannedWorkout = {
  id: "plan-id",
  season_id: "season-id",
  season_name: "2026 focus",
  template_id: "template-id",
  planned_on: "2026-09-21",
  name: "Strength A",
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
        ],
      },
    ],
  },
  outcome: null,
  outcome_note: null,
  actual_session: null,
};

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderRecord() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidate = vi.spyOn(queryClient, "invalidateQueries");
  render(
    <QueryClientProvider client={queryClient}>
      <WorkoutRecord plan={plan} />
    </QueryClientProvider>,
  );
  return invalidate;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("WorkoutRecord", () => {
  it.each([
    {
      name: "completed",
      label: "Completed",
      body: {
        outcome: "completed",
        session_id: "00000000-0000-4000-8000-000000000007",
        performed_on: "2026-09-23",
        performance: { schema_version: 1, exercises: [], duration_minutes: 35 },
        note: "Felt controlled.",
      },
    },
    {
      name: "partial",
      label: "Partly completed",
      body: {
        outcome: "partial",
        session_id: "00000000-0000-4000-8000-000000000007",
        performed_on: "2026-09-23",
        performance: { schema_version: 1, exercises: [], duration_minutes: 35 },
        note: "Felt controlled.",
      },
    },
    {
      name: "skipped",
      label: "Skipped",
      body: { outcome: "skipped", reason: "Needed recovery." },
    },
    {
      name: "replaced",
      label: "Replaced",
      body: {
        outcome: "replaced",
        session_id: "00000000-0000-4000-8000-000000000007",
        performed_on: "2026-09-23",
        performance: { schema_version: 1, duration_minutes: 35 },
        note: "Felt controlled.",
        actual_name: "Lunch ride",
        actual_activity_type: "ride",
      },
    },
  ])("sends the exact $name first-save payload", async ({ name, label, body }) => {
    vi.stubGlobal("crypto", {
      randomUUID: vi.fn(() => "00000000-0000-4000-8000-000000000007"),
    });
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      const sent = JSON.parse(String(init?.body));
      const skipped = sent.outcome === "skipped";
      return response({
        ...plan,
        outcome: sent.outcome,
        outcome_note: skipped ? "Needed recovery." : null,
        actual_session: skipped
          ? null
          : {
              id: sent.session_id,
              performed_on: sent.performed_on,
              name: sent.actual_name ?? plan.name,
              activity_type: sent.actual_activity_type ?? plan.activity_type,
              performance: sent.performance,
              note: sent.note ?? null,
            },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByLabelText(label));
    if (name === "skipped") {
      fireEvent.change(screen.getByLabelText("Reason (optional)"), {
        target: { value: "Needed recovery." },
      });
    } else {
      fireEvent.change(screen.getByLabelText("Performed date"), {
        target: { value: "2026-09-23" },
      });
      fireEvent.change(screen.getByLabelText("Actual duration in minutes"), {
        target: { value: "35" },
      });
      fireEvent.change(screen.getByLabelText("Note (optional)"), {
        target: { value: "Felt controlled." },
      });
      if (name === "replaced") {
        fireEvent.change(screen.getByLabelText("Actual workout name"), {
          target: { value: "Lunch ride" },
        });
        fireEvent.change(screen.getByLabelText("Actual activity type"), {
          target: { value: "ride" },
        });
      }
    }
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/schedule/workouts/plan-id/record",
        expect.objectContaining({ method: "POST", body: JSON.stringify(body) }),
      ),
    );
    expect(await screen.findByText("Recorded actual")).not.toBeNull();
    expect(screen.getByText("Original target")).not.toBeNull();
    expect(screen.getByText("50 min")).not.toBeNull();
    expect(screen.getByText("Set 1: 5 reps · 100.500 lb · per hand")).not.toBeNull();
    if (name === "skipped") {
      expect(screen.getByText("Needed recovery.")).not.toBeNull();
    } else {
      expect(screen.getByText("35 min")).not.toBeNull();
      if (name !== "replaced") {
        expect(screen.getByText("Detailed measurements not recorded")).not.toBeNull();
      }
    }
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["schedule"] });
  });

  it("keeps the UUID and raw draft after failure, then renders the normalized retry", async () => {
    const randomUUID = vi.fn(() => "00000000-0000-4000-8000-000000000008");
    vi.stubGlobal("crypto", { randomUUID });
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      bodies.push(String(init?.body));
      if (bodies.length === 1) return response({ detail: "connection interrupted" }, 503);
      return response({
        ...plan,
        outcome: "partial",
        actual_session: {
          id: "00000000-0000-4000-8000-000000000008",
          performed_on: "2026-09-22",
          name: "Strength A",
          activity_type: "strength",
          performance: { schema_version: 1, exercises: [], duration_minutes: 20 },
          note: "Raw draft",
        },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByLabelText("Partly completed"));
    fireEvent.change(screen.getByLabelText("Performed date"), {
      target: { value: "2026-09-22" },
    });
    fireEvent.change(screen.getByLabelText("Actual duration in minutes"), {
      target: { value: "20" },
    });
    fireEvent.change(screen.getByLabelText("Note (optional)"), {
      target: { value: "  Raw draft  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    expect((await screen.findByRole("alert")).textContent).toContain("connection interrupted");
    expect((screen.getByLabelText("Note (optional)") as HTMLTextAreaElement).value).toBe(
      "  Raw draft  ",
    );
    expect((screen.getByLabelText("Actual duration in minutes") as HTMLInputElement).value).toBe(
      "20",
    );
    expect(invalidate).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Save record" }));
    expect(await screen.findByText("Recorded actual")).not.toBeNull();
    expect(screen.getByText("Raw draft")).not.toBeNull();
    expect(bodies).toHaveLength(2);
    expect(bodies[1]).toBe(bodies[0]);
    expect(randomUUID).toHaveBeenCalledTimes(1);
    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("keeps every replacement field and UUID across failure and retry", async () => {
    const sessionId = "00000000-0000-4000-8000-000000000010";
    const randomUUID = vi.fn(() => sessionId);
    vi.stubGlobal("crypto", { randomUUID });
    const bodies: string[] = [];
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      bodies.push(String(init?.body));
      if (bodies.length === 1) return response({ detail: "connection interrupted" }, 503);
      return response({
        ...plan,
        outcome: "replaced",
        actual_session: {
          id: sessionId,
          performed_on: "2026-09-24",
          name: "Lunch ride",
          activity_type: "ride",
          performance: { schema_version: 1, duration_minutes: 25 },
          note: "Outside instead.",
        },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByLabelText("Replaced"));
    fireEvent.change(screen.getByLabelText("Actual workout name"), {
      target: { value: "  Lunch ride  " },
    });
    fireEvent.change(screen.getByLabelText("Actual activity type"), {
      target: { value: "ride" },
    });
    fireEvent.change(screen.getByLabelText("Performed date"), {
      target: { value: "2026-09-24" },
    });
    fireEvent.change(screen.getByLabelText("Actual duration in minutes"), {
      target: { value: "25" },
    });
    fireEvent.change(screen.getByLabelText("Note (optional)"), {
      target: { value: "  Outside instead.  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    expect((await screen.findByRole("alert")).textContent).toContain("connection interrupted");
    expect((screen.getByLabelText("Replaced") as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText("Actual workout name") as HTMLInputElement).value).toBe(
      "  Lunch ride  ",
    );
    expect((screen.getByLabelText("Actual activity type") as HTMLSelectElement).value).toBe("ride");
    expect((screen.getByLabelText("Performed date") as HTMLInputElement).value).toBe("2026-09-24");
    expect((screen.getByLabelText("Actual duration in minutes") as HTMLInputElement).value).toBe(
      "25",
    );
    expect((screen.getByLabelText("Note (optional)") as HTMLTextAreaElement).value).toBe(
      "  Outside instead.  ",
    );
    expect(invalidate).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Save record" }));
    expect(await screen.findByText("Recorded actual")).not.toBeNull();
    expect(screen.getByText("Lunch ride · ride")).not.toBeNull();
    expect(screen.getByText("Outside instead.")).not.toBeNull();
    expect(bodies).toHaveLength(2);
    expect(bodies[0]).toBe(
      JSON.stringify({
        outcome: "replaced",
        session_id: sessionId,
        performed_on: "2026-09-24",
        performance: { schema_version: 1, duration_minutes: 25 },
        note: "  Outside instead.  ",
        actual_name: "  Lunch ride  ",
        actual_activity_type: "ride",
      }),
    );
    expect(bodies[1]).toBe(bodies[0]);
    expect(randomUUID).toHaveBeenCalledTimes(1);
    expect(invalidate).toHaveBeenCalledTimes(1);
  });

  it("cancels an unsaved replacement without a request or invalidation", () => {
    vi.stubGlobal("crypto", { randomUUID: vi.fn(() => uuid) });
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const invalidate = renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByLabelText("Replaced"));
    fireEvent.change(screen.getByLabelText("Actual workout name"), {
      target: { value: "Unsaved ride" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cancel recording" }));

    expect(screen.queryByLabelText("Actual workout name")).toBeNull();
    expect(screen.getByRole("button", { name: "Record Strength A" })).not.toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(invalidate).not.toHaveBeenCalled();
  });

  it("sends exact detailed strength work without copying the target", async () => {
    vi.stubGlobal("crypto", { randomUUID: vi.fn(() => uuid) });
    const bodies: Record<string, unknown>[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_path: string, init?: RequestInit) => {
        const sent = JSON.parse(String(init?.body));
        bodies.push(sent);
        return response({
          ...plan,
          outcome: "partial",
          actual_session: {
            id: sent.session_id,
            performed_on: sent.performed_on,
            name: plan.name,
            activity_type: "strength",
            performance: sent.performance,
            note: null,
          },
        });
      }),
    );
    renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByLabelText("Partly completed"));
    fireEvent.click(screen.getByRole("button", { name: "Add actual exercise" }));
    fireEvent.change(screen.getByLabelText("Actual exercise 1 name"), {
      target: { value: "Front squat" },
    });
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 reps"), {
      target: { value: "4" },
    });
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 load"), {
      target: { value: "80.250" },
    });
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 basis"), {
      target: { value: "per_hand" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    expect(await screen.findByText("Front squat")).not.toBeNull();
    expect(screen.getByText("Set 1: 4 reps · 80.250 kg · per hand")).not.toBeNull();
    expect(screen.getByText("Set 1: 5 reps · 100.500 lb · per hand")).not.toBeNull();
    expect(bodies[0]).toMatchObject({
      performance: {
        schema_version: 1,
        exercises: [
          {
            name: "Front squat",
            sets: [
              {
                reps: 4,
                load: { value: "80.250", unit: "kg", basis: "per_hand" },
              },
            ],
          },
        ],
      },
    });
  });

  it("rejects a blank added actual set and keeps the draft", async () => {
    vi.stubGlobal("crypto", { randomUUID: vi.fn(() => uuid) });
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByRole("button", { name: "Add actual exercise" }));
    fireEvent.change(screen.getByLabelText("Actual exercise 1 name"), {
      target: { value: "Squat" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    expect((await screen.findByRole("alert")).textContent).toContain("needs reps or load");
    expect((screen.getByLabelText("Actual exercise 1 name") as HTMLInputElement).value).toBe(
      "Squat",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("counts actual exercise name limits in Unicode code points", async () => {
    vi.stubGlobal("crypto", { randomUUID: vi.fn(() => uuid) });
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
      const sent = JSON.parse(String(init?.body));
      return response({
        ...plan,
        outcome: "partial",
        actual_session: {
          id: sent.session_id,
          performed_on: sent.performed_on,
          name: plan.name,
          activity_type: "strength",
          performance: sent.performance,
          note: null,
        },
      });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderRecord();

    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByLabelText("Partly completed"));
    fireEvent.click(screen.getByRole("button", { name: "Add actual exercise" }));
    const exerciseName = screen.getByLabelText("Actual exercise 1 name");
    expect(exerciseName.getAttribute("maxlength")).toBeNull();
    const astralName = "😀".repeat(61);
    expect(astralName).toHaveLength(122);
    expect(Array.from(astralName)).toHaveLength(61);
    fireEvent.change(exerciseName, { target: { value: astralName } });
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 reps"), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    expect(await screen.findByText("Recorded actual")).not.toBeNull();
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toMatchObject({
      performance: { exercises: [{ name: astralName }] },
    });

    cleanup();
    renderRecord();
    fireEvent.click(screen.getByRole("button", { name: "Record Strength A" }));
    fireEvent.click(screen.getByRole("button", { name: "Add actual exercise" }));
    const overlongName = "😀".repeat(121);
    fireEvent.change(screen.getByLabelText("Actual exercise 1 name"), {
      target: { value: overlongName },
    });
    fireEvent.change(screen.getByLabelText("Actual exercise 1 set 1 reps"), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save record" }));

    expect((await screen.findByRole("alert")).textContent).toContain(
      "Exercise 1 name must be at most 120 characters",
    );
    expect((screen.getByLabelText("Actual exercise 1 name") as HTMLInputElement).value).toBe(
      overlongName,
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

const uuid = "00000000-0000-4000-8000-000000000009";

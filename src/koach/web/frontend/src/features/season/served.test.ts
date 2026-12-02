import { describe, expect, it } from "vitest";
import type { Exercise } from "./format";
import { type Session, servedByGoal } from "./served";

const library = [
  { id: "sq", name: "Back squat" },
  { id: "bp", name: "Bench press" },
  { id: "dl", name: "Deadlift" },
] as Exercise[];

const session = (overrides: Partial<Session>): Session =>
  ({
    id: "s",
    local_date: "2026-11-30",
    activity_type: "strength",
    distance_m: null,
    sets: [],
    goal_links: "linked",
    goals: [],
    started_at: null,
    finished_at: null,
    ...overrides,
  }) as Session;

const set = (exercise_id: string) => ({ exercise_id }) as Session["sets"][number];

describe("sessions that served a goal this week (T75)", () => {
  it("lists each linked session under each goal it served, the focus marked", () => {
    const served = servedByGoal(
      [
        session({
          id: "mon",
          sets: [set("sq"), set("sq"), set("bp"), set("dl")],
          goals: [
            { goal_id: "squat", is_focus: true, source: "plan" },
            { goal_id: "bench", is_focus: false, source: "inferred" },
          ],
        }),
        session({
          id: "tue",
          local_date: "2026-12-01",
          activity_type: "run",
          distance_m: "8046.72",
          goals: [{ goal_id: "10k", is_focus: true, source: "person" }],
        }),
      ],
      library,
      "us",
    );
    expect(served.get("squat")).toEqual([
      { id: "mon", day: "Mon", what: "Back squat, Bench press +1", focus: true },
    ]);
    expect(served.get("bench")?.[0].focus).toBe(false);
    expect(served.get("10k")).toEqual([{ id: "tue", day: "Tue", what: "Run 5 mi", focus: true }]);
  });
  it("leaves out a session in progress and one still undecided or No goal", () => {
    const goals = [{ goal_id: "squat", is_focus: true, source: "plan" as const }];
    const served = servedByGoal(
      [
        session({ id: "live", started_at: "2026-12-02T12:00:00Z", goals }),
        session({ id: "open", goal_links: "undecided", goals }),
        session({ id: "none", goal_links: "none" }),
        session({
          id: "done",
          started_at: "2026-12-02T12:00:00Z",
          finished_at: "2026-12-02T13:00:00Z",
          goals,
        }),
      ],
      library,
      "metric",
    );
    expect(served.get("squat")?.map((s) => s.id)).toEqual(["done"]);
  });
});

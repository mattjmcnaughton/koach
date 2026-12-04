import { describe, expect, it } from "vitest";
import {
  type Review,
  type ReviewHabit,
  type ReviewMiss,
  hitsLine,
  missText,
  planSummary,
  reviewLead,
  reviewMark,
} from "./review";

const miss = (over: Partial<ReviewMiss>): ReviewMiss => ({
  exercise_id: "x",
  exercise_name: "Bench press",
  load_unit: "lb",
  set: 4,
  working_set: 3,
  kind: "reps",
  planned: "5",
  actual: "4",
  ...over,
});

describe("missText", () => {
  it("names the working set, not the target counting warm-ups", () => {
    expect(missText(miss({}), "us")).toBe("Bench press set 3: 4 of 5 reps");
  });

  it("reads a load in the exercise's unit and a pace in the person's", () => {
    // 79.378665 kg is exactly 175 lb.
    expect(
      missText(miss({ kind: "load", planned: "79.378665", actual: "77.110703" }), "metric"),
    ).toBe("Bench press set 3: 170 lb, planned 175 lb");
    // 290 s/km is 7:47 per mile; 285.2 s/km is 7:39.
    expect(
      missText(miss({ exercise_name: "Run", kind: "pace", planned: "285.2", actual: "290" }), "us"),
    ).toMatch(/^Run set 3: 7:4[67]\/mi, slower than 7:3[89]$/);
    // A steady run's slow mile names the mile.
    expect(
      missText(
        miss({ exercise_name: "Run", kind: "pace", planned: "285.2", actual: "290", split: 4 }),
        "us",
      ),
    ).toMatch(/^Run mile 4: 7:4[67]\/mi/);
  });

  it("says a set not done, never zero", () => {
    expect(missText(miss({ kind: "not_done", planned: null, actual: null }), "metric")).toBe(
      "Bench press set 3: not done",
    );
  });
});

const habit = (hits: ReviewHabit["periods"][number]["hit"][], over = {}): ReviewHabit => {
  const judged = hits.filter((h) => h === "reached" || h === "missed" || h === "not_recorded");
  return {
    habit_id: "h",
    title: "Creatine",
    period: "day",
    periods: hits.map((hit, i) => ({
      period_start: `2026-11-3${i}`,
      period_end: `2026-11-3${i}`,
      hit,
    })),
    hits: judged.filter((h) => h === "reached").length,
    judged: judged.length,
    ...over,
  };
};

describe("hitsLine", () => {
  it("leaves off days and today out of the count, and says how many were off", () => {
    expect(hitsLine(habit(["reached", "not_recorded", "off", "in_progress"]))).toBe(
      "1 of 2 days · 1 off",
    );
  });

  it("reads a week still running as in progress, not 0 of 0", () => {
    expect(hitsLine(habit(["in_progress"], { period: "week" }))).toBe("In progress");
  });
});

describe("planSummary", () => {
  const plan = (state: Review["days"][number]["plans"][number]["state"]) => ({
    plan_item_id: state,
    kind: "workout" as const,
    name: state,
    activity_type: "strength" as const,
    state,
    entry_id: null,
    focus_goal_id: null,
    goal_ids: [],
    misses: [],
  });
  const review = (states: Parameters<typeof plan>[0][]) =>
    ({
      days: [{ day: "2026-11-30", off: false, plans: states.map(plan), sessions: [] }],
    }) as unknown as Review;

  it("counts only plans whose day has come", () => {
    expect(planSummary(review(["done", "partly_done", "unrecorded", "planned"]))).toBe(
      "2 of 3 planned done · 1 partly · 1 not recorded",
    );
    // Every due plan is counted once: a skip and a replacement are named, not lost.
    expect(planSummary(review(["done", "skipped", "replaced", "partly_done"]))).toBe(
      "2 of 4 planned done · 1 partly · 1 replaced · 1 skipped",
    );
    expect(planSummary(review(["planned"]))).toBe("1 planned, none due yet");
    expect(planSummary(review([]))).toBe("Nothing planned this week");
  });

  it("leads with a sentence: partly done is done, a skip is neither done nor to come", () => {
    expect(reviewLead(review(["done", "partly_done", "skipped", "planned", "planned"]))).toBe(
      "2 of 5 planned sessions done, 2 to come.",
    );
    expect(reviewLead(review(["unrecorded"]))).toBe("0 of 1 planned session done.");
    const unplanned = {
      days: [{ day: "2026-11-30", off: false, plans: [], sessions: [{}, {}] }],
    } as unknown as Review;
    expect(reviewLead(unplanned)).toBe("2 workouts recorded, none planned.");
    expect(reviewLead(review([]))).toBe("Nothing planned this week.");
  });

  it("marks a day as Week does: a session or a done plan, then a waiting workout, then rest", () => {
    const day = (plans: object[], sessions = 0) =>
      ({ day: "2026-11-30", off: false, plans, sessions: Array(sessions).fill({}) }) as never;
    const rest = { ...plan("planned"), kind: "rest" };
    expect(reviewMark(day([], 1))).toBe("done");
    expect(reviewMark(day([plan("partly_done")]))).toBe("done");
    expect(reviewMark(day([rest, plan("unrecorded")]))).toBe("planned");
    expect(reviewMark(day([rest]))).toBe("rest");
    expect(reviewMark(day([plan("skipped")]))).toBe(null);
    expect(reviewMark(day([plan("replaced")]))).toBe(null);
  });
});

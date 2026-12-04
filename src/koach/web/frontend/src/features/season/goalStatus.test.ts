import { describe, expect, it } from "vitest";
import type { Goal } from "./format";
import {
  type GoalStatus,
  goalStat,
  goalStatusLine,
  goalStatusTone,
  weeksCaption,
} from "./goalStatus";

const goal = (overrides: Partial<Goal>): Goal =>
  ({
    id: "g",
    season_id: "s",
    title: "Goal",
    identity: null,
    position: 0,
    started_on: "2026-11-02",
    ended_on: null,
    kind: "keep",
    end_date: null,
    reads: "body_weight",
    exercise_id: null,
    reps: null,
    distance_m: null,
    counts_from: "2026-11-02",
    unit: null,
    direction: "between",
    threshold: "75",
    threshold_high: "78",
    ...overrides,
  }) as Goal;

const status = (overrides: Partial<GoalStatus>): GoalStatus => ({
  goal_id: "g",
  state: "not_known",
  as_of: "2026-11-28",
  value: null,
  estimated: false,
  weeks: [],
  weeks_recorded: null,
  weeks_total: null,
  all_time_best: null,
  ...overrides,
});

const day = (on_date: string, value: string, estimated = false) => ({ on_date, value, estimated });

describe("goal status line", () => {
  const fiveK = goal({ kind: "reach", reads: "goal_values", unit: "min", direction: "at_most" });

  it("shows the best so far, or what is missing, never 0", () => {
    expect(
      goalStatusLine(fiveK, status({ state: "not_yet", value: day("2026-11-15", "25.4") }), "us"),
    ).toBe("Not yet · best 25.4 min");
    expect(goalStatusLine(fiveK, status({ state: "not_yet" }), "us")).toBe("Not yet · no values");
    const lift = goal({ kind: "reach", reads: "personal_record" });
    expect(goalStatusLine(lift, status({ state: "not_yet" }), "metric")).toBe(
      "Not yet · no sets since Nov 2",
    );
  });

  it("shows an achievement's all-time best beside what counts (T71)", () => {
    const tenK = goal({
      kind: "reach",
      reads: "best_time",
      direction: "at_most",
      distance_m: "10000",
      threshold: "3000",
      threshold_high: null,
      counts_from: "2026-11-29",
    });
    const ever = day("2026-11-28", "2948");
    expect(goalStatusLine(tenK, status({ state: "not_yet", all_time_best: ever }), "us")).toBe(
      "Not yet · no runs since Nov 29 · all-time 49:08 · 7:54/mi on Nov 28",
    );
    expect(
      goalStatusLine(tenK, status({ state: "reached", value: ever, all_time_best: ever }), "us"),
    ).toBe("Reached Nov 28 · 49:08 · 7:54/mi");
    // When the best that counts is the best ever, it shows once.
    expect(
      goalStatusLine(tenK, status({ state: "not_yet", value: ever, all_time_best: ever }), "us"),
    ).toBe("Not yet · best 49:08 · 7:54/mi");
  });

  it("names the reaching day and the end date it missed", () => {
    expect(
      goalStatusLine(fiveK, status({ state: "reached", value: day("2026-11-22", "24.8") }), "us"),
    ).toBe("Reached Nov 22");
    const byJan = { ...fiveK, end_date: "2027-01-31" };
    expect(
      goalStatusLine(
        byJan,
        status({ state: "not_reached_by", value: day("2026-11-15", "25.4") }),
        "us",
      ),
    ).toBe("Not reached by Jan 31 · best 25.4 min");
  });

  it("shows body weight in the person's units, with ≈ for an estimate", () => {
    const g = goal({});
    expect(
      goalStatusLine(g, status({ state: "holding", value: day("2026-11-26", "76.4") }), "metric"),
    ).toBe("Holding · 76.4 kg on Nov 26");
    // 172 lb exactly, read back in lb.
    expect(
      goalStatusLine(
        g,
        status({ state: "holding", value: day("2026-11-27", "78.01788764") }),
        "us",
      ),
    ).toBe("Holding · 172 lb on Nov 27");
    expect(
      goalStatusLine(
        g,
        status({ state: "slipped", value: day("2026-11-28", "74.6", true), estimated: true }),
        "metric",
      ),
    ).toBe("Slipped · ≈ 74.6 kg on Nov 28");
  });

  it("counts recorded weeks after the window and names the last value when not known", () => {
    const ended = goal({ end_date: "2026-11-29" });
    const after = { as_of: "2026-12-01", weeks_recorded: 3, weeks_total: 4 };
    expect(goalStatusLine(ended, status({ state: "kept", ...after }), "metric")).toBe(
      "Kept · 3 of 4 weeks recorded",
    );
    expect(
      goalStatusLine(ended, status({ state: "not_known", ...after, weeks_recorded: 0 }), "metric"),
    ).toBe("Not known · 0 of 4 weeks recorded");
    expect(goalStatusLine(goal({}), status({ value: day("2026-11-10", "76") }), "metric")).toBe(
      "Not known · last weigh-in Nov 10",
    );
    expect(goalStatusLine(goal({}), status({}), "metric")).toBe("Not known");
  });
});

describe("goal status colour", () => {
  it("is pine when met, honey when slipped, grey when unknown, ink for not yet", () => {
    expect(goalStatusTone(status({ state: "holding" }))).toBe("text-pine-strong");
    expect(goalStatusTone(status({ state: "not_kept" }))).toBe("text-honey");
    expect(goalStatusTone(status({ state: "not_known" }))).toBe("text-faint");
    expect(goalStatusTone(status({ state: "not_yet", value: day("2026-11-15", "25.4") }))).toBe(
      "text-ink",
    );
    expect(goalStatusTone(status({ state: "not_yet" }))).toBe("text-faint");
  });
});

describe("weeks caption", () => {
  const weeks = Array.from({ length: 6 }, (_, i) => ({
    first: `2026-10-${String(5 + i * 7).padStart(2, "0")}`,
    last: "x",
    state: "held" as const,
    value: null,
  }));
  it("says last N weeks while the window runs, its last N once over", () => {
    expect(weeksCaption(goal({}), status({ weeks }))).toBe("Last 6 weeks");
    expect(weeksCaption(goal({ end_date: "2026-11-15" }), status({ weeks }))).toBe(
      "Its last 6 weeks",
    );
  });
});

describe("goal lead number", () => {
  const value = (v: string) => ({ value: v, on_date: "2026-11-25", estimated: false });
  it("leads with a load and its reps, and says the gap left", () => {
    const deadlift = goal({
      kind: "reach",
      reads: "personal_record",
      direction: "at_least",
      threshold: "140",
      threshold_high: null,
      reps: 3,
    });
    expect(
      goalStat(deadlift, status({ state: "not_yet", value: value("132.5") }), "metric"),
    ).toEqual({ value: "132.5 kg × 3", note: "best · 7.5 kg to go" });
    // Nothing yet is said in words, never as a zero.
    expect(goalStat(deadlift, status({ state: "not_yet" }), "metric")).toEqual({
      value: null,
      note: "no sets since Nov 2",
    });
  });
  it("leads with a best time alone; its pace stays in the status line", () => {
    const run = goal({
      kind: "reach",
      reads: "best_time",
      direction: "at_most",
      distance_m: "5000",
      threshold: "1500",
      threshold_high: null,
    });
    expect(goalStat(run, status({ state: "not_yet", value: value("1590") }), "metric")).toEqual({
      value: "26:30",
      note: "best · 1:30 to go",
    });
  });
  it("says which way a slipped band was left", () => {
    const band = goal({ unit: "bpm", reads: "goal_values", threshold: "52", threshold_high: "60" });
    expect(goalStat(band, status({ state: "slipped", value: value("63") }), "metric").note).toBe(
      "slipped · 3 bpm over",
    );
    expect(goalStat(band, status({ state: "slipped", value: value("50") }), "metric").note).toBe(
      "slipped · 2 bpm under",
    );
    expect(goalStat(band, status({ state: "holding", value: value("56") }), "metric")).toEqual({
      value: "56 bpm",
      note: "holding · Nov 25",
    });
  });
  it("says when a goal was reached, or missed its end date", () => {
    const lift = goal({
      kind: "reach",
      reads: "personal_record",
      direction: "at_least",
      threshold: "140",
      threshold_high: null,
      reps: 3,
      end_date: "2026-11-20",
    });
    expect(goalStat(lift, status({ state: "reached", value: value("140") }), "metric")).toEqual({
      value: "140 kg × 3",
      note: "reached Nov 25",
    });
    expect(
      goalStat(lift, status({ state: "not_reached_by", value: value("132.5") }), "metric").note,
    ).toBe("best · not reached by Nov 20");
    expect(goalStat(lift, status({ state: "not_reached_by" }), "metric")).toEqual({
      value: null,
      note: "no sets since Nov 2 · not reached by Nov 20",
    });
  });
  it("says a ceiling was gone over, never under", () => {
    const cap = goal({
      unit: "drinks",
      reads: "goal_values",
      direction: "at_most",
      threshold: "7",
    });
    expect(goalStat(cap, status({ state: "slipped", value: value("9") }), "metric").note).toBe(
      "slipped · 2 drinks over",
    );
  });
  it("counts recorded weeks for a window kept, not kept, or not known once over", () => {
    const ended = goal({ end_date: "2026-11-29" });
    const after = { as_of: "2026-12-01", weeks_recorded: 2, weeks_total: 4 };
    expect(
      goalStat(ended, status({ state: "not_kept", ...after, value: value("79") }), "metric"),
    ).toEqual({ value: "79 kg", note: "not kept · 2 of 4 weeks recorded" });
    expect(goalStat(ended, status({ state: "not_kept", ...after }), "metric").value).toBe(
      "Not kept",
    );
    expect(goalStat(ended, status({ state: "not_known", ...after }), "metric")).toEqual({
      value: null,
      note: "not known · 2 of 4 weeks recorded",
    });
    // While the window runs, not known names the last value instead.
    expect(goalStat(goal({}), status({ value: value("76") }), "metric")).toEqual({
      value: "76 kg",
      note: "not known · last weigh-in Nov 25",
    });
  });
  it("names a kept window when it has no last value", () => {
    expect(
      goalStat(goal({}), status({ state: "kept", weeks_recorded: 3, weeks_total: 4 }), "metric"),
    ).toEqual({ value: "Kept", note: "3 of 4 weeks recorded" });
  });
});

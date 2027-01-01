import { describe, expect, it } from "vitest";
import {
  type Exercise,
  type Goal,
  type Habit,
  type Season,
  goalGap,
  goalKindLine,
  goalThreshold,
  goalValueText,
  habitLine,
  parseClock,
  seasonProgress,
  seasonSpan,
  seasonWeek,
  weekStart,
} from "./format";

const goal = (overrides: Partial<Goal>): Goal =>
  ({
    id: "g",
    season_id: "s",
    title: "Body weight",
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
    // 165 and 172 lb, stored in kg exactly.
    threshold: "74.84274105",
    threshold_high: "78.01788764",
    ...overrides,
  }) as Goal;

const habit = (overrides: Partial<Habit>): Habit =>
  ({
    id: "h",
    system_id: "s",
    title: "Steps",
    cue: null,
    position: 0,
    started_on: "2026-11-02",
    ended_on: null,
    period: "day",
    measure: "amount",
    matcher: "measurement",
    activity_type: null,
    nutrient: null,
    food_label: null,
    measurement_kind: "steps",
    ...overrides,
  }) as Habit;

describe("goal lines", () => {
  it("reads a kg range back in the units it was entered in", () => {
    expect(goalThreshold(goal({}), "us")).toBe("Body weight between 165 and 172 lb");
    expect(goalThreshold(goal({}), "metric")).toBe("Body weight between 74.84 and 78.02 kg");
  });
  it("keeps goal values in the goal's own unit, whatever the profile", () => {
    const run = goal({
      kind: "reach",
      reads: "goal_values",
      unit: "min",
      direction: "at_most",
      threshold: "25",
      threshold_high: null,
      end_date: "2027-01-31",
    });
    expect(goalThreshold(run, "us")).toBe("25 min or less");
    expect(goalKindLine(run)).toBe("By Jan 31");
    expect(goalKindLine(goal({ end_date: "2027-03-31" }))).toBe("Until Mar 31");
    expect(goalKindLine(goal({ end_date: null }))).toBe("No end date");
    expect(goalKindLine({ ...run, end_date: null })).toBe("Since Nov 2");
    expect(goalThreshold({ ...run, direction: "between", threshold_high: "30" }, "us")).toBe(
      "Between 25 and 30 min",
    );
    // No unit: no stray space where it would be.
    expect(goalThreshold({ ...run, unit: "" }, "us")).toBe("25 or less");
    expect(goalThreshold(goal({ direction: "at_least", threshold_high: null }), "us")).toBe(
      "Body weight 165 lb or more",
    );
  });

  it("shows a best time with its pace in the person's units (T71)", () => {
    const tenK = goal({
      kind: "reach",
      reads: "best_time",
      direction: "at_most",
      distance_m: "10000",
      threshold: "3000",
      threshold_high: null,
    });
    expect(goalThreshold(tenK, "us")).toBe("10 km in 50:00 or less");
    // 49:08 over 10 km is 294.8 s/km: 7:54 a mile, 4:55 a km.
    expect(goalValueText(tenK, "2948", "us")).toBe("49:08 · 7:54/mi");
    expect(goalValueText(tenK, "2948", "metric")).toBe("49:08 · 4:55/km");
  });
});

describe("personal-record goals", () => {
  const library: Exercise[] = [
    {
      id: "dl",
      name: "Deadlift",
      load_convention: "total",
      unit: "kg",
      measured_by: "reps",
      seeded: true,
      seed_key: null,
      form_cues: [],
      form_cues_own: false,
    },
    {
      id: "pu",
      name: "Pull-up",
      load_convention: "bodyweight_plus",
      unit: "kg",
      measured_by: "reps",
      seeded: true,
      seed_key: null,
      form_cues: [],
      form_cues_own: false,
    },
  ];
  const record = (overrides: Partial<Goal>) =>
    goal({
      kind: "reach",
      reads: "personal_record",
      direction: "at_least",
      threshold_high: null,
      exercise_id: "dl",
      reps: 3,
      // 310 lb, stored in kg exactly.
      threshold: "140.6136",
      ...overrides,
    });
  it("names the exercise, reps and load, never body weight", () => {
    expect(goalThreshold(record({}), "us", library)).toBe(
      "Deadlift: 3 reps or more at 310 lb or more",
    );
    expect(goalThreshold(record({ reps: 1, threshold: "140" }), "metric", library)).toBe(
      "Deadlift: 1 rep or more at 140 kg or more",
    );
  });
  it("reads a bodyweight-plus exercise's added load, so 0 is bodyweight alone", () => {
    const pullUp = record({ exercise_id: "pu", reps: 1, threshold: "0" });
    expect(goalThreshold(pullUp, "metric", library)).toBe(
      "Pull-up: 1 rep or more at bodyweight or more",
    );
    expect(goalThreshold({ ...pullUp, threshold: "10" }, "metric", library)).toBe(
      "Pull-up: 1 rep or more with 10 kg added or more",
    );
  });
  it("says a per-hand load is per hand, so it never reads as the total", () => {
    const dumbbells: Exercise = {
      ...library[0],
      id: "db",
      name: "Dumbbell row",
      load_convention: "per_hand",
    };
    expect(
      goalThreshold(record({ exercise_id: "db", threshold: "20" }), "metric", [dumbbells]),
    ).toBe("Dumbbell row: 3 reps or more at 20 kg per hand or more");
  });
  it("still reads before the library loads", () => {
    expect(goalThreshold(record({ threshold: "140" }), "metric")).toBe(
      "An exercise: 3 reps or more at 140 kg or more",
    );
  });
});

describe("season lines", () => {
  const season = (ends_on: string | null): Season =>
    ({
      id: "s",
      name: "Winter strength",
      starts_on: "2026-11-02",
      ends_on,
      current: true,
    }) as Season;
  it("counts weeks from the start day, a new one every seventh day", () => {
    expect(seasonWeek(season(null), "2026-11-02")).toBe("Week 1");
    expect(seasonWeek(season(null), "2026-11-08")).toBe("Week 1");
    expect(seasonWeek(season(null), "2026-11-09")).toBe("Week 2");
    // Across the clocks going back (1 Nov 2026 in New York) and into a new year.
    expect(seasonWeek(season(null), "2027-01-04")).toBe("Week 10");
  });
  it("has no week before the season starts or after it ends", () => {
    expect(seasonWeek(season("2026-12-31"), "2026-11-01")).toBeNull();
    expect(seasonWeek(season("2026-12-31"), "2026-12-31")).toBe("Week 9");
    expect(seasonWeek(season("2026-12-31"), "2027-01-01")).toBeNull();
  });
  it("places today in a season with an end: its week of all weeks and how far along", () => {
    // Nov 2 to Jan 31 is 90 days on: 13 weeks, the last a part week.
    const winter = season("2027-01-31");
    expect(seasonProgress(winter, "2026-11-02")).toEqual({ week: 1, weeks: 13, fraction: 0 });
    expect(seasonProgress(winter, "2026-11-08")?.week).toBe(1);
    expect(seasonProgress(winter, "2026-11-09")?.week).toBe(2);
    // Across the clocks going back, 45 of 90 days gone.
    expect(seasonProgress(winter, "2026-12-17")).toEqual({ week: 7, weeks: 13, fraction: 0.5 });
    expect(seasonProgress(winter, "2027-01-31")).toEqual({ week: 13, weeks: 13, fraction: 1 });
  });
  it("has no progress without an end date or outside the season", () => {
    expect(seasonProgress(season(null), "2026-12-01")).toBeNull();
    expect(seasonProgress(season("2027-01-31"), "2026-11-01")).toBeNull();
    expect(seasonProgress(season("2027-01-31"), "2027-02-01")).toBeNull();
  });
  it("gives the span with years, or says there is no end date", () => {
    expect(seasonSpan(season("2027-03-31"))).toBe("Nov 2, 2026 – Mar 31, 2027");
    expect(seasonSpan(season(null))).toBe("Since Nov 2, 2026, no end date");
  });
});

describe("habit lines", () => {
  it("says the target, or that there is none", () => {
    const target = {
      habit_id: "h",
      effective_from: "2026-11-02",
      value: "8000",
      direction: "at_least" as const,
      tolerance: null,
    };
    expect(habitLine(habit({}), target)).toBe("At least 8,000 steps a day");
    expect(habitLine(habit({}), null)).toBe("Steps a day, no target");
    expect(
      habitLine(habit({ matcher: "nutrient", measurement_kind: null, nutrient: "calories" }), {
        ...target,
        value: "2200",
        direction: "about",
        tolerance: "150",
      }),
    ).toBe("About 2,200 ± 150 kcal a day");
    expect(habitLine(habit({ measure: "check_in", matcher: null, period: "week" }), null)).toBe(
      "Yes or no, each week",
    );
    const reflect = habit({
      measure: "count",
      matcher: "reflections",
      measurement_kind: null,
      period: "week",
    });
    expect(habitLine(reflect, { ...target, value: "3" })).toBe("At least 3 reflections a week");
    expect(habitLine(reflect, null)).toBe("Reflections a week, no target");
    expect(
      habitLine(habit({ matcher: "nutrient", measurement_kind: null, nutrient: "fibre_g" }), {
        ...target,
        value: "30",
      }),
    ).toBe("At least 30 g fibre a day");
  });
});

describe("the gap left (T75)", () => {
  const at = (value: string) => ({ value });
  it("is what's left to close, in the direction the goal reads", () => {
    const fiveK = goal({
      kind: "reach",
      reads: "goal_values",
      unit: "min",
      direction: "at_most",
      threshold: "25",
      threshold_high: null,
    });
    expect(goalGap(fiveK, "not_yet", at("27.5"), "us")).toBe("2.5 min");
    const more = { ...fiveK, direction: "at_least" as const };
    expect(goalGap(more, "not_yet", at("21"), "us")).toBe("4 min");
  });
  it("is a time for a best time and a load in the person's units for a record", () => {
    const tenK = goal({
      kind: "reach",
      reads: "best_time",
      direction: "at_most",
      distance_m: "10000",
      threshold: "3000",
      threshold_high: null,
    });
    expect(goalGap(tenK, "not_yet", at("3068"), "us")).toBe("1:08");
    // 225 lb and 205 lb, in kg.
    const bench = goal({
      kind: "reach",
      reads: "personal_record",
      direction: "at_least",
      threshold: "102.0582",
      threshold_high: null,
    });
    expect(goalGap(bench, "not_yet", at("92.98652"), "us")).toBe("20 lb");
    expect(goalGap(bench, "not_yet", at("92.98652"), "metric")).toBe("9.07 kg");
  });
  it("measures a slipped range from the bound it left", () => {
    // 172 to 180 lb, at 181.5 lb.
    const weight = goal({ threshold: "78.01788764", threshold_high: "81.6466266" });
    expect(goalGap(weight, "slipped", at("82.32702"), "us")).toBe("1.5 lb");
    expect(goalGap(weight, "slipped", at("76.65709"), "us")).toBe("3 lb");
  });
  it("is nothing once reached or held, or with no value (constitution 1.1)", () => {
    const weight = goal({});
    expect(goalGap(weight, "holding", at("76"), "us")).toBeNull();
    expect(goalGap(weight, "reached", at("90"), "us")).toBeNull();
    expect(goalGap(weight, "not_yet", null, "us")).toBeNull();
  });
});

describe("dates and times typed or counted", () => {
  it("reads a typed time, refusing what isn't one", () => {
    expect(parseClock("49:08")).toBe(2948);
    expect(parseClock("1:52:30")).toBe(6750);
    expect(parseClock("50")).toBeNull();
    expect(parseClock("49:60")).toBeNull();
    expect(parseClock("4a:00")).toBeNull();
  });
  it("starts a week on Monday, a Sunday belonging to the week before it", () => {
    expect(weekStart("2026-12-02")).toBe("2026-11-30");
    expect(weekStart("2026-11-30")).toBe("2026-11-30");
    expect(weekStart("2026-12-06")).toBe("2026-11-30");
  });
});

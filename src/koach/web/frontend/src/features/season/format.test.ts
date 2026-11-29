import { describe, expect, it } from "vitest";
import { type Goal, type Habit, goalKindLine, goalThreshold, habitLine } from "./format";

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
    expect(goalThreshold(run, "us")).toBe("Values you record at most 25 min");
    expect(goalKindLine(run)).toBe("Reach goal · by Jan 31");
    expect(goalKindLine(goal({ end_date: "2027-03-31" }))).toBe("Keep goal · until Mar 31");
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
  });
});

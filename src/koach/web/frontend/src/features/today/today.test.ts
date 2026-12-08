import type { UsualMeal } from "@/features/food/food";
import type { Entry } from "@/features/log/measurements";
import type { Habit } from "@/features/season/format";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  breakfastSuggestion,
  dayTitle,
  hourIn,
  ringHabits,
  ringValue,
  seasonWeek,
  shownDay,
} from "./today";

let n = 0;
function habit(fields: Partial<Habit>): { habit: Habit } {
  n += 1;
  return {
    habit: {
      id: `h${n}`,
      title: `Habit ${n}`,
      period: "day",
      measure: "amount",
      matcher: null,
      measurement_kind: null,
      nutrient: null,
      food_label: null,
      ...fields,
    } as Habit,
  };
}
const steps = (f: Partial<Habit> = {}) =>
  habit({ matcher: "measurement", measurement_kind: "steps", ...f });
const nutrient = (which: Habit["nutrient"], f: Partial<Habit> = {}) =>
  habit({ matcher: "nutrient", nutrient: which, ...f });
const label = (which: Habit["food_label"]) => habit({ matcher: "food_label", food_label: which });

describe("ringHabits (UI-2)", () => {
  it("rings steps, calories, protein, vegetables in that order, whatever the season's order", () => {
    const veg = label("vegetable");
    const protein = nutrient("protein");
    const cal = nutrient("calories");
    const walk = steps();
    const { rings, rest } = ringHabits([veg, protein, cal, walk]);
    expect(rings.map((r) => r.label)).toEqual(["Steps", "Calories", "Protein", "Vegetables"]);
    expect(rings.map((r) => r.habit.id)).toEqual([walk, cal, protein, veg].map((h) => h.habit.id));
    expect(rest).toEqual([]);
  });

  it("rings only the first of each, never a week habit, a check-in or another sum", () => {
    const weekSteps = steps({ period: "week" });
    const checkIn = steps({ measure: "check_in" });
    const first = steps();
    const second = steps();
    const fat = nutrient("fat");
    const fruit = label("fruit");
    const protein = nutrient("protein");
    const { rings, rest } = ringHabits([weekSteps, checkIn, first, second, fat, fruit, protein]);
    // Calories and vegetables don't exist, so their places close up.
    expect(rings.map((r) => [r.label, r.habit.id])).toEqual([
      ["Steps", first.habit.id],
      ["Protein", protein.habit.id],
    ]);
    // The rest keep the season's order.
    expect(rest.map((h) => h.habit.id)).toEqual(
      [weekSteps, checkIn, second, fat, fruit].map((h) => h.habit.id),
    );
  });

  it("shows a value too long for the ring in thousands, keeping ≈ and +", () => {
    const reading = { state: "in_progress", answer: null, gaps: {} } as const;
    expect(
      ringValue({ ...reading, state: "off", value: null, estimated: false, incomplete: false }),
    ).toBe("Off");
    expect(ringValue({ ...reading, value: "4100", estimated: false, incomplete: false })).toBe(
      "4,100",
    );
    expect(ringValue({ ...reading, value: "1160", estimated: true, incomplete: true })).toBe(
      "≈1.2k+",
    );
    expect(ringValue({ ...reading, value: "650", estimated: true, incomplete: true })).toBe(
      "≈650+",
    );
    expect(ringValue({ ...reading, value: null, estimated: false, incomplete: false })).toBe("—");
  });
});

function entry(fields: Partial<Entry>): Entry {
  n += 1;
  return {
    id: `e${n}`,
    kind: "measurement",
    local_date: "2026-11-29",
    local_time: null,
    source: "person",
    agent_id: null,
    created_at: "2026-11-29T12:00:00Z",
    measurement: null,
    ...fields,
  } as Entry;
}
const weight = entry({ measurement: { kind: "body_weight", value: "80", estimated: [] } });
const stepsEntry = entry({ measurement: { kind: "steps", value: "4100", estimated: [] } });
const meal = (local_time: string | null) => entry({ kind: "meal", local_time });
const oats = { id: "oats", name: "Oats and berries" } as UsualMeal;
const bowl = { id: "bowl", name: "Lentil bowl" } as UsualMeal;

describe("breakfastSuggestion (UI-10)", () => {
  afterEach(() => vi.useRealTimers());
  const zone = "America/New_York";
  // The hour on the profile's clock, from a mocked device clock in UTC.
  const at = (utc: string) => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(utc));
    return hourIn(zone);
  };
  const name = (hour: number, today: Entry[], usualBreakfastId: string | null = "oats") =>
    breakfastSuggestion({ hour, today, usualMeals: [bowl, oats], usualBreakfastId })?.name ?? null;

  it("reads the hour in the profile's zone, not the device's", () => {
    // 13:00 UTC is 08:00 in New York in November; 19:00 UTC is 14:00.
    expect(at("2026-11-29T13:00:00Z")).toBe(8);
    expect(at("2026-11-29T19:00:00Z")).toBe(14);
    expect(at("2026-11-30T04:30:00Z")).toBe(23);
  });

  it("suggests only the usual breakfast, from 05:00 until 11:00", () => {
    expect(name(at("2026-11-29T13:00:00Z"), [])).toBe("Oats and berries");
    expect(name(4, [])).toBeNull();
    expect(name(5, [])).toBe("Oats and berries");
    expect(name(10, [])).toBe("Oats and berries");
    expect(name(11, [])).toBeNull();
    expect(name(at("2026-11-29T23:30:00Z"), [])).toBeNull();
  });

  it("goes once a breakfast is recorded, and nothing else stands in", () => {
    expect(name(8, [meal("07:30:00")])).toBeNull();
    expect(name(8, [meal(null)])).toBeNull();
    // Before 11:00 is breakfast; 11:00 itself is not, as on the server.
    expect(name(10, [meal("10:59:59")])).toBeNull();
    expect(name(10, [meal("11:00:00")])).toBe("Oats and berries");
    // Last night's dinner logged this morning is not a breakfast.
    expect(name(8, [meal("19:00:00")])).toBe("Oats and berries");
    // A weight or steps recorded don't count.
    expect(name(8, [weight, stepsEntry])).toBe("Oats and berries");
  });

  it("suggests nothing without a usual breakfast", () => {
    expect(name(8, [], null)).toBeNull();
    // One removed since: the ID no longer names a usual meal.
    expect(name(8, [], "gone")).toBeNull();
  });
});

describe("shownDay (?date=)", () => {
  const today = "2026-12-08";
  it("shows an earlier day, across a month and a year", () => {
    expect(shownDay("2026-12-07", today)).toBe("2026-12-07");
    expect(shownDay("2026-11-30", today)).toBe("2026-11-30");
    expect(shownDay("2025-12-31", today)).toBe("2025-12-31");
  });
  it("shows today for no date, today, a later day or a date that doesn't exist", () => {
    expect(shownDay(undefined, today)).toBe(today);
    expect(shownDay(today, today)).toBe(today);
    expect(shownDay("2026-12-09", today)).toBe(today);
    expect(shownDay("2026-02-30", today)).toBe(today);
    expect(shownDay("2026-13-01", today)).toBe(today);
  });
});

describe("dayTitle", () => {
  const today = "2026-12-08";
  it("names today, yesterday, a weekday within the week, then the date", () => {
    expect(dayTitle(today, today)).toBe("Today");
    expect(dayTitle("2026-12-07", today)).toBe("Yesterday");
    expect(dayTitle("2026-12-02", today)).toBe("Wednesday");
    expect(dayTitle("2026-12-01", today)).toBe("Dec 1");
  });
});

describe("seasonWeek", () => {
  it("counts weeks from the season's first day, which is in week 1", () => {
    expect(seasonWeek("2026-11-29", "2026-11-29")).toBe(1);
    expect(seasonWeek("2026-11-23", "2026-11-29")).toBe(1);
    expect(seasonWeek("2026-11-22", "2026-11-29")).toBe(2);
    // Across the clock change on Nov 1, on dates alone.
    expect(seasonWeek("2026-10-18", "2026-11-29")).toBe(7);
  });
});

import { describe, expect, it } from "vitest";
import type { Habit, Target } from "./format";
import {
  type Reading,
  compactProgress,
  progressSentence,
  progressTone,
  recordLabel,
} from "./progress";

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

const reading = (overrides: Partial<Reading>): Reading => ({
  state: "in_progress",
  answer: null,
  value: null,
  estimated: false,
  incomplete: false,
  gaps: {},
  ...overrides,
});

const target = (value: string, direction: Target["direction"], tolerance: string | null = null) =>
  ({ id: "t", habit_id: "h", effective_from: "2026-11-02", value, direction, tolerance }) as Target;

const steps = habit({});
const calories = habit({ matcher: "nutrient", nutrient: "calories", measurement_kind: null });
const processed = habit({
  matcher: "food_label",
  food_label: "ultra_processed",
  measurement_kind: null,
});

describe("compactProgress (UI-4, TDD 7.1)", () => {
  it.each([
    ["4,100 of 8,000", steps, reading({ value: "4100" }), target("8000", "at_least")],
    ["—", steps, reading({ state: "not_recorded" }), target("8000", "at_least")],
    [
      "≈1,450 of about 2,200 kcal",
      calories,
      reading({ value: "1450", estimated: true }),
      target("2200", "about", "150"),
    ],
    [
      "1+ of at most 1 portion",
      processed,
      reading({ value: "1", incomplete: true, gaps: { meal: 1 } }),
      target("1", "at_most"),
    ],
    ["2+ portions", processed, reading({ value: "2", incomplete: true }), null],
    ["1 portion", processed, reading({ value: "1" }), null],
  ])("reads %s", (expected, h, r, t) => {
    expect(compactProgress(h, r, t)).toBe(expected);
  });

  it("reads a check-in's answer, and — when not answered (SEA-5)", () => {
    const checkIn = habit({ measure: "check_in", matcher: null, measurement_kind: null });
    expect(compactProgress(checkIn, reading({ state: "not_recorded" }), null)).toBe("—");
    expect(compactProgress(checkIn, reading({ answer: false, state: "not_reached" }), null)).toBe(
      "No",
    );
  });
});

describe("an off day (PLAN-9)", () => {
  it("reads Off in faint for any day habit, a check-in too, and is not judged", () => {
    const checkIn = habit({ measure: "check_in", matcher: null, measurement_kind: null });
    const off = reading({ state: "off" });
    expect(compactProgress(checkIn, off, null)).toBe("Off");
    expect(compactProgress(calories, off, target("2200", "about", "150"))).toBe("Off");
    expect(progressTone(off)).toBe("text-faint");
    expect(progressSentence(calories, off, target("2200", "about", "150"))).toBe(
      "Off day, not judged",
    );
  });
});

describe("progressTone", () => {
  it("is never pine for an incomplete total in progress, and honey when over", () => {
    expect(progressTone(reading({ state: "in_progress", incomplete: true }))).toBe("text-ink");
    expect(progressTone(reading({ state: "over" }))).toBe("text-honey");
    expect(progressTone(reading({ state: "on_target" }))).toBe("text-pine-strong");
    expect(progressTone(reading({ state: "not_recorded" }))).toBe("text-faint");
  });
});

describe("progressSentence", () => {
  it("names the gap and the limit", () => {
    expect(
      progressSentence(
        calories,
        reading({ value: "2100", incomplete: true, gaps: { drink: 1 } }),
        target("2200", "about", "150"),
      ),
    ).toBe("2,100 kcal so far, 1 drink without calories; target about 2,200 ± 150 · In progress");
    expect(
      progressSentence(
        processed,
        reading({ value: "1", state: "on_target" }),
        target("1", "at_most"),
      ),
    ).toBe("1 ultra-processed portion; target at most 1 · At the limit");
  });
});

describe("recordLabel (SEA-11)", () => {
  it("leaves out periods with no mark and counts no streak", () => {
    const week = habit({ period: "week" });
    const label = recordLabel(week, [
      { period_start: "2026-11-02", period_end: "2026-11-08", mark: null },
      { period_start: "2026-11-09", period_end: "2026-11-15", mark: "reached" },
      { period_start: "2026-11-16", period_end: "2026-11-22", mark: "recorded" },
      { period_start: "2026-11-23", period_end: "2026-11-29", mark: "not_recorded" },
    ]);
    expect(label).toBe(
      "Last 4 weeks: week of Nov 9 reached, week of Nov 16 recorded, not reached, week of Nov 23 not recorded",
    );
  });
});

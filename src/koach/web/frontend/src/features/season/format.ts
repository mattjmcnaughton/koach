import { displayNumber } from "@/features/log/measurements";
import { seasonWeek as weekOf } from "@/features/today/today";
import type { ApiResult } from "@/lib/api";
import type { components } from "@/lib/api.gen";

export type Tree = ApiResult<"/api/seasons/current">["current"] & {};
export type GoalNode = Tree["goals"][number];
export type Goal = GoalNode["goal"];
export type SystemNode = GoalNode["systems"][number];
export type HabitNode = SystemNode["habits"][number];
export type Habit = HabitNode["habit"];
export type Target = components["schemas"]["TargetOut"];
export type Units = ApiResult<"/api/profile">["units"];
export type Season = Tree["season"];
export type Exercise = ApiResult<"/api/exercises">["exercises"][number];

function number(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

/** A kg value in the person's units, rounded for display only (D9). */
function inUnits(kg: string, units: Units): number {
  return displayNumber(kg, units === "us" ? "lb" : "kg");
}

/** Seconds as "49:08", or "1:52:30" from an hour. */
export function clock(seconds: number): string {
  const s = Math.round(seconds);
  const [h, m, r] = [Math.floor(s / 3600), Math.floor((s % 3600) / 60), s % 60];
  const two = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${two(m)}:${two(r)}` : `${m}:${two(r)}`;
}

const METRES_PER_MILE = 1609.344;

/** A best time's pace in the person's units: "7:54/mi", "4:55/km". */
export function paceText(seconds: number, metres: number, units: Units): string {
  const perKm = (seconds * 1000) / metres;
  return units === "us" ? `${clock((perKm * METRES_PER_MILE) / 1000)}/mi` : `${clock(perKm)}/km`;
}

/**
 * A goal's number as shown: kg in the person's units, goal values in the goal's
 * unit, a best time with its pace ("49:08 · 7:54/mi").
 */
export function goalValueText(goal: Goal, value: string, units: Units): string {
  if (goal.reads === "best_time") {
    const seconds = Number(value);
    return `${clock(seconds)} · ${paceText(seconds, Number(goal.distance_m), units)}`;
  }
  if (goal.reads === "goal_values") return `${number(Number(value))} ${goal.unit ?? ""}`.trim();
  return `${number(inUnits(value, units))} ${units === "us" ? "lb" : "kg"}`;
}

export function shortDate(iso: string): string {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

/**
 * When a goal runs, in plain words (audit 13): "By Jan 31", "Until Mar 31". A
 * reach goal counts only what was logged from the day it was created (T71), so
 * without an end it reads "Since Nov 29".
 */
export function goalKindLine(goal: Goal): string {
  if (goal.kind === "keep") {
    return goal.end_date ? `Until ${shortDate(goal.end_date)}` : "No end date";
  }
  return goal.end_date ? `By ${shortDate(goal.end_date)}` : `Since ${shortDate(goal.counts_from)}`;
}

/** "Nov 2, 2026 – Mar 31, 2027", or "Since Nov 2, 2026, no end date". */
export function seasonSpan(season: Season): string {
  const long = (iso: string) =>
    new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  return season.ends_on
    ? `${long(season.starts_on)} – ${long(season.ends_on)}`
    : `Since ${long(season.starts_on)}, no end date`;
}

/** "Week 7" while today is inside the season; nothing before or after it. */
export function seasonWeek(season: Season, today: string): string | null {
  if (today < season.starts_on || (season.ends_on && today > season.ends_on)) return null;
  const days =
    (Date.parse(`${today}T12:00:00Z`) - Date.parse(`${season.starts_on}T12:00:00Z`)) / 86_400_000;
  return `Week ${Math.floor(Math.round(days) / 7) + 1}`;
}

/**
 * How far through a season with an end date today is: week 7 of 13, and the
 * share of its days gone, 0 on its first day and 1 on its last. Null without
 * an end date, or when today is outside it.
 */
export function seasonProgress(
  season: Season,
  today: string,
): { week: number; weeks: number; fraction: number } | null {
  if (!season.ends_on || today < season.starts_on || today > season.ends_on) return null;
  // The same weeks the tab bar counts (today.ts seasonWeek).
  const days = (a: string, b: string) =>
    Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 86_400_000);
  const span = days(season.starts_on, season.ends_on);
  const gone = days(season.starts_on, today);
  return {
    week: weekOf(season.starts_on, today),
    weeks: weekOf(season.starts_on, season.ends_on),
    fraction: span === 0 ? 1 : gone / span,
  };
}

/** A goal's time frame on its card: "By Jan 19", "Until Mar 31", "Since Oct 21". */
export function goalWhen(goal: Goal): string {
  if (goal.end_date) return `${goal.kind === "keep" ? "Until" : "By"} ${shortDate(goal.end_date)}`;
  return `Since ${shortDate(goal.counts_from)}`;
}

/**
 * A goal's time frame in its detail: "Counts from Oct 21 · by Jan 19" for an
 * achievement, which counts only what was logged from then (T71); "Keep until
 * Mar 31" or "Keep" for a state.
 */
export function goalCounts(goal: Goal): string {
  if (goal.kind === "keep")
    return goal.end_date ? `Keep until ${shortDate(goal.end_date)}` : "Keep";
  const by = goal.end_date ? ` · by ${shortDate(goal.end_date)}` : "";
  return `Counts from ${shortDate(goal.counts_from)}${by}`;
}

/** A personal record in words: "Deadlift: 3 reps or more at 140 kg or more". */
function recordThreshold(goal: Goal, units: Units, exercise: Exercise | undefined): string {
  const reps = `${goal.reps} rep${goal.reps === 1 ? "" : "s"} or more`;
  const load = `${number(inUnits(goal.threshold, units))} ${units === "us" ? "lb" : "kg"}`;
  const convention = exercise?.load_convention;
  const at =
    convention === "bodyweight_plus"
      ? Number(goal.threshold) === 0
        ? "at bodyweight or more"
        : `with ${load} added or more`
      : `at ${load}${convention === "per_hand" ? " per hand" : ""} or more`;
  return `${exercise?.name ?? "An exercise"}: ${reps} ${at}`;
}

/**
 * What the goal reads and its threshold: "Body weight between 165 and 172 lb",
 * "25 min or less", "Deadlift: 3 reps or more at 140 kg or more".
 */
export function goalThreshold(goal: Goal, units: Units, exercises: Exercise[] = []): string {
  if (goal.reads === "best_time") {
    const km = number(Number(goal.distance_m) / 1000);
    return `${km} km in ${clock(Number(goal.threshold))} or less`;
  }
  if (goal.reads === "personal_record") {
    return recordThreshold(
      goal,
      units,
      exercises.find((e) => e.id === goal.exercise_id),
    );
  }
  const kg = goal.reads === "body_weight";
  const show = (v: string) => number(kg ? inUnits(v, units) : Number(v));
  const unit = kg ? (units === "us" ? "lb" : "kg") : goal.unit;
  // A goal value has no name of its own; its number and unit say enough (audit 13).
  const words = (...parts: (string | null)[]) => parts.filter(Boolean).join(" ");
  if (goal.direction === "between" && goal.threshold_high) {
    const range = words("between", show(goal.threshold), "and", show(goal.threshold_high), unit);
    return kg ? `Body weight ${range}` : `B${range.slice(1)}`;
  }
  const side = goal.direction === "at_least" ? "or more" : "or less";
  return words(kg ? "Body weight" : null, show(goal.threshold), unit, side);
}

const NUTRIENT_UNIT: Record<string, string> = {
  calories: "kcal",
  protein: "g protein",
  carbs: "g carbs",
  fat: "g fat",
  fibre_g: "g fibre",
  sugar_g: "g sugar",
  saturated_fat_g: "g saturated fat",
  sodium_mg: "mg sodium",
};

const FOOD_LABEL: Record<string, string> = {
  vegetable: "vegetable portions",
  fruit: "fruit portions",
  whole_grain: "whole-grain portions",
  legume: "legume portions",
  ultra_processed: "ultra-processed portions",
};

/** What a habit counts or sums, in the words its target reads in. */
export function habitUnit(habit: Habit): string {
  switch (habit.matcher) {
    case "training":
      return habit.activity_type && habit.activity_type !== "other"
        ? `${habit.activity_type === "strength" ? "strength session" : habit.activity_type}s`
        : "training sessions";
    case "meals":
      return "meals";
    case "reflections":
      return "reflections";
    case "nutrient":
      return NUTRIENT_UNIT[habit.nutrient ?? ""] ?? "";
    case "food_label":
      return FOOD_LABEL[habit.food_label ?? ""] ?? "portions";
    case "measurement":
      return habit.measurement_kind === "sleep" ? "h sleep" : "steps";
    default:
      return "";
  }
}

/** "At least 8,000 steps a day", "Yes or no, each week", "Meals, each day". */
export function habitLine(habit: Habit, target: Target | null): string {
  const each = habit.period === "day" ? "a day" : "a week";
  if (habit.measure === "check_in")
    return `Yes or no, ${habit.period === "day" ? "each day" : "each week"}`;
  const unit = habitUnit(habit);
  if (!target || target.value == null) {
    return `${unit.charAt(0).toUpperCase()}${unit.slice(1)} ${each}, no target`;
  }
  const value = number(Number(target.value));
  if (target.direction === "about") {
    return `About ${value} ± ${number(Number(target.tolerance))} ${unit} ${each}`;
  }
  return `${target.direction === "at_least" ? "At least" : "At most"} ${value} ${unit} ${each}`;
}

/**
 * Each system of the tree once, in its season's order: the tree reaches a
 * system through every goal it serves, but on Season it is a peer (T75).
 */
export function treeSystems(goals: GoalNode[]): SystemNode[] {
  const seen = new Map<string, SystemNode>();
  for (const g of goals)
    for (const s of g.systems) if (!seen.has(s.system.id)) seen.set(s.system.id, s);
  return [...seen.values()].sort((a, b) => a.system.position - b.system.position);
}

type Reading = { value: string } | null;

/**
 * How far an achievement's best is from its threshold, or a slipped state from
 * its bound: "20 lb", "1:08", "2.5 min". Null when there is no value to
 * measure from or nothing is left to close (constitution 1.1).
 */
export function goalGap(goal: Goal, state: string, value: Reading, units: Units): string | null {
  if (!value || !["not_yet", "not_reached_by", "slipped"].includes(state)) return null;
  const v = Number(value.value);
  const lo = Number(goal.threshold);
  const hi = goal.threshold_high == null ? null : Number(goal.threshold_high);
  let gap: number;
  if (goal.reads === "best_time" || goal.direction === "at_most") gap = v - lo;
  else if (goal.direction === "at_least") gap = lo - v;
  else gap = v < lo ? lo - v : hi != null && v > hi ? v - hi : 0;
  if (!(gap > 0)) return null;
  if (goal.reads === "best_time") return clock(gap);
  if (goal.reads === "goal_values") return `${number(gap)} ${goal.unit ?? ""}`.trim();
  const shown = inUnits(String(gap), units);
  return shown > 0 ? `${number(shown)} ${units === "us" ? "lb" : "kg"}` : null;
}

/** "49:08" or "1:52:30" in seconds; null when it isn't a time. */
export function parseClock(text: string): number | null {
  const parts = text.trim().split(":");
  if (parts.length < 2 || parts.length > 3 || parts.some((p) => !/^\d+$/.test(p))) return null;
  const n = parts.map(Number);
  if (n.slice(1).some((p) => p >= 60)) return null;
  return n.reduce((total, p) => total * 60 + p, 0);
}

const DISTANCE_NAMES: Record<string, string> = {
  "5000": "5K",
  "10000": "10K",
  "21097.5": "Half marathon",
  "42195": "Marathon",
};

/** "10K", "Half marathon", "8 km": the name a runner gives the distance. */
export function distanceName(metres: number): string {
  return DISTANCE_NAMES[String(metres)] ?? `${number(metres / 1000)} km`;
}

/**
 * The title a goal gets when the person leaves it blank, from its reading:
 * "10K under 50:00", "Bench Press 225 lb × 1". Other readings need words.
 */
export function defaultGoalTitle(
  reading:
    | { reads: "best_time"; metres: number; seconds: number }
    | { reads: "personal_record"; exercise: string; load: string; unit: string; reps: number },
): string {
  if (reading.reads === "best_time") {
    return `${distanceName(reading.metres)} under ${clock(reading.seconds)}`;
  }
  return `${reading.exercise} ${reading.load} ${reading.unit} × ${reading.reps}`;
}

/** "Winter 2026", named for the season of the year `today` falls in, to edit or keep. */
export function defaultSeasonName(today: string): string {
  const [year, month] = today.split("-").map(Number);
  const name = ["Winter", "Spring", "Summer", "Autumn"][Math.floor((month % 12) / 3)];
  return `${name} ${year}`;
}

/** Monday of the week holding `today`, as YYYY-MM-DD. */
export function weekStart(today: string): string {
  const day = new Date(`${today}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7));
  return day.toISOString().slice(0, 10);
}

/**
 * Each habit of the tree once: a system serving several goals shows under each
 * of them, but its habits are its own (T71).
 */
export function treeHabits(goals: GoalNode[]): HabitNode[] {
  const seen = new Map<string, HabitNode>();
  for (const g of goals)
    for (const s of g.systems)
      for (const h of s.habits) if (!seen.has(h.habit.id)) seen.set(h.habit.id, h);
  return [...seen.values()];
}

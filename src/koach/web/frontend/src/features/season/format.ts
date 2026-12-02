import { displayNumber } from "@/features/log/measurements";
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
 * "Achievement · counts from Nov 29 · by Jan 31", "State · until Mar 31": an
 * achievement counts only what was logged from the day it was created (T71).
 */
export function goalKindLine(goal: Goal): string {
  if (goal.kind === "keep") {
    return goal.end_date ? `State · until ${shortDate(goal.end_date)}` : "State";
  }
  const from = `Achievement · counts from ${shortDate(goal.counts_from)}`;
  return goal.end_date ? `${from} · by ${shortDate(goal.end_date)}` : from;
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
 * "Values you record at most 25 min", "Deadlift: 3 reps or more at 140 kg or more".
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
  const what = kg ? "Body weight" : "Values you record";
  if (goal.direction === "between" && goal.threshold_high) {
    return `${what} between ${show(goal.threshold)} and ${show(goal.threshold_high)} ${unit}`;
  }
  const side = goal.direction === "at_least" ? "at least" : "at most";
  return `${what} ${side} ${show(goal.threshold)} ${unit}`;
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

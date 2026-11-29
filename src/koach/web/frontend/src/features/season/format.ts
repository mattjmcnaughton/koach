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

function number(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

/** A kg value in the person's units, rounded for display only (D9). */
function inUnits(kg: string, units: Units): number {
  return displayNumber(kg, units === "us" ? "lb" : "kg");
}

/** A goal's number as shown: kg in the person's units, goal values in the goal's unit. */
export function goalValueText(goal: Goal, value: string, units: Units): string {
  if (goal.reads === "goal_values") return `${number(Number(value))} ${goal.unit ?? ""}`.trim();
  return `${number(inUnits(value, units))} ${units === "us" ? "lb" : "kg"}`;
}

export function shortDate(iso: string): string {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

/** "Reach goal · by Jan 31", "Keep goal · until Mar 31", or the kind alone. */
export function goalKindLine(goal: Goal): string {
  const kind = goal.kind === "reach" ? "Reach goal" : "Keep goal";
  if (!goal.end_date) return kind;
  return `${kind} · ${goal.kind === "reach" ? "by" : "until"} ${shortDate(goal.end_date)}`;
}

/** What the goal reads and its threshold: "Body weight between 165 and 172 lb". */
export function goalThreshold(goal: Goal, units: Units): string {
  const kg = goal.reads !== "goal_values";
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

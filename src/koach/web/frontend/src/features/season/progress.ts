import type { ApiResult } from "@/lib/api";
import { type Habit, type Target, habitUnit, shortDate } from "./format";

export type HabitProgress = ApiResult<"/api/progress">["habits"][number];
export type Reading = HabitProgress["progress"];
export type RecordMark = HabitProgress["record"][number];

/** The unit beside a compact number: "kcal", "g", "portions", "h", or none. */
function shortUnit(habit: Habit, value: number, plus: boolean): string {
  switch (habit.matcher) {
    case "nutrient":
      return habitUnit(habit).split(" ")[0];
    case "food_label":
      return value === 1 && !plus ? "portion" : "portions";
    case "measurement":
      return habit.measurement_kind === "sleep" ? "h" : "";
    default:
      return "";
  }
}

function amount(habit: Habit, value: string): string {
  const digits = habit.measurement_kind === "sleep" ? 1 : 0;
  return Number(value).toLocaleString("en-US", { maximumFractionDigits: digits });
}

function withUnit(text: string, unit: string): string {
  return unit ? `${text} ${unit}` : text;
}

/**
 * The compact number (UI-4): "4,100 of 8,000", "≈1,450 of about 2,200 kcal",
 * "1+ of at most 1 portion", "2+ portions", "Yes", and "—" when nothing is known.
 * Words, not ~ and ≤ (audit 13).
 */
export function compactProgress(habit: Habit, reading: Reading, target: Target | null): string {
  if (reading.state === "off") return "Off";
  if (habit.measure === "check_in") {
    return reading.answer == null ? "—" : reading.answer ? "Yes" : "No";
  }
  if (reading.value == null) return "—";
  const approx = reading.estimated ? "≈" : "";
  const plus = reading.incomplete ? "+" : "";
  const known = `${approx}${amount(habit, reading.value)}${plus}`;
  const goal = targetText(habit, target);
  if (goal === null) {
    return withUnit(known, shortUnit(habit, Number(reading.value), reading.incomplete));
  }
  return `${known} of ${goal}`;
}

/** The target alone, for Today's numbers: "2,250 kcal", "at most 1 portion", "8,000"; null without one. */
export function targetText(habit: Habit, target: Target | null): string | null {
  if (!target || target.value == null) return null;
  const mark =
    target.direction === "at_most" ? "at most " : target.direction === "about" ? "about " : "";
  const goal = Number(target.value);
  return withUnit(`${mark}${amount(habit, target.value)}`, shortUnit(habit, goal, false));
}

/** Colour carries the state: grey unknown, ink in progress, pine reached, honey over. */
export function progressTone(reading: Reading): string {
  switch (reading.state) {
    case "not_recorded":
    case "off":
      return "text-faint";
    case "reached":
    case "on_target":
      return "text-pine-strong";
    case "over":
      return "text-honey";
    default:
      return "text-ink";
  }
}

function gapWords(habit: Habit, gaps: Reading["gaps"]): string[] {
  const what =
    habit.matcher === "food_label"
      ? "portions"
      : habit.matcher === "measurement"
        ? habit.measurement_kind === "sleep"
          ? "sleep"
          : "steps"
        : (habit.nutrient ?? "a value");
  return Object.entries(gaps).map(
    ([noun, n]) => `${n} ${noun}${n === 1 ? "" : "s"} without ${what}`,
  );
}

// The habit line's unit, with sleep in words for the sentence.
function longUnit(habit: Habit): string {
  return habit.measurement_kind === "sleep" ? "hours of sleep" : habitUnit(habit);
}

function stateWord(reading: Reading, target: Target | null): string {
  switch (reading.state) {
    case "in_progress":
      return "In progress";
    case "reached":
      return "Reached";
    case "not_reached":
      return "Not reached";
    case "over":
      return "Over";
    case "on_target":
      if (target?.direction === "at_most") {
        return Number(reading.value) === Number(target.value) ? "At the limit" : "Within limit";
      }
      return "On target";
    default:
      return "";
  }
}

/**
 * The full sentence for the habit detail and screen readers (UI-4, TDD 9):
 * "4,100 steps, target at least 8,000 · In progress", or naming the gap,
 * "2 vegetable portions so far, 1 meal without portions".
 */
export function progressSentence(habit: Habit, reading: Reading, target: Target | null): string {
  if (reading.state === "off") return "Off day, not judged";
  if (habit.measure === "check_in") {
    return reading.answer == null ? "Not answered" : reading.answer ? "Yes" : "No";
  }
  const gaps = gapWords(habit, reading.gaps);
  if (reading.value == null) {
    return gaps.length ? `Not recorded · ${gaps.join(", ")}` : "Not recorded";
  }
  const unit = longUnit(habit);
  const one = Number(reading.value) === 1 && !reading.incomplete && unit.endsWith("s");
  const known = `${reading.estimated ? "about " : ""}${amount(habit, reading.value)} ${one ? unit.slice(0, -1) : unit}`;
  const actual = gaps.length ? `${known} so far, ${gaps.join(", ")}` : known;
  if (!target || target.value == null) return actual;
  const side = { at_least: "at least", at_most: "at most", about: "about" }[
    target.direction ?? "at_least"
  ];
  const tolerance =
    target.direction === "about" ? ` ± ${amount(habit, target.tolerance ?? "0")}` : "";
  const word = stateWord(reading, target);
  return `${actual}; target ${side} ${amount(habit, target.value)}${tolerance}${word ? ` · ${word}` : ""}`;
}

const MARK_WORD = {
  reached: "reached",
  recorded: "recorded, not reached",
  not_recorded: "not recorded",
  off: "off",
} as const;

/** The recent record in words: "Last 7 days: Thu not recorded, …, Wed reached". */
export function recordLabel(habit: Habit, record: RecordMark[]): string {
  const name = (iso: string) =>
    habit.period === "day"
      ? new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { weekday: "short" })
      : `week of ${shortDate(iso)}`;
  const parts = record.flatMap((m) =>
    m.mark === null ? [] : [`${name(m.period_start)} ${MARK_WORD[m.mark]}`],
  );
  return `${habit.period === "day" ? "Last 7 days" : "Last 4 weeks"}: ${parts.join(", ")}`;
}

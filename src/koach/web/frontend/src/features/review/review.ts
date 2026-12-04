import { paceClock, paceUnit } from "@/features/today/planText";
import { SPLIT } from "@/features/today/splits";
import {
  displayDistance,
  distanceUnit,
  formatSeconds,
  readLoad,
} from "@/features/training/training";
import type { Units } from "@/features/training/training";
import type { DayMark } from "@/features/week/plans";
import type { components } from "@/lib/api.gen";

// The weekly review (T77) reads only; these turn its read into words.

export type Review = components["schemas"]["WeeklyReviewOut"];
export type ReviewPlan = components["schemas"]["ReviewPlanOut"];
export type ReviewMiss = components["schemas"]["ReviewMissOut"];
export type ReviewHabit = components["schemas"]["ReviewHabitOut"];
export type Hit = NonNullable<components["schemas"]["ReviewPeriodOut"]["hit"]>;
type PlanState = ReviewPlan["state"];

export const STATE_LABELS: Record<PlanState, string> = {
  done: "Done",
  partly_done: "Partly done",
  skipped: "Skipped",
  replaced: "Replaced",
  unrecorded: "Not recorded",
  planned: "Planned",
};

/**
 * A pill for an outcome, as Week's; an unrecorded or coming plan is words with
 * no pill (A16), never a miss.
 */
export const STATE_TONES: Partial<Record<PlanState, string>> = {
  done: "bg-pine-soft text-pine-strong",
  partly_done: "bg-honey-soft text-honey",
  skipped: "bg-stone-soft text-muted",
  replaced: "bg-plum-soft text-plum",
};

/** A load in the exercise's own unit, as Finish and Week show it. */
function load(kg: string, miss: ReviewMiss): string {
  const unit = miss.load_unit ?? "kg";
  return `${readLoad(kg, unit)} ${unit}`;
}

/** "Bench press set 3: 4 of 5 reps", in the person's units. */
export function missText(miss: ReviewMiss, units: Units): string {
  // A steady run's slow mile names the mile, not its one rep.
  const which = miss.split
    ? `${miss.exercise_name ?? "Run"} ${SPLIT.name.toLowerCase()} ${miss.split}`
    : `${miss.exercise_name ?? "Exercise"} set ${miss.working_set}`;
  const planned = miss.planned;
  const actual = miss.actual;
  if (miss.kind === "not_done" || planned == null || actual == null) return `${which}: not done`;
  switch (miss.kind) {
    case "reps":
      return `${which}: ${Number(actual)} of ${Number(planned)} reps`;
    case "load":
      return `${which}: ${load(actual, miss)}, planned ${load(planned, miss)}`;
    case "distance":
      return `${which}: ${displayDistance(actual, units)} of ${displayDistance(planned, units)} ${distanceUnit(units)}`;
    case "time":
      return `${which}: ${formatSeconds(Number(actual))} of ${formatSeconds(Number(planned))}`;
    case "pace":
      return `${which}: ${paceClock(Number(actual), units)}${paceUnit(units)}, slower than ${paceClock(Number(planned), units)}`;
  }
}

/**
 * The review's lead, a sentence (A14): "2 of 4 planned sessions done, 2 to
 * come." With nothing planned, what was recorded is the news (B6).
 */
export function reviewLead(review: Review): string {
  const plans = review.days.flatMap((d) => d.plans).filter((p) => p.kind === "workout");
  const recorded = review.days.reduce((n, d) => n + d.sessions.length, 0);
  const s = (n: number) => (n === 1 ? "" : "s");
  if (plans.length === 0) {
    return recorded
      ? `${recorded} workout${s(recorded)} recorded, none planned.`
      : "Nothing planned this week.";
  }
  const done = plans.filter((p) => p.state === "done" || p.state === "partly_done").length;
  const toCome = plans.filter((p) => p.state === "planned").length;
  const lead = `${done} of ${plans.length} planned session${s(plans.length)} done`;
  return toCome ? `${lead}, ${toCome} to come.` : `${lead}.`;
}

/** A day's mark in the strip, as Week's: done, a workout waiting, or rest. */
export function reviewMark(day: Review["days"][number]): DayMark {
  const workouts = day.plans.filter((p) => p.kind === "workout");
  if (day.sessions.length || workouts.some((p) => p.state === "done" || p.state === "partly_done"))
    return "done";
  if (workouts.some((p) => p.state === "planned" || p.state === "unrecorded")) return "planned";
  if (day.plans.some((p) => p.kind === "rest")) return "rest";
  return null;
}

/** "3 of 5 planned done · 2 partly · 1 skipped · 1 not recorded": only plans
 * whose day has come; partly done counts as done, as in the lead. */
export function planSummary(review: Review): string {
  const plans = review.days.flatMap((d) => d.plans).filter((p) => p.kind === "workout");
  const due = plans.filter((p) => p.state !== "planned");
  const count = (state: ReviewPlan["state"]) => due.filter((p) => p.state === state).length;
  if (plans.length === 0) return "Nothing planned this week";
  if (due.length === 0) return `${plans.length} planned, none due yet`;
  const parts: [ReviewPlan["state"], string][] = [
    ["partly_done", "partly"],
    ["replaced", "replaced"],
    ["skipped", "skipped"],
    ["unrecorded", "not recorded"],
  ];
  return [
    `${count("done") + count("partly_done")} of ${due.length} planned done`,
    ...parts.map(([state, word]) => (count(state) ? `${count(state)} ${word}` : null)),
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Hits out of the periods judged; off days and the period in progress don't count. */
export function hitsLine(habit: ReviewHabit): string {
  const off = habit.periods.filter((p) => p.hit === "off").length;
  if (habit.judged === 0) {
    const running = habit.periods.some((p) => p.hit === "in_progress");
    return running ? "In progress" : off ? "Off" : "Not judged yet";
  }
  const unit = habit.period === "week" ? "week" : "day";
  const line = `${habit.hits} of ${habit.judged} ${unit}${habit.judged === 1 ? "" : "s"}`;
  return off ? `${line} · ${off} off` : line;
}

export const HIT_LABELS: Record<Hit, string> = {
  reached: "reached",
  missed: "not reached",
  not_recorded: "not recorded",
  recorded: "recorded, nothing to judge",
  off: "off day",
  in_progress: "in progress",
  upcoming: "to come",
};

import { type Goal, clock } from "@/features/season/format";
import type { GoalStatus } from "@/features/season/goalStatus";
import { repsText } from "@/features/training/templates";
import type { SetTargetOut } from "@/features/training/templates";
import {
  type Exercise,
  type RecordedSet,
  type Units,
  amountBy,
  minutesText,
} from "@/features/training/training";
import { planLoad, readLoad } from "@/features/training/training";
import type { PlanItem } from "@/features/week/plans";
import type { components } from "@/lib/api.gen";
import { SPLIT } from "./splits";

// What Today's planned workout card and its sheets say (T73): the focus goal's
// best, gap and today's target, the plan in short lines, and plan beside
// actual. Every number is read from the plan, the log or the goal's status;
// nothing is guessed, and an unknown value shows as "–".

export type Workout = NonNullable<PlanItem["workout"]>;
export type PlanRecording = components["schemas"]["PlanRecordingOut"];
export type Miss = PlanRecording["misses"][number];

const METRES_PER_MILE = 1609.344;

/** A distance in the person's units: "1 mi", "400 m", "5 km". */
export function distanceText(metres: number, units: Units): string {
  if (units === "us") {
    const miles = metres / METRES_PER_MILE;
    if (miles < 0.25) return `${Math.round(metres)} m`;
    return `${Math.round(miles * 100) / 100} mi`;
  }
  return metres < 1000 ? `${Math.round(metres)} m` : `${Math.round(metres / 10) / 100} km`;
}

/** Seconds per km as a pace in the person's units, without the unit: "7:35". */
export function paceClock(perKm: number, units: Units): string {
  return clock(units === "us" ? (perKm * METRES_PER_MILE) / 1000 : perKm);
}

export function paceUnit(units: Units): string {
  return units === "us" ? "/mi" : "/km";
}

/** A target's pace range: "7:35–7:45/mi"; null without one. */
export function paceRange(target: SetTargetOut, units: Units): string | null {
  if (target.pace_min_s_per_km == null || target.pace_max_s_per_km == null) return null;
  const low = paceClock(Number(target.pace_min_s_per_km), units);
  const high = paceClock(Number(target.pace_max_s_per_km), units);
  return `${low === high ? low : `${low}–${high}`}${paceUnit(units)}`;
}

/** A load in the exercise's unit without it, as on a bar: "175", or "BW". */
export function loadText(kg: string, exercise: Exercise | undefined): string {
  if (exercise?.load_convention === "bodyweight_plus" && !Number(kg)) return "BW";
  return readLoad(kg, exercise?.unit ?? "kg");
}

/** One target's amount: "5", "4–6", "AMRAP", "1 mi", "2:00". */
export function targetAmount(target: SetTargetOut, units: Units): string {
  if (target.distance_m != null) return distanceText(Number(target.distance_m), units);
  if (target.duration_seconds != null) return clock(target.duration_seconds);
  return repsText(target);
}

function targetLoad(target: SetTargetOut, exercise: Exercise | undefined): string | null {
  const kg = target.load_kg ?? target.resolved?.load_kg ?? null;
  if (kg == null) return null;
  const text = loadText(kg, exercise);
  return text === "BW" || !exercise ? text : planLoad(kg, exercise);
}

/**
 * A recorded set's load as read: the plan's figure, rounded as planned, when
 * the set kept the plan's load; what was recorded when it differs.
 */
export function recordedLoad(
  set: RecordedSet,
  target: SetTargetOut | undefined,
  exercise: Exercise | undefined,
): string | null {
  if (set.load_kg == null) return null;
  const planned = target && (target.load_kg ?? target.resolved?.load_kg ?? null);
  if (target && planned != null && Number(set.load_kg) === Number(planned))
    return targetLoad(target, exercise);
  return loadText(set.load_kg, exercise);
}

/**
 * An exercise's working sets: "3 × 5 @ 175 lb", "3 × 4–6", "5, 5, 3 @ 135 lb"; a
 * load shown only when the sets share it.
 */
export function targetsLine(sets: SetTargetOut[], exercise: Exercise | undefined, units: Units) {
  const working = sets.filter((s) => s.set_type === "working");
  const shown = working.length ? working : sets;
  const amounts = [...new Set(shown.map((s) => targetAmount(s, units)))];
  const loads = [...new Set(shown.map((s) => targetLoad(s, exercise)))];
  const amount =
    amounts.length === 1
      ? `${shown.length} × ${amounts[0]}`
      : shown.map((s) => targetAmount(s, units)).join(", ");
  const [load] = loads;
  return loads.length === 1 && load && load !== "BW"
    ? `${amount} @ ${load} ${exercise?.unit ?? "kg"}`
    : amount;
}

/**
 * A run's segments in words (A12): "1 mi warm-up · 2 × 1 mi at 7:35–7:45/mi ·
 * 2:00 jog · 1 mi cool-down", or "3 mi at 9:15–9:45/mi" for one.
 */
export function segmentsLine(sets: SetTargetOut[], units: Units): string {
  const one = (s: SetTargetOut) => {
    const pace = paceRange(s, units);
    return pace ? `${targetAmount(s, units)} at ${pace}` : targetAmount(s, units);
  };
  if (sets.length === 1) return one(sets[0]);
  const parts: string[] = [];
  const reps = sets.filter((s) => s.label === "rep" || (!s.label && s.set_type === "working"));
  const jogs = sets.filter((s) => s.label === "jog");
  for (const s of sets.filter((x) => x.label === "warm_up")) parts.push(`${one(s)} warm-up`);
  if (reps.length) {
    const shapes = [...new Set(reps.map(one))];
    parts.push(shapes.length === 1 ? `${reps.length} × ${shapes[0]}` : shapes.join(", "));
  }
  if (jogs.length) parts.push(`${targetAmount(jogs[0], units)} jog${jogs.length > 1 ? "s" : ""}`);
  for (const s of sets.filter((x) => x.label === "cool_down")) parts.push(`${one(s)} cool-down`);
  return parts.join(" · ");
}

/** A recorded set's amount on a plan's line: its reps, a ruck's "45 min", a carry's "0:45". */
export function doneAmount(
  set: Pick<RecordedSet, "reps" | "duration_seconds" | "distance_m">,
  exercise: Exercise | undefined,
  units: Units,
): string {
  if (set.reps != null) return String(set.reps);
  const by = amountBy(exercise);
  if (by === "minutes" && set.duration_seconds != null)
    return `${minutesText(set.duration_seconds)} min`;
  if (by === "time" && set.duration_seconds != null) return clock(set.duration_seconds);
  if (set.distance_m != null) return distanceText(Number(set.distance_m), units);
  return "–";
}

export function isSegments(exercise: Exercise | undefined): boolean {
  // A ruck or carry is measured by distance too, but reads as its time and load.
  return exercise?.measured_by === "distance" && amountBy(exercise) === "distance";
}

/**
 * The plan in sentence parts, one per exercise, with units (A12):
 * { name: "Back squat", amount: "3 × 5", load: "100 kg" }; a run's segments
 * are the amount alone.
 */
export function planParts(
  workout: Workout,
  library: Map<string, Exercise>,
  units: Units,
): { name: string; amount: string; load: string | null }[] {
  return workout.exercises.map((e) => {
    const exercise = library.get(e.exercise_id);
    if (isSegments(exercise)) return { name: "", amount: segmentsLine(e.sets, units), load: null };
    // targetsLine adds " @ load" only when the shown sets share one load.
    const [amount, load] = targetsLine(e.sets, exercise, units).split(" @ ");
    return {
      name: exercise?.name ?? "Exercise",
      amount,
      load: load ?? null,
    };
  });
}

export type Focus = {
  goal: Goal;
  best: string;
  gap: string;
  today: string | null;
};

function number(n: number): string {
  return String(Math.round(n * 10) / 10);
}

/**
 * The card's lead (T73): ◎ the focus goal, its best and gap read live from
 * the log (T71), and today's target from the plan, not from the goal.
 */
export function focusOf(
  workout: Workout,
  goals: Goal[],
  statuses: GoalStatus[],
  library: Map<string, Exercise>,
  units: Units,
): Focus | null {
  const goal = goals.find((g) => g.id === workout.focus_goal_id);
  if (!goal) return null;
  return {
    goal,
    ...progressOf(goal, statuses, units),
    today: todaysTarget(workout, goal, library, units),
  };
}

/** A goal's best so far and what's left, read live from the log (T71). */
export function progressOf(
  goal: Goal,
  statuses: GoalStatus[],
  units: Units,
): { best: string; gap: string } {
  const status = statuses.find((s) => s.goal_id === goal.id);
  const value = status?.value ? Number(status.value.value) : null;
  const threshold = Number(goal.threshold);
  const unit = units === "us" ? "lb" : "kg";
  let best = "–";
  let gap = "–";
  if (value != null) {
    const met = status?.state === "reached" || status?.state === "holding";
    if (goal.reads === "best_time") {
      best = clock(value);
      gap = met ? "Reached" : clock(Math.max(0, value - threshold));
    } else if (goal.reads === "personal_record") {
      const shown = (kg: number) => Number(readLoad(String(kg), unit));
      best = `${number(shown(value))} × ${goal.reps}`;
      gap = met ? "Reached" : `${number(Math.max(0, shown(threshold) - shown(value)))} ${unit}`;
    } else {
      const shown = (v: number) =>
        goal.reads === "body_weight" ? Number(readLoad(String(v), unit)) : v;
      const what = goal.reads === "body_weight" ? ` ${unit}` : ` ${goal.unit ?? ""}`;
      best = `${number(shown(value))}${what}`.trim();
      gap = met ? "Holding" : `${number(Math.abs(shown(threshold) - shown(value)))}${what}`.trim();
    }
  }
  return { best, gap };
}

function todaysTarget(
  workout: Workout,
  goal: Goal,
  library: Map<string, Exercise>,
  units: Units,
): string | null {
  const forGoal = workout.exercises.find((e) => e.exercise_id === goal.exercise_id);
  const chosen =
    forGoal ??
    (goal.reads === "best_time"
      ? workout.exercises.find((e) => isSegments(library.get(e.exercise_id)))
      : workout.exercises[0]);
  if (!chosen) return null;
  const exercise = library.get(chosen.exercise_id);
  if (isSegments(exercise)) {
    const reps = chosen.sets.filter((s) => s.label === "rep");
    return segmentsLine(reps.length ? reps : chosen.sets, units);
  }
  // A sentence, so "at" (A12); targetsLine keeps "@" for the set table.
  return targetsLine(chosen.sets, exercise, units).replace(" @ ", " at ");
}

/** Whether a recorded value differs from what its target planned (honey). */
export function changedReps(set: RecordedSet, target: SetTargetOut | undefined): boolean {
  if (!target || set.reps == null) return false;
  if (target.reps_min == null) return false;
  if (target.amrap) return set.reps < target.reps_min;
  return set.reps < target.reps_min || set.reps > (target.reps_max ?? target.reps_min);
}

/** Whether a recorded load reads other than the plan's: typing the rounded figure shown is no change. */
export function changedLoad(
  set: RecordedSet,
  target: SetTargetOut | undefined,
  exercise: Exercise | undefined,
): boolean {
  if (exercise?.unit !== "lb") {
    const kg = target?.load_kg ?? target?.resolved?.load_kg ?? null;
    return kg != null && set.load_kg != null && Number(set.load_kg) !== Number(kg);
  }
  const planned = target && targetLoad(target, exercise);
  return planned != null && set.load_kg != null && recordedLoad(set, target, exercise) !== planned;
}

/** A segment's pace from its time and distance, seconds per km; null unknown. */
export function segmentPace(seconds: number | null, metres: number | null): number | null {
  return seconds != null && metres ? (seconds * 1000) / metres : null;
}

/** Whether a known pace is outside its target's range (honey). */
export function offPace(perKm: number | null, target: SetTargetOut | undefined): boolean {
  if (perKm == null || target?.pace_min_s_per_km == null || target.pace_max_s_per_km == null)
    return false;
  // Compared at the precision the limit is stored in, as the server does, so
  // a run exactly at a per-mile limit is on pace.
  const pace = Math.round(perKm * 1e6) / 1e6;
  return pace < Number(target.pace_min_s_per_km) || pace > Number(target.pace_max_s_per_km);
}

/** "m:ss" or plain seconds typed for a time; null when blank or not a time. */
export function parseClock(text: string): number | null {
  const value = text.trim();
  if (!value) return null;
  const parts = value.split(":").map((p) => p.trim());
  if (parts.some((p) => !/^\d+$/.test(p)) || parts.length > 3) return null;
  return parts.reduce((total, p) => total * 60 + Number(p), 0);
}

/** Why Koach suggests Partly done, from the first miss: "bench set 3 came in under its 5". */
export function missLine(
  miss: Miss,
  library: Map<string, Exercise>,
  units: Units,
  segments: boolean,
  workout?: Workout | null,
): string {
  const name = segments ? "rep" : (library.get(miss.exercise_id)?.name ?? "a set").toLowerCase();
  const which = miss.split
    ? `${SPLIT.name.toLowerCase()} ${miss.split}`
    : segments
      ? `segment ${miss.set}`
      : `${name} set ${workingNumber(workout, miss.exercise_id, miss.set)}`;
  const planned = miss.planned == null ? null : Number(miss.planned);
  switch (miss.kind) {
    case "not_done":
      return `${which} wasn't done`;
    case "reps":
      return `${which} came in under its ${planned}`;
    case "load":
      return `${which} was lighter than planned`;
    case "distance":
      return `${which} was short of its distance`;
    case "time":
      return `${which} was short of its time`;
    case "pace":
      return `${which} ran ${paceClock(Number(miss.actual), units)}${paceUnit(units)}, slower than ${paceClock(planned ?? 0, units)}`;
  }
}

/**
 * A planned set's number as the screens show it, among the exercise's working
 * sets: the server numbers every target, warm-ups too (T74).
 */
export function workingNumber(
  workout: Workout | null | undefined,
  exerciseId: string,
  set: number,
): number {
  const targets = workout?.exercises.find((e) => e.exercise_id === exerciseId)?.sets ?? [];
  const warmUps = targets.slice(0, set - 1).filter((t) => t.set_type === "warm_up").length;
  return set - warmUps;
}

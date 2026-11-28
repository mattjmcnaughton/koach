// A goal's status: one number compared with a threshold, read from a personal
// record, body weight or the goal's own values. Always worked out on read, never
// stored, and never a duration or a streak.
import { type Entry, type Exercise, type Goal, type GoalReading, type State, type ThresholdDirection, MEASUREMENTS, addDays, dayMonthShort, weekStart } from "./domain";
import type { ProgressTone } from "./habits";

export type GoalState = "reached" | "notYet" | "notReachedBy" | "holding" | "slipped" | "kept" | "notKept" | "notKnown";

export interface GoalStatus {
  state: GoalState;
  /** The date of the evidence: when it was reached, the value it reads, or the end date that passed. */
  on?: string;
  /** What was recorded: "best 205 lb", "172.4 lb", "5 of 6 weeks recorded", "last value Nov 10". */
  detail?: string;
  /** The value it read is an estimate. */
  estimated?: boolean;
  /** Grey not known or nothing recorded, ink not yet, green reached, holding or kept, honey slipped or not kept. Never red. */
  tone: ProgressTone;
}

/** One dated number a goal reads. */
interface Reading {
  on: string;
  value: number;
  estimated?: boolean;
}

type WeighIn = Extract<Entry, { kind: "measurement" }>;
type Threshold = { direction: ThresholdDirection; value: number; high?: number };

/** The unit a goal's number is shown in. */
export function goalUnit(reading: GoalReading, exercises: Exercise[]): string {
  if (reading.from === "goalValues") return reading.unit;
  if (reading.from === "bodyWeight") return MEASUREMENTS.weight.unit;
  return exercises.find((x) => x.id === reading.exerciseId)?.unit ?? "lb";
}

/** "172.4 lb", "52 min". */
function withUnit(value: number, unit: string): string {
  return unit ? `${value.toLocaleString()} ${unit}` : value.toLocaleString();
}

export function meets(t: Threshold, value: number): boolean {
  switch (t.direction) {
    case "atMost":
      return value <= t.value;
    case "atLeast":
      return value >= t.value;
    // The range includes both ends.
    case "between":
      return value >= t.value && value <= (t.high ?? t.value);
  }
}

/**
 * The dated numbers a body-weight or goal-values goal reads, oldest first, from
 * the day the goal started. Body weight can be taken several times a day; a goal
 * uses the day's latest. A date holds one goal value.
 */
function readings(state: State, goal: Goal, today: string): Reading[] {
  const within = (on: string) => on >= goal.started && on <= today;
  if (goal.reads.from === "goalValues") return goal.values.filter((v) => within(v.on)).map((v) => ({ on: v.on, value: v.value })).sort((a, b) => a.on.localeCompare(b.on));
  const byDay = new Map<string, WeighIn>();
  for (const e of state.entries) {
    if (e.kind !== "measurement" || e.name !== "weight" || !within(e.date)) continue;
    const seen = byDay.get(e.date);
    if (!seen || (e.time ?? "") >= (seen.time ?? "")) byDay.set(e.date, e);
  }
  return [...byDay.values()].map((e) => ({ on: e.date, value: e.value, estimated: e.estimates?.includes("value") })).sort((a, b) => a.on.localeCompare(b.on));
}

/** When a reach goal was reached, and otherwise the best value so far. */
function reach(state: State, goal: Goal, today: string): { on?: string; detail?: string; nothing?: boolean } {
  const r = goal.reads;
  const unit = goalUnit(r, state.exercises);
  if (r.from !== "personalRecord") {
    const all = readings(state, goal, today);
    const first = all.find((x) => meets(r, x.value));
    if (first) return { on: first.on };
    if (all.length === 0) return { detail: r.from === "bodyWeight" ? "no weigh-ins" : "no values", nothing: true };
    // The value nearest the threshold: the lowest for "at most", the highest for "at least".
    const values = all.map((x) => x.value);
    return { detail: `best ${withUnit(r.direction === "atMost" ? Math.min(...values) : Math.max(...values), unit)}` };
  }
  // A personal record: working sets from the goal's start whose reps and load are both known. Warm-ups and unknown values never count.
  let best: number | undefined;
  const sessions = state.entries
    .filter((e): e is Extract<Entry, { kind: "training" }> => e.kind === "training" && e.date >= goal.started && e.date <= today)
    .sort((a, b) => a.date.localeCompare(b.date));
  for (const e of sessions)
    for (const x of e.exercises)
      if (x.exerciseId === r.exerciseId)
        for (const set of x.sets) {
          if (set.type !== "working" || set.reps === undefined || set.load === undefined || set.reps < r.reps) continue;
          if (set.load >= r.load) return { on: e.date };
          best = Math.max(best ?? set.load, set.load);
        }
  return best === undefined ? { detail: "no sets", nothing: true } : { detail: `best ${withUnit(best, unit)}` };
}

// ---- A keep goal's weeks ----

export type WeekMark = "held" | "slipped" | "none";

/**
 * Each week of a keep goal's window so far, Monday to Sunday, oldest first: held
 * or slipped by the week's latest value, and not recorded without one, which is
 * never a slip. The window runs from the day the goal started to its end date.
 */
export function keepWeeks(state: State, goal: Goal, today: string): { start: string; mark: WeekMark }[] {
  if (goal.kind !== "keep" || goal.reads.from === "personalRecord") return [];
  const r = goal.reads;
  const last = goal.endDate !== undefined && goal.endDate < today ? goal.endDate : today;
  const all = readings(state, goal, last);
  const weeks: { start: string; mark: WeekMark }[] = [];
  for (let start = weekStart(goal.started); start <= last; start = addDays(start, 7)) {
    const latest = all.filter((x) => x.on >= start && x.on <= addDays(start, 6)).at(-1);
    weeks.push({ start, mark: latest === undefined ? "none" : meets(r, latest.value) ? "held" : "slipped" });
  }
  return weeks;
}

/** How many weekly marks Season shows. */
export const KEEP_WEEKS_SHOWN = 8;

const WEEK_WORDS: Record<WeekMark, string> = { held: "held", slipped: "slipped", none: "not recorded" };

/** The weekly marks in words, for screen readers: "Weeks so far: week of Nov 9 held, …". */
export function keepWeeksLabel(weeks: { start: string; mark: WeekMark }[]): string {
  return `Weeks so far: ${weeks.map((w) => `week of ${dayMonthShort(w.start)} ${WEEK_WORDS[w.mark]}`).join(", ")}`;
}

function keep(state: State, goal: Goal, today: string): GoalStatus {
  const r = goal.reads as Exclude<GoalReading, { from: "personalRecord" }>;
  const unit = goalUnit(r, state.exercises);
  const noun = r.from === "bodyWeight" ? "weigh-in" : "value";
  // Once the window is over, the whole of it is judged: kept when every recorded week held.
  if (goal.endDate !== undefined && goal.endDate < today) {
    const weeks = keepWeeks(state, goal, today);
    const recorded = weeks.filter((w) => w.mark !== "none");
    const detail = `${recorded.length} of ${weeks.length} week${weeks.length === 1 ? "" : "s"} recorded`;
    if (recorded.length === 0) return { state: "notKnown", detail, tone: "faint" };
    return recorded.some((w) => w.mark === "slipped") ? { state: "notKept", detail, tone: "honey" } : { state: "kept", detail, tone: "pine" };
  }
  const all = readings(state, goal, today);
  // The latest value from the 14 days ending today. Older than that is not known, never slipped.
  const latest = all.filter((x) => x.on > addDays(today, -14)).at(-1);
  if (!latest) {
    const last = all.at(-1);
    return { state: "notKnown", detail: last ? `last ${noun} ${dayMonthShort(last.on)}` : undefined, tone: "faint" };
  }
  const holding = meets(r, latest.value);
  return { state: holding ? "holding" : "slipped", on: latest.on, detail: withUnit(latest.value, unit), estimated: latest.estimated, tone: holding ? "pine" : "honey" };
}

export function goalStatus(state: State, goal: Goal, today: string): GoalStatus {
  if (goal.kind === "keep") return keep(state, goal, today);
  const found = reach(state, goal, today);
  if (found.on) return { state: "reached", on: found.on, tone: "pine" };
  // Past its end date it says so, in ink: it can still be reached.
  if (goal.endDate !== undefined && goal.endDate < today) return { state: "notReachedBy", on: goal.endDate, detail: found.detail, tone: "ink" };
  return { state: "notYet", detail: found.detail, tone: found.nothing ? "faint" : "ink" };
}

const STATE_WORDS: Record<GoalState, string> = {
  reached: "Reached",
  notYet: "Not yet",
  notReachedBy: "Not reached by",
  holding: "Holding",
  slipped: "Slipped",
  kept: "Kept",
  notKept: "Not kept",
  notKnown: "Not known",
};

/** Compact: "Not yet · best 205 lb", "Reached Nov 7", "Holding · 172.4 lb", "Kept · 5 of 6 weeks recorded", "Not known". */
export function goalStatusShort(s: GoalStatus): string {
  const word = `${STATE_WORDS[s.state]}${s.estimated ? " ≈" : ""}`;
  if (s.state === "reached" || s.state === "notReachedBy") return `${word} ${s.on ? dayMonthShort(s.on) : ""}${s.detail ? ` · ${s.detail}` : ""}`;
  // A window still running with nothing recent says only "Not known"; when the last value was is beside it.
  if (s.state === "notKnown" && !s.detail?.includes("recorded")) return word;
  return s.detail ? `${word} · ${s.detail}` : word;
}

/** The date of the evidence, beside the status: "on Nov 28" for the value it reads. Never how long. */
export function goalStatusWhen(s: GoalStatus): string | undefined {
  if (s.state === "notKnown") return s.detail?.includes("recorded") ? undefined : s.detail;
  if ((s.state === "holding" || s.state === "slipped") && s.on) return `on ${dayMonthShort(s.on)}`;
  return undefined;
}

/** In full, for screen readers and the goal sheet. */
export function goalStatusText(s: GoalStatus): string {
  const when = goalStatusWhen(s);
  return when ? `${goalStatusShort(s)}, ${when}` : goalStatusShort(s);
}

/** "Reach goal · by Jan 31", "Keep goal · until Mar 31", or the kind alone without an end date. */
export function goalKindLabel(goal: Pick<Goal, "kind" | "endDate">): string {
  const kind = goal.kind === "reach" ? "Reach goal" : "Keep goal";
  return goal.endDate ? `${kind} · ${goal.kind === "reach" ? "by" : "until"} ${dayMonthShort(goal.endDate)}` : kind;
}

function thresholdText(t: Threshold, unit: string): string {
  if (t.direction === "between") return `between ${t.value.toLocaleString()} and ${withUnit(t.high ?? t.value, unit)}`;
  return `${t.direction === "atMost" ? "at most" : "at least"} ${withUnit(t.value, unit)}`;
}

/** What a goal reads, in words: "Deadlift: 1 rep or more at 250 lb or more", "Body weight between 168 and 174 lb", "The values you record, at most 58 bpm". */
export function readingText(reading: GoalReading, exercises: Exercise[]): string {
  if (reading.from === "goalValues") return `The values you record, ${thresholdText(reading, reading.unit)}`;
  if (reading.from === "bodyWeight") return `Body weight ${thresholdText(reading, MEASUREMENTS.weight.unit)}`;
  const ex = exercises.find((x) => x.id === reading.exerciseId);
  const reps = `${reading.reps} rep${reading.reps === 1 ? "" : "s"} or more`;
  const load = ex?.loadConvention === "bodyweight" ? (reading.load === 0 ? "at bodyweight or more" : `with ${reading.load} ${ex.unit} added or more`) : `at ${reading.load} ${ex?.unit ?? "lb"} or more`;
  return `${ex?.name ?? "An exercise"}: ${reps} ${load}`;
}

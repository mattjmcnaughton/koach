// Prototype domain model, using the language in CONTEXT.md. Browser-local and
// in-memory only; these shapes test the language, they are not a schema.

export type Activity = "strength" | "ride" | "run" | "walk" | "ruck" | "other";

export const ACTIVITIES: { id: Activity; label: string }[] = [
  { id: "strength", label: "Strength" },
  { id: "ride", label: "Ride" },
  { id: "run", label: "Run" },
  { id: "walk", label: "Walk" },
  { id: "ruck", label: "Ruck" },
  { id: "other", label: "Other" },
];

export function activityLabel(activity: Activity): string {
  return ACTIVITIES.find((a) => a.id === activity)?.label ?? activity;
}

export type LoadUnit = "lb" | "kg";

// ---- Training: exercises and set targets ----

/** How an exercise's load is stated. Belongs to the exercise, not to each set. */
export type LoadConvention = "total" | "perHand" | "bodyweight";

export const LOAD_CONVENTIONS: { id: LoadConvention; label: string; hint: string }[] = [
  { id: "total", label: "Total weight", hint: "A barbell or machine: the whole load." },
  { id: "perHand", label: "Per hand", hint: "Dumbbells or kettlebells: the load in each hand." },
  { id: "bodyweight", label: "Bodyweight + added", hint: "Load is what you add, such as a belt or vest." },
];

/** What a set of the exercise is measured in: counted reps, a held time, or a distance covered. Belongs to the exercise. */
export type MeasuredBy = "reps" | "time" | "distance";

export const MEASURED_BY: { id: MeasuredBy; label: string; hint: string }[] = [
  { id: "reps", label: "Reps", hint: "Counted repetitions, such as a squat." },
  { id: "time", label: "Time", hint: "Seconds held or worked, such as a plank." },
  { id: "distance", label: "Distance", hint: "Metres covered, such as a carry." },
];

/** A named, reusable movement. Renaming keeps its history: everything refers to the ID. */
export interface Exercise {
  id: string;
  name: string;
  measuredBy: MeasuredBy;
  loadConvention: LoadConvention;
  unit: LoadUnit;
}

export type RepTarget = { kind: "exact"; reps: number } | { kind: "range"; min: number; max: number } | { kind: "amrap" };

/** Absolute, or a percentage of the estimated one-rep max (reps exercises only). */
export type LoadTarget = { kind: "absolute"; value: number } | { kind: "percent"; value: number };

export type SetType = "warmup" | "working";

/**
 * One intended set. "3 × 5 at 135 lb" is shorthand for three identical set
 * targets. It holds reps, a duration or a distance, by the exercise's measuredBy.
 */
export interface SetTarget {
  type: SetType;
  reps?: RepTarget;
  /** Time exercises: seconds. */
  durationSec?: number;
  /** Distance exercises: metres. */
  distanceM?: number;
  load?: LoadTarget;
  /** Rest after this set, in seconds. */
  restSec?: number;
}

export interface ExerciseTarget {
  exerciseId: string;
  sets: SetTarget[];
  /** Exercises sharing a letter are a superset, performed alternately. */
  superset?: string;
  /** A rule the person chose, such as "add 5 lb when every working set hits its reps". */
  progression?: string;
}

// ---- Plans ----

/** Workout targets: intended work, never evidence that it happened. */
export type Work =
  | { kind: "strength"; exercises: ExerciseTarget[] }
  | { kind: "cardio"; durationMin?: number; distanceMi?: number; intent?: string };

export interface WorkoutTemplate {
  id: string;
  name: string;
  activity: Activity;
  work: Work;
}

export type OutcomeKind = "done" | "partial" | "skipped" | "replaced";

export const OUTCOME_LABELS: Record<OutcomeKind, string> = {
  done: "Done",
  partial: "Partly done",
  skipped: "Skipped",
  replaced: "Replaced",
};

export interface Outcome {
  kind: OutcomeKind;
  /** Why a plan item was skipped. */
  reason?: string;
  /** The entry that fulfilled the plan item, or happened instead of it. */
  entryId?: string;
}

/** Planned rest is an intention to recover: it takes an outcome like any plan item, and never shares its date with a planned workout. */
export type PlanKind = "workout" | "rest";

export interface PlanItem {
  id: string;
  date: string;
  seasonId: string;
  kind: PlanKind;
  title: string;
  /** Planned workouts only. */
  activity?: Activity;
  work?: Work;
  /** Set when a program created this planned workout. */
  programId?: string;
  programWeek?: number;
  outcome?: Outcome;
}

// ---- Programs ----

export interface ProgramSlot {
  week: number;
  /** 0 is Monday. */
  weekday: number;
  templateId: string;
}

/** A reusable sequence of workout templates by week and day. */
export interface Program {
  id: string;
  name: string;
  description: string;
  weeks: number;
  slots: ProgramSlot[];
  /** Programs usually arrive as an agent suggestion. */
  origin: "agent" | "you";
}

// ---- The log ----

export type Source = "you" | "agent" | "device";

export const SOURCE_LABELS: Record<Source, string> = {
  you: "You",
  agent: "Agent",
  device: "Phone",
};

/** One set actually performed. Missing values are unknown, not zero. */
export interface RecordedSet {
  type: SetType;
  /** One of reps, durationSec or distanceM, by the exercise's measuredBy. */
  reps?: number;
  durationSec?: number;
  distanceM?: number;
  load?: number;
  /** Optional effort for this set (RPE), 1–10. */
  effort?: number;
}

export interface RecordedExercise {
  exerciseId: string;
  sets: RecordedSet[];
}

export type RatingName = "energy" | "mood" | "soreness" | "stress" | "sleepQuality";

export const RATINGS: { id: RatingName; label: string; low: string; high: string }[] = [
  { id: "energy", label: "Energy", low: "Drained", high: "Energised" },
  { id: "mood", label: "Mood", low: "Low", high: "Great" },
  { id: "soreness", label: "Soreness", low: "None", high: "Very sore" },
  { id: "stress", label: "Stress", low: "Calm", high: "Stressed" },
  { id: "sleepQuality", label: "Sleep quality", low: "Poor", high: "Great" },
];

export type MeasurementName = "steps" | "weight" | "sleep";

export const MEASUREMENTS: Record<MeasurementName, { label: string; unit: string }> = {
  steps: { label: "Steps", unit: "steps" },
  weight: { label: "Body weight", unit: "lb" },
  sleep: { label: "Sleep", unit: "h" },
};

// ---- Food ----

/** A category on a portion that habits can count. */
export type FoodLabel = "vegetable" | "fruit" | "wholeGrain" | "legume" | "ultraProcessed";

export const FOOD_LABELS: { id: FoodLabel; label: string }[] = [
  { id: "vegetable", label: "Vegetable" },
  { id: "fruit", label: "Fruit" },
  { id: "wholeGrain", label: "Whole grain" },
  { id: "legume", label: "Legume" },
  { id: "ultraProcessed", label: "Ultra-processed" },
];

export interface Nutrition {
  calories?: number;
  protein?: number;
  carbs?: number;
  fat?: number;
}

export type Nutrient = keyof Nutrition;

export const NUTRIENTS: { id: Nutrient; label: string; unit: string }[] = [
  { id: "calories", label: "kcal", unit: "kcal" },
  { id: "protein", label: "Protein", unit: "g" },
  { id: "carbs", label: "Carbs", unit: "g" },
  { id: "fat", label: "Fat", unit: "g" },
];

/** One food within a meal. Usually filled in by the agent; always editable. */
export interface Portion extends Nutrition {
  food: string;
  /** In words, such as "about 150 g" or "1 cup". */
  amount: string;
  labels: FoodLabel[];
  /** True while its nutrition is the agent's estimate rather than the person's. */
  estimated?: boolean;
}

/** A meal the person eats repeatedly: the agent's visible, editable memory of their eating. */
export interface UsualMeal {
  id: string;
  name: string;
  /** Words that identify it when the person describes a meal, e.g. "usual breakfast". */
  aliases: string[];
  portions: Portion[];
}

interface EntryBase {
  id: string;
  date: string;
  time?: string;
  source: Source;
  /** Which agent recorded it, when the source is an agent: the built-in agent or an external one. */
  agent?: string;
  /** Field names whose values are estimates, e.g. ["calories"]. */
  estimates?: string[];
  note?: string;
}

export type Entry = EntryBase &
  (
    | {
        kind: "training";
        name: string;
        activity: Activity;
        durationMin?: number;
        distanceMi?: number;
        exercises: RecordedExercise[];
        /** Optional effort for the whole session, 1–10. */
        effort?: number;
      }
    | ({
        kind: "meal";
        description: string;
        /** When there are portions, nutrition adds up from them; otherwise these fields hold totals. */
        portions: Portion[];
        /** The usual meal the agent recognized, if any. */
        usualMealId?: string;
      } & Nutrition)
    | { kind: "drink"; what: string; volumeMl?: number; calories?: number }
    | { kind: "measurement"; name: MeasurementName; value: number }
    | { kind: "reflection"; ratings: Partial<Record<RatingName, number>> }
  );

/** An entry as a form or an agent supplies it, before it has an ID. */
export type EntryInput = Entry extends infer E ? (E extends Entry ? Omit<E, "id"> : never) : never;

export type EntryKind = Entry["kind"];

export const ENTRY_KINDS: { id: EntryKind; label: string }[] = [
  { id: "drink", label: "Drink" },
  { id: "meal", label: "Meal" },
  { id: "training", label: "Training" },
  { id: "reflection", label: "Reflection" },
  { id: "measurement", label: "Measurement" },
];

export function entryTitle(e: Entry): string {
  switch (e.kind) {
    case "training":
      return e.name;
    case "meal":
      return e.description;
    case "drink":
      return e.what;
    case "measurement":
      return MEASUREMENTS[e.name].label;
    case "reflection":
      return "Reflection";
  }
}

// ---- Seasons, goals, systems and habits ----

export type Period = "day" | "week";

/**
 * What a habit counts or sums. Presets keep the prototype honest and
 * readable; matching is by entry kind plus a filter.
 */
export type Matcher =
  | { type: "training"; activity?: Activity }
  | { type: "reflections" }
  | { type: "meals" }
  | { type: "calories" }
  | { type: "protein" }
  /** Portions carrying a food label, from meals broken into portions. */
  | { type: "foodLabel"; label: FoodLabel }
  /** Steps or sleep. Body weight is read by goals, never summed by a habit. */
  | { type: "measurement"; name: Exclude<MeasurementName, "weight"> };

export type Measure =
  | { kind: "checkin" }
  | { kind: "count"; matcher: Matcher }
  | { kind: "amount"; matcher: Matcher };

/** Which side of a habit target counts as on track. */
export type TargetDirection = "atLeast" | "atMost" | "about";

export const DIRECTIONS: { id: TargetDirection; label: string }[] = [
  { id: "atLeast", label: "At least" },
  { id: "atMost", label: "At most" },
  { id: "about", label: "About" },
];

export interface TargetChange {
  from: string;
  value: number | undefined;
  /** Defaults to "atLeast". */
  direction?: TargetDirection;
  /** "about" only: how far either side still counts as on track. */
  tolerance?: number;
}

export interface Habit {
  id: string;
  title: string;
  /** When, where or after what it happens, such as "after my morning coffee". */
  cue?: string;
  period: Period;
  measure: Measure;
  /** Habit target history; each period is judged against the one that applied then. */
  targets: TargetChange[];
  /** The first date it no longer applies, once removed by hand. Earlier days and weeks keep it. */
  ended?: string;
}

/** How the person pursues a goal: a named, repeatable process that holds the habits that run it. */
export interface System {
  id: string;
  title: string;
  /** When and where it runs, such as "Mon and Thu at 7, before work". */
  whenWhere?: string;
  habits: Habit[];
  /** A progression rule for this season's work in the system, in the person's words. */
  progression?: string;
  /** The first date it, and its habits, no longer apply, once removed by hand. */
  ended?: string;
}

/** A reach goal is met once; a keep goal holds its number within the threshold over a window. Fixed once the goal is added. */
export type GoalKind = "reach" | "keep";

/** Which side of a goal's threshold meets it. "between" includes both ends and is for keep goals. */
export type ThresholdDirection = "atMost" | "atLeast" | "between";

/**
 * The one number a goal reads, and the threshold it is compared with. Fixed once
 * the goal is added. Thresholds are in the unit shown: the exercise's own unit,
 * lb for body weight, and the unit the person named for goal values.
 */
export type GoalReading =
  /** Reach only: the heaviest load in a working set with at least `reps`. For a bodyweight-plus-added exercise the load is the added load, so a first pull-up is 1 rep at 0. */
  | { from: "personalRecord"; exerciseId: string; reps: number; load: number }
  /** A day's latest body weight. */
  | { from: "bodyWeight"; direction: ThresholdDirection; value: number; high?: number }
  /** A number the person records for the goal, in a unit they name, such as a 5 km time in minutes. */
  | { from: "goalValues"; unit: string; direction: ThresholdDirection; value: number; high?: number };

/** A dated number recorded for a goal that reads goal values. A date holds at most one per goal. */
export interface GoalValue {
  on: string;
  value: number;
  source: Source;
  /** Which agent recorded it, at the person's request. */
  agent?: string;
}

/** A quantifiable result the person wants from a season. Its status is always worked out, never set. */
export interface Goal {
  id: string;
  title: string;
  /** Who the person is becoming, such as "someone who trains". */
  identity?: string;
  kind: GoalKind;
  /** Reach: the date to reach it by; it can still be reached after. Keep: the end of its window; open-ended without one. */
  endDate?: string;
  reads: GoalReading;
  /** Empty unless the goal reads goal values. */
  values: GoalValue[];
  /** The goal counts what is recorded from this date on. */
  started: string;
  /** At least one: adding a goal asks for its first system in the same step. */
  systems: System[];
  /** The first date it, and everything under it, no longer applies, once removed by hand. */
  ended?: string;
}

/** Whether a goal, system or habit still applies on a date: it applies until the date it ended. */
export function appliesOn(item: { ended?: string }, date: string): boolean {
  return item.ended === undefined || date < item.ended;
}

/** A progression rule for an activity type. It outlives seasons. */
export interface ActivityRule {
  activity: Activity;
  text: string;
}

export interface Season {
  id: string;
  name: string;
  start: string;
  end?: string;
  goals: Goal[];
}

export interface CheckIn {
  habitId: string;
  /** The period's first date: the day, or the week's Monday. */
  periodStart: string;
  answer: boolean;
  source: Source;
}

// ---- The person ----

export type ActivityLevel = "sedentary" | "light" | "moderate" | "active" | "very";

export const ACTIVITY_LEVELS: { id: ActivityLevel; label: string; factor: number }[] = [
  { id: "sedentary", label: "Sedentary", factor: 1.2 },
  { id: "light", label: "Lightly active", factor: 1.375 },
  { id: "moderate", label: "Moderately active", factor: 1.55 },
  { id: "active", label: "Active", factor: 1.725 },
  { id: "very", label: "Very active", factor: 1.9 },
];

export interface Profile {
  birthDate: string;
  sex: "male" | "female";
  heightIn: number;
  activityLevel: ActivityLevel;
  /** Daily calorie adjustment for the person's aim, e.g. -500 for fat loss. */
  calorieAdjustment: number;
  /** Where the weather comes from. */
  homeLocation: string;
}

// ---- Offers ----

/** The parts of a planned workout a write may revise. */
export type PlanRevision = Partial<Pick<PlanItem, "date" | "title" | "work">>;

/**
 * One write, with the plain-language line that says what it changes. The same
 * writes serve an agent's offer and the person's own confirmed change; both
 * apply whole or not at all, checked against the data at that moment.
 */
export type Write = { line: string } & (
  | { op: "add"; plan: PlanItem }
  | { op: "revise"; planId: string; after: PlanRevision }
  | { op: "remove"; planId: string }
  | { op: "setTarget"; habitId: string; value: number }
  /** An entry, new or updated; with a plan, it fulfils that plan item as done. */
  | { op: "saveEntry"; entryId: string; entry: EntryInput; planId?: string }
  | { op: "goalValue"; goalId: string; value: GoalValue }
  | { op: "setOffDay"; date: string }
  /** The person's own change only: every day from this date is an off day until they unpause. */
  | { op: "pause"; start: string }
  /** Sample data only: a season, goals, systems or habits an offer created before today. */
  | { op: "setUp" }
);

/**
 * The writes an agent drafted in one turn, waiting for the person's yes. It
 * sits in the conversation under the reply that explains it. Only the person
 * applies it; nothing with a recorded outcome is ever part of one.
 */
export interface Offer {
  id: string;
  title: string;
  writes: Write[];
  /** What it touches, such as "6 workouts · 1 habit target". */
  count: string;
  /** "failed": applying was refused, so nothing changed. An offer applies at most once. */
  status: "open" | "applied" | "notNow" | "failed";
  appliedOn?: string;
  /** The line that was refused, and why. */
  failure?: { line: string; why: string };
  /** Which agent made it. */
  agent?: string;
}

/** How far the person lets agents write. Set in You; no agent can change it. */
export type AgentMode = "readOnly" | "askFirst" | "applyDirectly";

export const AGENT_MODES: { id: AgentMode; label: string; line: string }[] = [
  { id: "readOnly", label: "Read only", line: "Agents read and answer. They record and change nothing." },
  { id: "askFirst", label: "Ask first", line: "Every change waits for your yes, even what you ask to record." },
  { id: "applyDirectly", label: "Apply directly", line: "What you ask to record is recorded at once. Anything else waits for your yes." },
];

export function agentModeLabel(mode: AgentMode): string {
  return AGENT_MODES.find((m) => m.id === mode)?.label ?? mode;
}

// ---- The conversation with the agent ----

/**
 * What the agent can do, mirroring the capabilities the API and MCP server will
 * offer: read, record (as the agent, on the person's behalf), ask, and offer.
 */
export type AgentTool = "read_log" | "read_plans" | "read_season" | "read_profile" | "read_weather" | "record_entry" | "record_goal_value" | "ask_clarifying_question" | "offer_changes";

export type ReadTool = Extract<AgentTool, `read_${string}`>;

/** One use of a tool by the agent, shown inline in the conversation. */
export type ToolCall =
  | { tool: ReadTool; summary: string; input: Record<string, string>; read: string[] }
  /** Recorded at the person's request: takes effect at once, with the agent as source. */
  | {
      tool: "record_entry";
      summary: string;
      input: Record<string, string>;
      entryId: string;
      planId?: string;
      /** Unrecorded planned rest on the entry's date: the reply offers to mark it replaced in one tap. */
      restId?: string;
    }
  | {
      tool: "ask_clarifying_question";
      key: string;
      question: string;
      options: { label: string; value: number }[];
      /** The request being clarified, and earlier answers, so the agent can carry on. */
      about: string;
      answers: Record<string, number>;
      answer?: string;
    }
  /** A goal value recorded at the person's request. */
  | { tool: "record_goal_value"; summary: string; input: Record<string, string>; goalId: string; on: string }
  /** Anything that changes plans, programs or targets, anything the agent originates, and every write in Ask first: applied only by the person. */
  | { tool: "offer_changes"; offerId: string; input: Record<string, string> };

/** One message in the conversation: the person's words, or the agent's reply and the tools it used. */
export interface Turn {
  id: string;
  date: string;
  time: string;
  from: "you" | "agent";
  text?: string;
  tools?: ToolCall[];
  /** The agent spoke first, on its own initiative: a suggestion starts its own turn. */
  unprompted?: boolean;
  /** The person attached a photo. It is used for the estimate and not kept. */
  photo?: boolean;
  /** Agent turns: an external agent, such as Claude through the MCP server. The built-in agent when absent. */
  agent?: string;
}

/** The name the built-in agent records under. An external agent records under its own name, such as Claude. */
export const BUILT_IN_AGENT = "Koach";

/** "Claude" for an external agent; "the built-in agent" otherwise. */
export function agentLabel(agent: string | undefined): string {
  return agent && agent !== BUILT_IN_AGENT ? agent : "the built-in agent";
}

/**
 * A key an external agent uses to reach Koach's API and MCP server. The secret
 * is shown once, when it's created, and never kept in a form that can be shown again.
 */
export interface ApiKey {
  id: string;
  name: string;
  created: string;
}

/** A span of off days from a start date until the person ends it. */
export interface Pause {
  start: string;
  /** The last paused date; open while absent. */
  end?: string;
  /** The unrecorded plan items starting it removed, so ending it can offer them back. */
  removed: PlanItem[];
}

export interface State {
  profile: Profile;
  seasons: Season[];
  currentSeasonId: string | null;
  templates: WorkoutTemplate[];
  plans: PlanItem[];
  /** Dates set aside from the season: day habits aren't judged and nothing is planned. */
  offDays: string[];
  /** Every day in a pause is an off day. */
  pauses: Pause[];
  entries: Entry[];
  /** Soft-deleted entries: kept, but out of the log, progress and what agents read. */
  deletedEntries: Entry[];
  checkIns: CheckIn[];
  programs: Program[];
  /** Agents' offers, shown at their turns in the conversation. */
  offers: Offer[];
  agentMode: AgentMode;
  usualMeals: UsualMeal[];
  exercises: Exercise[];
  progressionRules: ActivityRule[];
  conversation: Turn[];
  apiKeys: ApiKey[];
}

export function pauseOn(state: Pick<State, "pauses">, date: string): Pause | undefined {
  return state.pauses.find((p) => date >= p.start && (p.end === undefined || date <= p.end));
}

/** The pause still open, if any. */
export function openPause(state: Pick<State, "pauses">): Pause | undefined {
  return state.pauses.find((p) => p.end === undefined);
}

/** On or after the start of the pause still open: nothing can be planned there until the person unpauses. */
export function inOpenPause(state: Pick<State, "pauses">, date: string): boolean {
  const pause = openPause(state);
  return pause !== undefined && date >= pause.start;
}

/** An off day on its own, or a day in a pause. */
export function isOffDay(state: Pick<State, "offDays" | "pauses">, date: string): boolean {
  return state.offDays.includes(date) || pauseOn(state, date) !== undefined;
}

export function restOn(plans: PlanItem[], date: string): PlanItem | undefined {
  return plans.find((p) => p.date === date && p.kind === "rest");
}

let counter = 0;
/** New IDs carry an "n" so they can never collide with the sample data's IDs. */
export function uid(prefix: string): string {
  counter += 1;
  return `${prefix}-n${counter.toString(36)}`;
}

// ---- Dates (local calendar dates as YYYY-MM-DD) ----

function pad(n: number): string {
  return n.toString().padStart(2, "0");
}

export function toISO(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function fromISO(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function todayISO(): string {
  return toISO(new Date());
}

export function addDays(iso: string, days: number): string {
  const d = fromISO(iso);
  d.setDate(d.getDate() + days);
  return toISO(d);
}

/** Monday of the week containing the date. */
export function weekStart(iso: string): string {
  const offset = (fromISO(iso).getDay() + 6) % 7;
  return addDays(iso, -offset);
}

export function periodStart(period: Period, date: string): string {
  return period === "day" ? date : weekStart(date);
}

export function weekdayName(iso: string): string {
  return fromISO(iso).toLocaleDateString(undefined, { weekday: "long" });
}

export function shortDate(iso: string): string {
  return fromISO(iso).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

export function dayMonth(iso: string): string {
  return fromISO(iso).toLocaleDateString(undefined, { day: "numeric", month: "long" });
}

/** "26 Nov": the date of a goal's evidence. */
export function dayMonthShort(iso: string): string {
  return fromISO(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function daysBetween(a: string, b: string): number {
  return Math.round((fromISO(b).getTime() - fromISO(a).getTime()) / 86_400_000);
}

export function formatReps(r: RepTarget): string {
  return r.kind === "exact" ? String(r.reps) : r.kind === "range" ? `${r.min}–${r.max}` : "AMRAP";
}

export function exerciseName(exercises: Exercise[], id: string): string {
  return exercises.find((e) => e.id === id)?.name ?? "Unknown exercise";
}

/** A set target's reps, seconds or metres, by the exercise's measuredBy: "5", "8–12", "45 s", "40 m". */
export function targetAmount(s: SetTarget, ex: Exercise | undefined): string {
  switch (ex?.measuredBy ?? "reps") {
    case "time":
      return s.durationSec !== undefined ? `${s.durationSec} s` : "—";
    case "distance":
      return s.distanceM !== undefined ? `${s.distanceM} m` : "—";
    case "reps":
      return s.reps ? formatReps(s.reps) : "—";
  }
}

/** A recorded set's reps, seconds or metres, or undefined when unknown. */
export function recordedAmount(s: RecordedSet, ex: Exercise | undefined): number | undefined {
  const by = ex?.measuredBy ?? "reps";
  return by === "time" ? s.durationSec : by === "distance" ? s.distanceM : s.reps;
}

export function summarizeWork(work: Work, exercises: Exercise[]): string {
  if (work.kind === "strength") {
    return work.exercises
      .map((e) => {
        const ex = exercises.find((x) => x.id === e.exerciseId);
        const working = e.sets.filter((s) => s.type === "working");
        const amounts = [...new Set(working.map((s) => targetAmount(s, ex)))];
        return `${exerciseName(exercises, e.exerciseId)} ${working.length}×${amounts.length === 1 ? amounts[0] : amounts.join("/")}`;
      })
      .join(" · ");
  }
  const parts: string[] = [];
  if (work.durationMin !== undefined) parts.push(`${work.durationMin} min`);
  if (work.distanceMi !== undefined) parts.push(`${work.distanceMi} mi`);
  if (work.intent) parts.push(work.intent);
  return parts.join(" · ") || "No targets";
}

// ---- Sample data, relative to today ----

const t = (from: string, value: number | undefined): TargetChange[] => [{ from, value }];

export function sampleState(): State {
  const today = todayISO();
  const mon = weekStart(today);
  const lastMon = addDays(mon, -7);
  const yesterday = addDays(today, -1);
  const seasonStart = addDays(mon, -42);
  const autumnId = "season-autumn";

  const summer: Season = {
    id: "season-summer",
    name: "Summer reset",
    start: addDays(mon, -98),
    end: addDays(mon, -43),
    goals: [
      {
        id: "goal-s1",
        title: "Walk 10 miles in a day",
        kind: "reach",
        reads: { from: "goalValues", unit: "mi", direction: "atLeast", value: 10 },
        values: [{ on: addDays(mon, -84), value: 10.4, source: "you" }],
        started: addDays(mon, -98),
        systems: [
          {
            id: "sys-s1",
            title: "A daily walk",
            whenWhere: "After lunch, the park loop",
            habits: [{ id: "pr-s1", title: "Walk after lunch", period: "day", measure: { kind: "checkin" }, targets: t(addDays(mon, -98), undefined) }],
          },
        ],
      },
    ],
  };

  // Each goal reads one number against a threshold. Together they show: not yet (a personal
  // record, with an end date), reached (goal values), holding after two slipped weeks (body
  // weight, with an end date), not known (goal values, none recorded), and kept (goal values,
  // its window over).
  const autumn: Season = {
    id: autumnId,
    name: "Autumn base",
    start: seasonStart,
    goals: [
      {
        id: "goal-strength",
        title: "Deadlift 250 lb",
        identity: "someone strong",
        kind: "reach",
        endDate: addDays(seasonStart, 111),
        // The best working set since the season started is 205 lb, so it reads "Not yet · best 205 lb".
        reads: { from: "personalRecord", exerciseId: "ex-deadlift", reps: 1, load: 250 },
        values: [],
        started: seasonStart,
        systems: [
          {
            id: "sys-lift",
            title: "Lift twice a week",
            whenWhere: "Mon and Thu at 7, before work",
            progression: "Keep squat and deadlift moving first; hold bench if a set falls short twice.",
            habits: [
              { id: "pr-strength", title: "Strength sessions", period: "week", measure: { kind: "count", matcher: { type: "training", activity: "strength" } }, targets: t(seasonStart, 2) },
            ],
          },
        ],
      },
      {
        id: "goal-ride",
        title: "Ride a 60-mile day",
        identity: "someone who rides whatever the season",
        kind: "reach",
        // The longest ride of each month, in miles. Reached three Saturdays ago, on the first value of 60 or more.
        // Reaching it ends nothing: the system and its habit carry on.
        reads: { from: "goalValues", unit: "mi", direction: "atLeast", value: 60 },
        values: [
          { on: addDays(mon, -37), value: 48, source: "you" },
          { on: addDays(mon, -16), value: 61, source: "you" },
        ],
        started: seasonStart,
        systems: [
          {
            id: "sys-ride",
            title: "An easy ride and a long one",
            whenWhere: "Tue after work, long ride Saturday morning",
            habits: [
              { id: "pr-rides", title: "Ride 3 times a week", period: "week", measure: { kind: "count", matcher: { type: "training", activity: "ride" } }, targets: t(seasonStart, 3) },
            ],
          },
        ],
      },
      {
        id: "goal-weight",
        title: "Body weight between 168 and 174 lb",
        identity: "someone who eats to train",
        kind: "keep",
        // Its window runs to the end date. The first weigh-ins were above the range, so two weeks slipped before it held.
        endDate: addDays(seasonStart, 170),
        reads: { from: "bodyWeight", direction: "between", value: 168, high: 174 },
        values: [],
        started: seasonStart,
        systems: [
          {
            id: "sys-eating",
            title: "Weekday eating",
            whenWhere: "Cook on Sunday, pack lunch the night before",
            habits: [
              {
                id: "pr-veg",
                title: "Three portions of vegetables a day",
                cue: "With lunch and dinner",
                period: "day",
                measure: { kind: "amount", matcher: { type: "foodLabel", label: "vegetable" } },
                targets: t(seasonStart, 3),
              },
              {
                id: "pr-upf",
                title: "Go easy on ultra-processed food",
                period: "day",
                measure: { kind: "amount", matcher: { type: "foodLabel", label: "ultraProcessed" } },
                targets: [{ from: seasonStart, value: 1, direction: "atMost" }],
              },
              { id: "pr-protein", title: "Protein at every meal", period: "day", measure: { kind: "checkin" }, targets: t(seasonStart, undefined) },
            ],
          },
          {
            id: "sys-numbers",
            title: "Eat to my numbers",
            whenWhere: "Tell Koach each meal as I eat it",
            habits: [
              { id: "pr-protein-g", title: "130 g of protein a day", period: "day", measure: { kind: "amount", matcher: { type: "protein" } }, targets: t(seasonStart, 130) },
              {
                id: "pr-calories",
                title: "Eat to my calorie target",
                period: "day",
                measure: { kind: "amount", matcher: { type: "calories" } },
                // "About": going a little under or over both count as on track.
                targets: [
                  { from: seasonStart, value: 2400, direction: "about", tolerance: 150 },
                  { from: addDays(seasonStart, 21), value: 2200, direction: "about", tolerance: 150 },
                ],
              },
            ],
          },
        ],
      },
      {
        id: "goal-recover",
        title: "Resting heart rate at most 58 bpm",
        kind: "keep",
        // No value recorded yet, so it reads "Not known", never slipped.
        reads: { from: "goalValues", unit: "bpm", direction: "atMost", value: 58 },
        values: [],
        started: seasonStart,
        systems: [
          {
            id: "sys-sleep",
            title: "Protect sleep",
            whenWhere: "In bed by 10:30, alarm at 6:15",
            habits: [
              { id: "pr-sleep", title: "Sleep 7+ hours", period: "day", measure: { kind: "amount", matcher: { type: "measurement", name: "sleep" } }, targets: t(seasonStart, 7) },
              {
                id: "pr-reflect",
                title: "Morning reflection",
                cue: "After my morning coffee",
                period: "day",
                measure: { kind: "count", matcher: { type: "reflections" } },
                targets: t(seasonStart, 1),
              },
            ],
          },
          {
            id: "sys-move",
            title: "Move through the day",
            whenWhere: "A walk after lunch, stairs at work",
            habits: [
              { id: "pr-steps", title: "8,000 steps a day", cue: "After lunch", period: "day", measure: { kind: "amount", matcher: { type: "measurement", name: "steps" } }, targets: t(seasonStart, 8000) },
            ],
          },
        ],
      },
      {
        id: "goal-evenings",
        title: "Evening screen time under an hour",
        identity: "someone who winds down on purpose",
        kind: "keep",
        // Its six-week window ended last Sunday. Five weeks have a value and all held, so it reads "Kept · 5 of 6 weeks recorded".
        endDate: addDays(mon, -1),
        reads: { from: "goalValues", unit: "min", direction: "atMost", value: 60 },
        values: [55, 50, undefined, 58, 45, 52].flatMap((value, week) => (value === undefined ? [] : [{ on: addDays(seasonStart, week * 7 + 6), value, source: "you" as const }])),
        started: seasonStart,
        systems: [
          {
            id: "sys-winddown",
            title: "Evening wind-down",
            whenWhere: "From 9:30, phone charging in the hall",
            habits: [{ id: "pr-screens", title: "Screens off by 10 pm", cue: "When the dishwasher goes on", period: "day", measure: { kind: "checkin" }, targets: t(seasonStart, undefined) }],
          },
        ],
      },
    ],
  };

  const exercises: Exercise[] = [
    { id: "ex-squat", name: "Back squat", measuredBy: "reps", loadConvention: "total", unit: "lb" },
    { id: "ex-bench", name: "Bench press", measuredBy: "reps", loadConvention: "total", unit: "lb" },
    { id: "ex-row", name: "Dumbbell row", measuredBy: "reps", loadConvention: "perHand", unit: "lb" },
    { id: "ex-facepull", name: "Face pull", measuredBy: "reps", loadConvention: "total", unit: "lb" },
    { id: "ex-deadlift", name: "Deadlift", measuredBy: "reps", loadConvention: "total", unit: "lb" },
    { id: "ex-ohp", name: "Overhead press", measuredBy: "reps", loadConvention: "total", unit: "lb" },
    { id: "ex-chinup", name: "Chin-up", measuredBy: "reps", loadConvention: "bodyweight", unit: "lb" },
    { id: "ex-bss", name: "Bulgarian split squat", measuredBy: "reps", loadConvention: "perHand", unit: "lb" },
    { id: "ex-rdl", name: "Romanian deadlift", measuredBy: "reps", loadConvention: "total", unit: "lb" },
    // Measured by time or distance rather than reps.
    { id: "ex-plank", name: "Plank", measuredBy: "time", loadConvention: "bodyweight", unit: "lb" },
    { id: "ex-sideplank", name: "Side plank", measuredBy: "time", loadConvention: "bodyweight", unit: "lb" },
    { id: "ex-farmer", name: "Farmer's carry", measuredBy: "distance", loadConvention: "perHand", unit: "kg" },
    { id: "ex-suitcase", name: "Suitcase carry", measuredBy: "distance", loadConvention: "total", unit: "kg" },
  ];
  const sets = (n: number, set: SetTarget): SetTarget[] => Array.from({ length: n }, () => ({ ...set }));
  const exact = (reps: number): RepTarget => ({ kind: "exact", reps });
  const lb = (value: number): LoadTarget => ({ kind: "absolute", value });
  const strengthA: WorkoutTemplate = {
    id: "tpl-a",
    name: "Strength A",
    activity: "strength",
    work: {
      kind: "strength",
      exercises: [
        {
          exerciseId: "ex-squat",
          sets: [
            { type: "warmup", reps: exact(5), load: lb(45), restSec: 60 },
            { type: "warmup", reps: exact(3), load: lb(95), restSec: 90 },
            ...sets(3, { type: "working", reps: exact(5), load: lb(135), restSec: 180 }),
          ],
          progression: "Add 5 lb when every working set hits 5 reps",
        },
        {
          exerciseId: "ex-bench",
          sets: [...sets(2, { type: "working", reps: exact(5), load: lb(115), restSec: 180 }), { type: "working", reps: { kind: "amrap" }, load: lb(115), restSec: 180 }],
        },
        { exerciseId: "ex-row", superset: "A", sets: sets(3, { type: "working", reps: { kind: "range", min: 8, max: 12 }, load: lb(40) }) },
        { exerciseId: "ex-facepull", superset: "A", sets: sets(3, { type: "working", reps: { kind: "range", min: 12, max: 15 }, load: lb(30), restSec: 60 }) },
      ],
    },
  };
  const strengthB: WorkoutTemplate = {
    id: "tpl-b",
    name: "Strength B",
    activity: "strength",
    work: {
      kind: "strength",
      exercises: [
        {
          exerciseId: "ex-deadlift",
          sets: [
            { type: "warmup", reps: exact(5), load: { kind: "percent", value: 50 }, restSec: 90 },
            ...sets(3, { type: "working", reps: exact(5), load: { kind: "percent", value: 80 }, restSec: 180 }),
          ],
        },
        { exerciseId: "ex-ohp", sets: sets(3, { type: "working", reps: exact(5), load: lb(75), restSec: 120 }) },
        { exerciseId: "ex-chinup", sets: sets(3, { type: "working", reps: { kind: "amrap" }, restSec: 120 }) },
        // Held for time at bodyweight, and carried for distance with a load in each hand.
        { exerciseId: "ex-plank", sets: sets(3, { type: "working", durationSec: 45, restSec: 60 }) },
        { exerciseId: "ex-farmer", sets: sets(2, { type: "working", distanceM: 40, load: { kind: "absolute", value: 32 }, restSec: 90 }) },
      ],
    },
  };
  const easyRide: WorkoutTemplate = { id: "tpl-ride", name: "Easy ride", activity: "ride", work: { kind: "cardio", durationMin: 45, intent: "Conversational pace" } };
  const longRide: WorkoutTemplate = { id: "tpl-long", name: "Long ride", activity: "ride", work: { kind: "cardio", durationMin: 90, distanceMi: 25 } };

  const workout = (id: string, date: string, tpl: WorkoutTemplate, outcome?: Outcome): PlanItem => ({
    id,
    date,
    seasonId: autumnId,
    kind: "workout",
    title: tpl.name,
    activity: tpl.activity,
    work: structuredClone(tpl.work),
    outcome,
  });
  const plan = (id: string, date: string, kind: PlanKind, title: string, outcome?: Outcome): PlanItem => ({ id, date, seasonId: autumnId, kind, title, outcome });

  const oats: UsualMeal = {
    id: "um-oats",
    name: "Weekday oats",
    aliases: ["oats", "usual breakfast", "porridge"],
    portions: [
      { food: "Rolled oats", amount: "½ cup dry", calories: 150, protein: 5, carbs: 27, fat: 3, labels: ["wholeGrain"] },
      { food: "Greek yoghurt", amount: "170 g", calories: 100, protein: 17, carbs: 6, fat: 0, labels: [] },
      { food: "Mixed berries", amount: "½ cup", calories: 40, protein: 1, carbs: 10, fat: 0, labels: ["fruit"] },
      { food: "Honey", amount: "1 tsp", calories: 20, protein: 0, carbs: 6, fat: 0, labels: [] },
    ],
  };
  // Saved from the agent's estimate, so its values keep ≈ until the person edits them.
  const bowl: UsualMeal = {
    id: "um-bowl",
    name: "Burrito bowl",
    aliases: ["burrito bowl", "chipotle"],
    portions: [
      { food: "Grilled chicken", amount: "about 4 oz", calories: 180, protein: 32, carbs: 0, fat: 7, labels: [], estimated: true },
      { food: "Brown rice", amount: "about 1 cup", calories: 215, protein: 5, carbs: 45, fat: 2, labels: ["wholeGrain"], estimated: true },
      { food: "Black beans", amount: "½ cup", calories: 115, protein: 8, carbs: 20, fat: 0, labels: ["legume"], estimated: true },
      { food: "Fajita vegetables", amount: "½ cup", calories: 20, protein: 1, carbs: 5, fat: 0, labels: ["vegetable"], estimated: true },
      { food: "Tomato salsa", amount: "¼ cup", calories: 20, protein: 1, carbs: 4, fat: 0, labels: ["vegetable"], estimated: true },
      // The person corrected the cheese, so it's their number.
      { food: "Cheese", amount: "¼ cup", calories: 110, protein: 6, carbs: 1, fat: 9, labels: [] },
    ],
  };

  const entries: Entry[] = [
    // Two weeks ago: deadlifts that anchor Strength B's percentage targets.
    {
      id: "e-0",
      kind: "training",
      date: addDays(lastMon, -4),
      // Imported from an old spreadsheet by an external agent.
      source: "agent",
      agent: "Claude",
      name: "Strength B",
      activity: "strength",
      durationMin: 55,
      exercises: [
        {
          exerciseId: "ex-deadlift",
          sets: [
            { type: "warmup", reps: 5, load: 135 },
            { type: "working", reps: 5, load: 205, effort: 7 },
            { type: "working", reps: 5, load: 205, effort: 8 },
            { type: "working", reps: 5, load: 205, effort: 9 },
          ],
        },
        { exerciseId: "ex-ohp", sets: [{ type: "working", reps: 5, load: 75 }, { type: "working", reps: 5, load: 75 }, { type: "working", reps: 5, load: 75 }] },
        // Chin-ups at bodyweight: zero added load, recorded explicitly.
        { exerciseId: "ex-chinup", sets: [{ type: "working", reps: 7, load: 0 }, { type: "working", reps: 6, load: 0 }, { type: "working", reps: 5, load: 0 }] },
        // Planks are held for time; the last set with a 10 lb plate.
        {
          exerciseId: "ex-plank",
          sets: [
            { type: "working", durationSec: 45, load: 0 },
            { type: "working", durationSec: 50, load: 0 },
            { type: "working", durationSec: 30, load: 10 },
          ],
        },
        // Carries are measured by distance, at 32 kg in each hand.
        { exerciseId: "ex-farmer", sets: [{ type: "working", distanceM: 40, load: 32 }, { type: "working", distanceM: 40, load: 32 }] },
      ],
    },
    // Last week
    {
      id: "e-1",
      kind: "training",
      date: lastMon,
      source: "you",
      name: "Strength A",
      activity: "strength",
      durationMin: 50,
      effort: 7,
      note: "Short on time; cut the last row set.",
      exercises: [
        {
          exerciseId: "ex-squat",
          sets: [
            { type: "warmup", reps: 5, load: 45 },
            { type: "working", reps: 5, load: 135 },
            { type: "working", reps: 5, load: 135 },
            { type: "working", reps: 5, load: 135, effort: 8 },
          ],
        },
        { exerciseId: "ex-bench", sets: [{ type: "working", reps: 5, load: 115 }, { type: "working", reps: 5, load: 115 }, { type: "working", reps: 4, load: 115, effort: 10 }] },
        { exerciseId: "ex-row", sets: [{ type: "working", reps: 10, load: 40 }, { type: "working", reps: 9, load: 40 }] },
      ],
    },
    {
      id: "e-refl",
      kind: "reflection",
      date: lastMon,
      time: "20:40",
      source: "agent",
      agent: "Koach",
      ratings: { soreness: 4, energy: 2 },
      note: "Knees a bit sore after squats, and bench felt awful. Missed the last rep again.",
    },
    { id: "e-2", kind: "training", date: addDays(lastMon, 1), source: "you", name: "Easy ride", activity: "ride", exercises: [] },
    { id: "e-5", kind: "training", date: addDays(lastMon, 5), source: "you", name: "Trail run", activity: "run", durationMin: 35, distanceMi: 3.8, exercises: [], note: "Rain all morning, so ran instead." },
    // The 60-mile day behind the ride goal's value. Koach doesn't read a session's distance yet, so the person recorded the value.
    { id: "e-60", kind: "training", date: addDays(mon, -16), source: "you", name: "Island loop", activity: "ride", durationMin: 265, distanceMi: 61, exercises: [], effort: 8, note: "First 60-miler. Nothing left on the last climb." },
    // Yesterday
    { id: "e-10", kind: "measurement", date: yesterday, time: "07:00", source: "you", name: "sleep", value: 7.4 },
    // A meal can simply hold totals.
    { id: "e-12", kind: "meal", date: yesterday, time: "12:30", source: "you", description: "Chicken salad from the café", portions: [], calories: 550, protein: 40 },
    // Dinner out: a meal and a drink, recorded as two entries.
    {
      id: "e-14",
      kind: "meal",
      date: yesterday,
      time: "20:00",
      source: "agent",
      agent: "Koach",
      description: "Salmon, rice and greens",
      note: "Dinner out.",
      portions: [
        { food: "Roast salmon", amount: "about 150 g", calories: 310, protein: 33, carbs: 0, fat: 19, labels: [], estimated: true },
        { food: "White rice", amount: "about 1 cup", calories: 205, protein: 4, carbs: 45, fat: 0, labels: [], estimated: true },
        { food: "Sautéed greens", amount: "about 1 cup", calories: 80, protein: 3, carbs: 7, fat: 5, labels: ["vegetable"], estimated: true },
        { food: "Bread roll with butter", amount: "1 roll", calories: 180, protein: 4, carbs: 24, fat: 7, labels: ["ultraProcessed"], estimated: true },
        { food: "Chocolate mousse", amount: "small pot", calories: 220, protein: 4, carbs: 22, fat: 13, labels: ["ultraProcessed"], estimated: true },
      ],
    },
    { id: "e-16", kind: "drink", date: yesterday, time: "20:00", source: "agent", agent: "Koach", what: "Kombucha", volumeMl: 330, calories: 50, estimates: ["calories"] },
    { id: "e-17", kind: "measurement", date: yesterday, time: "22:30", source: "you", name: "steps", value: 9240 },
    // Today
    { id: "e-20", kind: "measurement", date: today, time: "06:45", source: "you", name: "sleep", value: 6.3 },
    { id: "e-21", kind: "reflection", date: today, time: "07:00", source: "you", ratings: { energy: 3, mood: 4, soreness: 2, stress: 3, sleepQuality: 2 }, note: "Woke up twice. Legs feel fine." },
    { id: "e-22", kind: "measurement", date: today, time: "07:05", source: "you", name: "weight", value: 172.4 },
    {
      id: "e-24",
      kind: "meal",
      date: today,
      time: "08:00",
      source: "agent",
      agent: "Koach",
      description: "Usual oats",
      usualMealId: "um-oats",
      portions: structuredClone(oats.portions),
    },
    {
      id: "e-26",
      kind: "meal",
      date: today,
      time: "10:45",
      source: "you",
      description: "Granola bar",
      portions: [{ food: "Granola bar", amount: "1 bar", calories: 190, protein: 3, carbs: 29, fat: 7, labels: ["ultraProcessed"] }],
    },
    // Steps are a day's total: entering them again updates this entry rather than adding another.
    { id: "e-25", kind: "measurement", date: today, time: "12:30", source: "you", name: "steps", value: 4100 },
    // No calories recorded, so today's calorie total is incomplete: known sum plus a trailing "+".
    { id: "e-27", kind: "drink", date: today, time: "14:15", source: "you", what: "Iced oat latte", volumeMl: 350 },
  ];
  // Earlier weigh-ins: a gentle downward trend.
  [175.2, 174.6, 173.9, 173.1].forEach((value, i) =>
    entries.push({ id: `e-w${i}`, kind: "measurement", date: addDays(today, -7 * (4 - i)), time: "07:05", source: "you", name: "weight", value }),
  );

  // A 12-week strength program, started three weeks ago: this is week 4.
  const programStart = addDays(mon, -21);
  const autumnStrength: Program = {
    id: "prog-strength",
    name: "Autumn strength",
    description: "Two full-body sessions a week for 12 weeks, with a lighter week 8.",
    weeks: 12,
    origin: "agent",
    slots: Array.from({ length: 12 }, (_, i) => [
      { week: i + 1, weekday: 0, templateId: strengthA.id },
      { week: i + 1, weekday: 3, templateId: strengthB.id },
    ]).flat(),
  };
  const rideBase: Program = {
    id: "prog-ride",
    name: "Ride base",
    description: "Six weeks of easy aerobic riding: one easy ride midweek and a long ride at the weekend.",
    weeks: 6,
    origin: "agent",
    slots: Array.from({ length: 6 }, (_, i) => [
      { week: i + 1, weekday: 1, templateId: easyRide.id },
      { week: i + 1, weekday: 5, templateId: longRide.id },
    ]).flat(),
  };
  const programPlans: PlanItem[] = autumnStrength.slots.map((slot) => {
    const tpl = slot.templateId === strengthA.id ? strengthA : strengthB;
    return {
      ...workout(`p-w${slot.week}-${slot.weekday}`, addDays(programStart, (slot.week - 1) * 7 + slot.weekday), tpl),
      programId: autumnStrength.id,
      programWeek: slot.week,
    };
  });
  const programPlan = (week: number, weekday: number) => programPlans.find((p) => p.programWeek === week && p.date === addDays(programStart, (week - 1) * 7 + weekday)) as PlanItem;
  programPlan(2, 3).outcome = { kind: "done", entryId: "e-0" };
  programPlan(3, 0).outcome = { kind: "partial", entryId: "e-1" };
  programPlan(3, 3).outcome = { kind: "skipped", reason: "Slept badly; took it easy." };
  // The program's first weeks, marked done without details, and that fortnight's rides, so the week habits have a record to show.
  const earlier: [string, number, WorkoutTemplate][] = [
    ["e-s1", 0, strengthA],
    ["e-s2", 3, strengthB],
    ["e-s3", 7, strengthA],
    ["e-r1", 8, easyRide],
    ["e-r2", 12, longRide],
    ["e-r3", 13, easyRide],
  ];
  for (const [id, offset, tpl] of earlier) entries.push({ id, kind: "training", date: addDays(programStart, offset), source: "you", name: tpl.name, activity: tpl.activity, exercises: [] });
  programPlan(1, 0).outcome = { kind: "done", entryId: "e-s1" };
  programPlan(1, 3).outcome = { kind: "done", entryId: "e-s2" };
  programPlan(2, 0).outcome = { kind: "done", entryId: "e-s3" };
  // Week 8 is the program's lighter week.
  const deload = (work: Work): Work =>
    work.kind !== "strength"
      ? work
      : {
          ...work,
          exercises: work.exercises.map((x) => ({
            ...x,
            sets: x.sets.map((st) =>
              st.load?.kind === "absolute" ? { ...st, load: { kind: "absolute" as const, value: Math.round((st.load.value * 0.8) / 5) * 5 } } : st.load?.kind === "percent" ? { ...st, load: { kind: "percent" as const, value: Math.round(st.load.value * 0.8) } } : st,
            ),
          })),
        };
  for (const p of [programPlan(8, 0), programPlan(8, 3)]) p.work = deload(p.work as Work);

  const plans: PlanItem[] = [
    ...programPlans,
    workout("p-2", addDays(lastMon, 1), easyRide, { kind: "done", entryId: "e-2" }),
    workout("p-6", addDays(lastMon, 5), longRide, { kind: "replaced", entryId: "e-5" }),
    workout("p-11", addDays(mon, 1), easyRide),
    workout("p-13", addDays(mon, 5), longRide),
    // Planned rest never shares its date with a planned workout.
    plan("p-r1", addDays(lastMon, 2), "rest", "Rest day", { kind: "done" }),
    plan("p-r2", addDays(lastMon, 6), "rest", "Rest day", { kind: "done" }),
    plan("p-r3", addDays(mon, 2), "rest", "Rest day"),
    plan("p-r4", addDays(mon, 6), "rest", "Rest day"),
  ];
  // Last Friday was set aside: nothing planned, day habits not judged.
  const offDays = [addDays(lastMon, 4)];
  // And one day in the last week, so each habit's recent record shows an off day. Nothing is planned on an off day.
  const recentOff = [3, 4, 2].map((n) => addDays(today, -n)).find((d) => !offDays.includes(d) && !plans.some((p) => p.date === d && (p.outcome || p.programId)));
  if (recentOff) {
    offDays.push(recentOff);
    for (let i = plans.length - 1; i >= 0; i--) if (plans[i].date === recentOff) plans.splice(i, 1);
  }

  // The last week in the log, so each habit's recent record is honest: some days reached, some recorded, some not recorded.
  const stirFry: Portion[] = [
    { food: "Chicken thigh", amount: "about 150 g", calories: 280, protein: 38, carbs: 0, fat: 14, labels: [] },
    { food: "Peppers and onion", amount: "1 cup", calories: 50, protein: 2, carbs: 11, fat: 0, labels: ["vegetable"] },
    { food: "Broccoli", amount: "1 cup", calories: 55, protein: 4, carbs: 11, fat: 1, labels: ["vegetable"] },
    { food: "Brown rice", amount: "1 cup", calories: 215, protein: 5, carbs: 45, fat: 2, labels: ["wholeGrain"] },
  ];
  const snack: Portion[] = [
    { food: "Greek yoghurt", amount: "250 g", calories: 150, protein: 25, carbs: 9, fat: 0, labels: [] },
    { food: "Walnuts", amount: "a handful", calories: 200, protein: 4, carbs: 4, fat: 20, labels: [] },
    { food: "Banana and apple", amount: "1 of each", calories: 180, protein: 2, carbs: 46, fat: 0, labels: ["fruit"] },
  ];
  const meals = {
    oats: { time: "07:45", description: "Usual oats", usualMealId: oats.id, portions: oats.portions },
    bowl: { time: "12:40", description: "Burrito bowl", usualMealId: bowl.id, portions: bowl.portions },
    snack: { time: "16:00", description: "Yoghurt, walnuts and fruit", usualMealId: undefined, portions: snack },
    stirFry: { time: "19:10", description: "Chicken stir-fry", usualMealId: undefined, portions: stirFry },
  };
  const checkIns: CheckIn[] = [
    { habitId: "pr-protein", periodStart: yesterday, answer: true, source: "you" },
    { habitId: "pr-protein", periodStart: addDays(today, -2), answer: false, source: "you" },
    { habitId: "pr-screens", periodStart: yesterday, answer: true, source: "you" },
  ];
  const lastWeek: { ago: number; sleep?: number; steps?: number; ate: (keyof typeof meals)[]; reflected?: boolean; screens?: boolean; protein?: boolean }[] = [
    { ago: 6, sleep: 7.6, steps: 8600, ate: ["oats", "bowl", "snack", "stirFry"], reflected: true, screens: true, protein: true },
    { ago: 5, sleep: 6.8, steps: 5200, ate: ["oats", "bowl"], screens: false, protein: true },
    { ago: 4, sleep: 7.2, steps: 10400, ate: ["oats", "stirFry"], reflected: true, screens: true },
    { ago: 3, sleep: 7.1, steps: 7900, ate: ["bowl"], reflected: true },
    { ago: 2, steps: 8300, ate: ["oats", "bowl", "stirFry"], screens: true },
  ];
  for (const day of lastWeek) {
    const date = addDays(today, -day.ago);
    // Nothing is asked for on an off day.
    if (offDays.includes(date)) continue;
    const id = (what: string) => `e-d${day.ago}-${what}`;
    if (day.sleep !== undefined) entries.push({ id: id("sleep"), kind: "measurement", date, time: "06:50", source: "you", name: "sleep", value: day.sleep });
    if (day.reflected) entries.push({ id: id("refl"), kind: "reflection", date, time: "07:10", source: "you", ratings: { energy: 4, mood: 4 } });
    for (const m of day.ate) entries.push({ id: id(m), kind: "meal", date, time: meals[m].time, source: "you", description: meals[m].description, usualMealId: meals[m].usualMealId, portions: structuredClone(meals[m].portions) });
    if (day.steps !== undefined) entries.push({ id: id("steps"), kind: "measurement", date, time: "22:00", source: "device", name: "steps", value: day.steps });
    if (day.screens !== undefined) checkIns.push({ habitId: "pr-screens", periodStart: date, answer: day.screens, source: "you" });
    if (day.protein !== undefined) checkIns.push({ habitId: "pr-protein", periodStart: date, answer: day.protein, source: "you" });
  }

  // Give today a workout whatever weekday it is, unless rest is planned.
  if (!plans.some((p) => p.date === today && (p.kind === "workout" || p.kind === "rest"))) {
    plans.push(workout("p-today", today, easyRide));
  }

  // ---- Offers: what agents drafted for the person's yes, each at its turn in the conversation ----

  const withSets = (work: Work | undefined, exerciseId: string, change: (sets: SetTarget[]) => SetTarget[]): Work | undefined =>
    work?.kind !== "strength" ? work : { ...work, exercises: work.exercises.map((x) => (x.exerciseId === exerciseId ? { ...x, sets: change(x.sets) } : x)) };

  // After last Monday's Strength A the agent followed the rule on the squat and offered the next load. Applied that day,
  // so this Monday's workout already carries it.
  const squatNext = programPlan(4, 0);
  const squatWork = withSets(squatNext.work, "ex-squat", (ss) => ss.map((st) => (st.type === "working" ? { ...st, load: lb(140) } : st)));
  squatNext.work = squatWork;
  const squatOffer: Offer = {
    id: "o-squat",
    title: "Back squat at 140 lb",
    status: "applied",
    appliedOn: lastMon,
    count: "1 workout",
    writes: [{ op: "revise", planId: squatNext.id, after: { work: squatWork }, line: `${squatNext.title} on ${shortDate(squatNext.date)}: back squat 3 × 5 at 140 lb, up from 135 lb` }],
  };

  // Still open from that evening: six workouts, one line each. Applying it after one of them gains an outcome is refused whole.
  const benchWeeks = [4, 5, 6, 7, 8, 9].filter((w) => !programPlan(w, 0).outcome);
  const benchOffer: Offer = {
    id: "o-bench",
    title: "Rebuild bench press with lighter, higher-rep sets",
    status: "open",
    count: `${benchWeeks.length} workouts`,
    writes: benchWeeks.map((w) => {
      const plan = programPlan(w, 0);
      const load = w === 8 ? 85 : 105;
      return {
        op: "revise" as const,
        planId: plan.id,
        after: { work: withSets(plan.work, "ex-bench", () => sets(3, { type: "working", reps: { kind: "range", min: 6, max: 8 }, load: lb(load), restSec: 150 })) },
        line: `${plan.title} on ${shortDate(plan.date)}, week ${w}: bench press 3 × 6–8 at ${load} lb`,
      };
    }),
  };

  // Asked for on the morning of last Thursday's Strength B, then declined: the person skipped the session instead.
  const lighter = programPlan(3, 3);
  const lighterOffer: Offer = {
    id: "o-lighter",
    title: "Lighter deadlifts today",
    status: "notNow",
    count: "1 workout",
    writes: [
      {
        op: "revise",
        planId: lighter.id,
        after: { work: withSets(lighter.work, "ex-deadlift", (ss) => ss.map((st) => (st.type === "working" ? { ...st, load: { kind: "percent" as const, value: 70 } } : st))) },
        line: `${lighter.title} on ${shortDate(lighter.date)}: deadlift 3 × 5 at 70% instead of 80%`,
      },
    ],
  };

  // This morning's suggestion: one write, so one card with Yes and Not now.
  const calorieOffer: Offer = {
    id: "o-calories",
    title: "Ease the calorie target",
    status: "open",
    count: "1 habit target",
    writes: [{ op: "setTarget", habitId: "pr-calories", value: 2150, line: "Eat to my calorie target: about 2,150 kcal a day from today, instead of 2,200" }],
  };

  // Claude set the season up through the MCP server; the person applied it in Koach.
  const setupOffer: Offer = {
    id: "o-setup",
    title: "Set up Autumn base",
    status: "applied",
    appliedOn: addDays(seasonStart, -1),
    agent: "Claude",
    count: "1 season · 5 goals · 7 systems · 11 habits",
    writes: [
      { op: "setUp", line: `Start the season Autumn base on ${shortDate(seasonStart)}` },
      { op: "setUp", line: "Add 5 goals, each with its first system" },
      { op: "setUp", line: "Add a second system to two of them" },
      { op: "setUp", line: "Add 11 habits across the systems" },
    ],
  };
  const offers: Offer[] = [setupOffer, squatOffer, benchOffer, lighterOffer, calorieOffer];

  // The conversation those offers sit in: each under the reply that explains it.
  const conversation: Turn[] = [
    // Claude, an external agent, working through Koach's MCP server with an API key: its turns carry its name.
    {
      id: "t-c1",
      date: addDays(seasonStart, -1),
      time: "19:20",
      from: "agent",
      agent: "Claude",
      tools: [
        { tool: "read_profile", summary: "your profile", input: {}, read: ["Moderately active", "Aim: about 500 kcal a day below maintenance", "Agent mode: Apply directly"] },
        { tool: "read_season", summary: "your seasons", input: { seasons: "all" }, read: ["Summer reset ended " + shortDate(summer.end as string)] },
        { tool: "offer_changes", offerId: setupOffer.id, input: { goals: "5", systems: "7", habits: "11" } },
      ],
      text: "Here's Autumn base from what we talked about: five goals, a system for each (two for body weight and two for resting heart rate), and eleven habits.",
    },
    {
      id: "t-c2",
      date: addDays(lastMon, -4),
      time: "21:15",
      from: "agent",
      agent: "Claude",
      tools: [
        { tool: "read_plans", summary: `Autumn strength, week 2`, input: { program: "Autumn strength", week: "2" }, read: [`Strength B on ${shortDate(addDays(lastMon, -4))} (not recorded)`] },
        {
          tool: "record_entry",
          summary: "Training · Strength B · 5 exercises",
          input: { kind: "training", from: "your spreadsheet", fulfils: "Strength B (week 2)" },
          entryId: "e-0",
          planId: "p-w2-3",
        },
      ],
      text: "Imported today's Strength B from your spreadsheet: deadlift 3 × 5 at 205 lb, overhead press 3 × 5 at 75 lb, chin-ups at bodyweight, three planks and two 40 m farmer's carries at 32 kg. It fulfils week 2's Strength B.",
    },
    // A suggestion nobody asked for starts its own turn: the agent follows the most specific progression rule and names it.
    {
      id: "t-s1",
      date: lastMon,
      time: "18:10",
      from: "agent",
      unprompted: true,
      tools: [
        { tool: "read_log", summary: "today's Strength A", input: { entry: "Strength A", date: shortDate(lastMon) }, read: ["Back squat: 5, 5, 5 reps at 135 lb, effort 8 on the last set"] },
        { tool: "read_season", summary: "progression rules", input: { activity: "strength" }, read: ["Your rule on Back squat in Strength A: “Add 5 lb when every working set hits 5 reps”"] },
        { tool: "offer_changes", offerId: squatOffer.id, input: { rule: "Back squat in Strength A", writes: "1 revised workout" } },
      ],
      text: "Every working set of back squat hit 5 reps at 135 lb today. Following your rule on Back squat in Strength A, “Add 5 lb when every working set hits 5 reps”, I'd go to 140 lb next Monday.",
    },
    {
      id: "t-1",
      date: lastMon,
      time: "20:40",
      from: "you",
      text: "Log a reflection: knees a bit sore after squats, and bench felt awful. Missed the last rep again.",
    },
    {
      id: "t-2",
      date: lastMon,
      time: "20:41",
      from: "agent",
      tools: [
        { tool: "record_entry", summary: "Reflection · soreness 4, energy 2", input: { kind: "reflection", soreness: "4", energy: "2", note: "your words" }, entryId: "e-refl" },
        {
          tool: "read_log",
          summary: "bench press, last 3 weeks",
          input: { exercise: "Bench press", from: shortDate(addDays(lastMon, -14)), to: shortDate(lastMon) },
          read: [`Strength A, ${shortDate(lastMon)}: bench 5, 5, 4 reps at 115 lb, effort 10 on the last set`, "Your reflection just now: “missed the last rep again”"],
        },
        {
          tool: "read_plans",
          summary: `Autumn strength, weeks 4–9`,
          input: { program: "Autumn strength", weeks: "4–9" },
          read: ["Strength A every Monday: bench 2 × 5 and an AMRAP set at 115 lb", "Week 8 is a lighter week"],
        },
        { tool: "offer_changes", offerId: benchOffer.id, input: { writes: `${benchWeeks.length} revised workouts` } },
      ],
      text: "Recorded. Tell me if your knees are still sore by Thursday.\n\nBench is stuck: the last set has now fallen short twice, this time at effort 10. Lighter sets with more reps usually get it moving again, so here are the next six Mondays reworked.",
    },
    { id: "t-l1", date: lighter.date, time: "07:35", from: "you", text: "Slept badly. Can today's lifting be lighter?" },
    {
      id: "t-l2",
      date: lighter.date,
      time: "07:35",
      from: "agent",
      tools: [
        { tool: "read_plans", summary: "today's plans", input: { date: shortDate(lighter.date) }, read: [`${lighter.title} (not recorded): deadlift 3 × 5 at 80%`] },
        { tool: "offer_changes", offerId: lighterOffer.id, input: { writes: "1 revised workout" } },
      ],
      text: "Strength B has deadlifts at 80% today. Dropping them to 70% keeps the session without asking much of you. Skipping it is a normal choice too.",
    },
    {
      id: "t-3",
      date: yesterday,
      time: "21:30",
      from: "you",
      text: "Dinner out: salmon, rice and greens, a bread roll, chocolate mousse, and a kombucha",
    },
    {
      id: "t-4",
      date: yesterday,
      time: "21:30",
      from: "agent",
      tools: [
        {
          tool: "ask_clarifying_question",
          key: "rice",
          question: "About a cup of rice, or more?",
          options: [
            { label: "About a cup", value: 1 },
            { label: "About 1½ cups", value: 1.5 },
            { label: "2 cups or more", value: 2 },
          ],
          about: "Dinner out: salmon, rice and greens, a bread roll, chocolate mousse, and a kombucha",
          answers: {},
          answer: "About a cup",
        },
      ],
    },
    { id: "t-5", date: yesterday, time: "21:31", from: "you", text: "About a cup" },
    {
      id: "t-6",
      date: yesterday,
      time: "21:31",
      from: "agent",
      tools: [
        { tool: "record_entry", summary: "Meal · Salmon, rice and greens · ≈ 995 kcal", input: { kind: "meal", portions: "5", rice: "about 1 cup" }, entryId: "e-14" },
        { tool: "record_entry", summary: "Drink · Kombucha · ≈ 50 kcal", input: { kind: "drink", volume: "330 ml" }, entryId: "e-16" },
      ],
      text: "Recorded as two entries: the meal and the kombucha. Estimates are marked ≈; change any of them.",
    },
    {
      id: "t-7",
      date: today,
      time: "07:10",
      from: "agent",
      unprompted: true,
      tools: [
        { tool: "read_log", summary: "body weight, last 4 weeks", input: { measurement: "weight", weeks: "4" }, read: [175.2, 174.6, 173.9, 173.1, 172.4].map((w, i) => `${shortDate(addDays(today, -7 * (4 - i)))}: ${w} lb`) },
        { tool: "read_profile", summary: "activity level and aim", input: {}, read: ["Moderately active", "Aim: about 500 kcal a day below maintenance (about 1 lb a week)"] },
        { tool: "read_season", summary: "“Eat to my calorie target”", input: { habit: "Eat to my calorie target" }, read: ["About 2,200 kcal a day, ± 150"] },
        { tool: "offer_changes", offerId: calorieOffer.id, input: { writes: "1 habit target" } },
      ],
      text: "Your weigh-ins are down 2.8 lb in four weeks, a little faster than the pound a week your aim implies. Easing the target slightly should protect your training.",
    },
    { id: "t-8", date: today, time: "08:05", from: "you", text: "usual oats" },
    {
      id: "t-9",
      date: today,
      time: "08:05",
      from: "agent",
      tools: [{ tool: "record_entry", summary: "Meal · Usual oats · 310 kcal", input: { kind: "meal", "usual meal": "Weekday oats" }, entryId: "e-24" }],
      text: "Recorded your usual Weekday oats, with your own portions.",
    },
  ];

  return {
    conversation,
    profile: { birthDate: "1990-04-12", sex: "male", heightIn: 70, activityLevel: "moderate", calorieAdjustment: -500, homeLocation: "Seattle, WA" },
    seasons: [summer, autumn],
    currentSeasonId: autumnId,
    templates: [strengthA, strengthB, easyRide, longRide],
    plans,
    offDays,
    pauses: [],
    entries,
    deletedEntries: [],
    checkIns,
    programs: [autumnStrength, rideBase],
    offers,
    agentMode: "applyDirectly",
    usualMeals: [oats, bowl],
    exercises,
    // The key Claude uses to reach Koach. Its secret was shown once, when it was created.
    apiKeys: [{ id: "key-claude", name: "Claude", created: addDays(seasonStart, -2) }],
    progressionRules: [
      { activity: "strength", text: "Add 5 lb to lower-body lifts and 2.5 lb to upper-body lifts when every working set hits its reps. Repeat the load otherwise." },
      { activity: "ride", text: "Add 10 minutes to the long ride every other week, up to 2 hours." },
    ],
  };
}

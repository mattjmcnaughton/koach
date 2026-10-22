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

/** A named, reusable movement. Renaming keeps its history: everything refers to the ID. */
export interface Exercise {
  id: string;
  name: string;
  loadConvention: LoadConvention;
  unit: LoadUnit;
}

export type RepTarget = { kind: "exact"; reps: number } | { kind: "range"; min: number; max: number } | { kind: "amrap" };

/** Absolute, or a percentage of the estimated one-rep max. */
export type LoadTarget = { kind: "absolute"; value: number } | { kind: "percent"; value: number };

export type SetType = "warmup" | "working";

/** One intended set. "3 × 5 at 135 lb" is shorthand for three identical set targets. */
export interface SetTarget {
  type: SetType;
  reps: RepTarget;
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
export type PlanKind = "workout" | "meal" | "moment" | "rest";

export interface PlanItem {
  id: string;
  date: string;
  seasonId: string;
  kind: PlanKind;
  title: string;
  /** Planned moments: tags the resulting moment carries, such as "friends". */
  tags?: string[];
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
  reps?: number;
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

/** A category on a portion that practices can count. */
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
  /** Which agent recorded it, when the source is an agent: Koach's own or a connected one. */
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
    | { kind: "moment"; name: string; tags: string[]; durationMin?: number }
  );

export type EntryKind = Entry["kind"];

export const ENTRY_KINDS: { id: EntryKind; label: string }[] = [
  { id: "drink", label: "Drink" },
  { id: "meal", label: "Meal" },
  { id: "training", label: "Training" },
  { id: "moment", label: "Moment" },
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
    case "moment":
      return e.name;
  }
}

// ---- Seasons, goals and practices ----

export type Period = "day" | "week";

/**
 * What a practice counts or sums. Presets keep the prototype honest and
 * readable; matching is by entry kind plus a filter.
 */
export type Matcher =
  | { type: "training"; activity?: Activity }
  | { type: "moments"; tag: string }
  | { type: "reflections" }
  | { type: "meals" }
  | { type: "water" }
  | { type: "calories" }
  | { type: "protein" }
  /** Portions carrying a food label, from meals broken into portions. */
  | { type: "foodLabel"; label: FoodLabel }
  | { type: "measurement"; name: MeasurementName };

export type Measure =
  | { kind: "checkin" }
  | { kind: "count"; matcher: Matcher }
  | { kind: "amount"; matcher: Matcher };

/** Which side of a practice target counts as on track. */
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

export interface Practice {
  id: string;
  title: string;
  period: Period;
  measure: Measure;
  /** Practice target history; each period is judged against the one that applied then. */
  targets: TargetChange[];
  /** The first date it no longer applies, once removed by hand. Earlier days and weeks keep it. */
  ended?: string;
}

export interface Goal {
  id: string;
  title: string;
  practices: Practice[];
  /** A progression rule for this season's work toward the goal, in the person's words. */
  progression?: string;
  /** The first date it, and its practices, no longer apply, once removed by hand. */
  ended?: string;
}

/** Whether a goal or practice still applies on a date: it applies until the date it ended. */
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
  practiceId: string;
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

// ---- Proposals, suggestions and changes ----

/** The parts of a planned workout a proposal may revise. */
export type PlanRevision = Partial<Pick<PlanItem, "date" | "title" | "work">>;

/** One edit in a proposal, with the reason for it. Recorded plan items are never edited. */
export type ProposalEdit = { why: string } & (
  | { op: "add"; plan: PlanItem }
  | { op: "revise"; planId: string; after: PlanRevision }
  | { op: "remove"; planId: string }
  | { op: "setTarget"; practiceId: string; value: number }
  | { op: "addEntry"; entry: Entry }
  | { op: "setOffDay"; date: string }
  /** Start a pause: every day from this date is an off day until the person ends it. Ending it takes effect at once, outside any proposal. */
  | { op: "pause"; start: string }
);

/**
 * Who drafted a proposal: the agent on its own (a suggestion), the agent at the
 * person's request, or Koach from the person's "this and later weeks" edit.
 */
export type ProposalOrigin = "suggestion" | "requested" | "you";

/** A previewed set of changes that takes effect only when the person applies it. */
export interface Proposal {
  id: string;
  title: string;
  rationale: string;
  origin: ProposalOrigin;
  edits: ProposalEdit[];
  status: "open" | "applied" | "dismissed";
  /** Which agent drafted it, when an agent did. */
  agent?: string;
}

/** What applying an edit did, kept so the change can be undone. */
export type AppliedEdit =
  | { op: "add"; planId: string; summary: string }
  | { op: "revise"; planId: string; before: PlanRevision; summary: string }
  | { op: "remove"; plan: PlanItem; summary: string }
  | { op: "setTarget"; practiceId: string; before: TargetChange[]; summary: string }
  | { op: "addEntry"; entryId: string; summary: string }
  | { op: "setOffDay"; date: string; summary: string }
  | { op: "pause"; start: string; summary: string };

/** An applied proposal: the unit of change history and undo. */
export interface Change {
  id: string;
  proposalId: string;
  title: string;
  origin: ProposalOrigin;
  appliedOn: string;
  edits: AppliedEdit[];
  undoneOn?: string;
  agent?: string;
}

// ---- The conversation with the agent ----

/**
 * What the agent can do, mirroring the capabilities the API and MCP server will
 * offer: read, record (as the agent, on the person's behalf), ask, and propose.
 */
export type AgentTool = "read_log" | "read_plans" | "read_season" | "read_profile" | "read_weather" | "record_entry" | "ask_clarifying_question" | "draft_proposal";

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
      replaced?: Entry;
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
  /** Anything that changes plans, programs or targets, or that the agent originates: applied only by the person. */
  | { tool: "draft_proposal"; proposalId: string; input: Record<string, string> };

/** One message in the conversation: the person's words, or the agent's reply and the tools it used. */
export interface Turn {
  id: string;
  date: string;
  time: string;
  from: "you" | "agent";
  text?: string;
  tools?: ToolCall[];
  /** An existing proposal the agent points back to, e.g. when asked to "just do it". */
  showProposalId?: string;
  /** The agent spoke first, on its own initiative. */
  unprompted?: boolean;
  /** The person attached a photo. It is used for the estimate and not kept. */
  photo?: boolean;
  /** Agent turns: a connected agent, such as Claude through the MCP server. Koach's own when absent. */
  agent?: string;
}

/** A span of off days from a start date until the person ends it. */
export interface Pause {
  start: string;
  /** The last paused date; open while absent. */
  end?: string;
}

export interface State {
  profile: Profile;
  seasons: Season[];
  currentSeasonId: string | null;
  templates: WorkoutTemplate[];
  plans: PlanItem[];
  /** Dates set aside from the season: day practices aren't judged and nothing is planned. */
  offDays: string[];
  /** Every day in a pause is an off day. */
  pauses: Pause[];
  entries: Entry[];
  checkIns: CheckIn[];
  programs: Program[];
  proposals: Proposal[];
  changes: Change[];
  usualMeals: UsualMeal[];
  exercises: Exercise[];
  progressionRules: ActivityRule[];
  conversation: Turn[];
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

export function daysBetween(a: string, b: string): number {
  return Math.round((fromISO(b).getTime() - fromISO(a).getTime()) / 86_400_000);
}

export function formatReps(r: RepTarget): string {
  return r.kind === "exact" ? String(r.reps) : r.kind === "range" ? `${r.min}–${r.max}` : "AMRAP";
}

export function exerciseName(exercises: Exercise[], id: string): string {
  return exercises.find((e) => e.id === id)?.name ?? "Unknown exercise";
}

export function summarizeWork(work: Work, exercises: Exercise[]): string {
  if (work.kind === "strength") {
    return work.exercises
      .map((e) => {
        const working = e.sets.filter((s) => s.type === "working");
        const reps = [...new Set(working.map((s) => formatReps(s.reps)))];
        return `${exerciseName(exercises, e.exerciseId)} ${working.length}×${reps.length === 1 ? reps[0] : reps.join("/")}`;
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
        title: "Move every day",
        practices: [{ id: "pr-s1", title: "Walk after lunch", period: "day", measure: { kind: "checkin" }, targets: t(addDays(mon, -98), undefined) }],
      },
    ],
  };

  const autumn: Season = {
    id: autumnId,
    name: "Autumn base",
    start: seasonStart,
    goals: [
      {
        id: "goal-ride",
        title: "Ride consistently",
        practices: [
          { id: "pr-rides", title: "Ride 3 times a week", period: "week", measure: { kind: "count", matcher: { type: "training", activity: "ride" } }, targets: t(seasonStart, 3) },
        ],
      },
      {
        id: "goal-strength",
        title: "Get stronger",
        progression: "Keep squat and deadlift moving first; hold bench if a set falls short twice.",
        practices: [
          { id: "pr-strength", title: "Strength twice a week", period: "week", measure: { kind: "count", matcher: { type: "training", activity: "strength" } }, targets: t(seasonStart, 2) },
        ],
      },
      {
        id: "goal-fuel",
        title: "Fuel training well",
        practices: [
          {
            id: "pr-veg",
            title: "Three portions of vegetables a day",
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
      {
        id: "goal-connect",
        title: "Feel more connected",
        practices: [
          { id: "pr-friends", title: "See a friend twice a week", period: "week", measure: { kind: "count", matcher: { type: "moments", tag: "friends" } }, targets: t(seasonStart, 2) },
        ],
      },
      {
        id: "goal-recover",
        title: "Recover well",
        practices: [
          { id: "pr-sleep", title: "Sleep 7+ hours", period: "day", measure: { kind: "amount", matcher: { type: "measurement", name: "sleep" } }, targets: t(seasonStart, 7) },
          { id: "pr-reflect", title: "Morning reflection", period: "day", measure: { kind: "count", matcher: { type: "reflections" } }, targets: t(seasonStart, 1) },
          { id: "pr-steps", title: "8,000 steps a day", period: "day", measure: { kind: "amount", matcher: { type: "measurement", name: "steps" } }, targets: t(seasonStart, 8000) },
        ],
      },
    ],
  };

  const exercises: Exercise[] = [
    { id: "ex-squat", name: "Back squat", loadConvention: "total", unit: "lb" },
    { id: "ex-bench", name: "Bench press", loadConvention: "total", unit: "lb" },
    { id: "ex-row", name: "Dumbbell row", loadConvention: "perHand", unit: "lb" },
    { id: "ex-facepull", name: "Face pull", loadConvention: "total", unit: "lb" },
    { id: "ex-deadlift", name: "Deadlift", loadConvention: "total", unit: "lb" },
    { id: "ex-ohp", name: "Overhead press", loadConvention: "total", unit: "lb" },
    { id: "ex-chinup", name: "Chin-up", loadConvention: "bodyweight", unit: "lb" },
    { id: "ex-bss", name: "Bulgarian split squat", loadConvention: "perHand", unit: "lb" },
    { id: "ex-rdl", name: "Romanian deadlift", loadConvention: "total", unit: "lb" },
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
  const bowl: UsualMeal = {
    id: "um-bowl",
    name: "Burrito bowl",
    aliases: ["burrito bowl", "chipotle"],
    portions: [
      { food: "Grilled chicken", amount: "about 4 oz", calories: 180, protein: 32, carbs: 0, fat: 7, labels: [] },
      { food: "Brown rice", amount: "about 1 cup", calories: 215, protein: 5, carbs: 45, fat: 2, labels: ["wholeGrain"] },
      { food: "Black beans", amount: "½ cup", calories: 115, protein: 8, carbs: 20, fat: 0, labels: ["legume"] },
      { food: "Fajita vegetables", amount: "½ cup", calories: 20, protein: 1, carbs: 5, fat: 0, labels: ["vegetable"] },
      { food: "Tomato salsa", amount: "¼ cup", calories: 20, protein: 1, carbs: 4, fat: 0, labels: ["vegetable"] },
      { food: "Cheese", amount: "¼ cup", calories: 110, protein: 6, carbs: 1, fat: 9, labels: [] },
    ],
  };

  const entries: Entry[] = [
    // Two weeks ago: deadlifts that anchor Strength B's percentage targets.
    {
      id: "e-0",
      kind: "training",
      date: addDays(lastMon, -4),
      // Imported from an old spreadsheet by a connected agent.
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
    { id: "e-3", kind: "moment", date: addDays(lastMon, 2), source: "you", name: "Walk with Alex", tags: ["friends", "outdoors"], durationMin: 40 },
    { id: "e-4", kind: "moment", date: addDays(lastMon, 3), source: "you", name: "Phone call with Jo", tags: ["friends"], durationMin: 30 },
    { id: "e-5", kind: "training", date: addDays(lastMon, 5), source: "you", name: "Trail run", activity: "run", durationMin: 35, distanceMi: 3.8, exercises: [], note: "Rain all morning, so ran instead." },
    // Yesterday
    { id: "e-10", kind: "measurement", date: yesterday, time: "07:00", source: "you", name: "sleep", value: 7.4 },
    // A meal can simply hold totals.
    { id: "e-12", kind: "meal", date: yesterday, time: "12:30", source: "you", description: "Chicken salad from the café", portions: [], calories: 550, protein: 40 },
    // Dinner with Sam: one entry of each kind (meal, moment, drink).
    {
      id: "e-14",
      kind: "meal",
      date: yesterday,
      time: "20:00",
      source: "agent",
      agent: "Koach",
      description: "Salmon, rice and greens",
      note: "Dinner with Sam.",
      portions: [
        { food: "Roast salmon", amount: "about 150 g", calories: 310, protein: 33, carbs: 0, fat: 19, labels: [], estimated: true },
        { food: "White rice", amount: "about 1 cup", calories: 205, protein: 4, carbs: 45, fat: 0, labels: [], estimated: true },
        { food: "Sautéed greens", amount: "about 1 cup", calories: 80, protein: 3, carbs: 7, fat: 5, labels: ["vegetable"], estimated: true },
        { food: "Bread roll with butter", amount: "1 roll", calories: 180, protein: 4, carbs: 24, fat: 7, labels: ["ultraProcessed"], estimated: true },
        { food: "Chocolate mousse", amount: "small pot", calories: 220, protein: 4, carbs: 22, fat: 13, labels: ["ultraProcessed"], estimated: true },
      ],
    },
    { id: "e-15", kind: "moment", date: yesterday, time: "20:00", source: "agent", agent: "Koach", name: "Dinner with Sam", tags: ["friends"], durationMin: 120 },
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
  // Week 8 was lightened by an applied change that can still be undone.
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
  const deloadBefore = [programPlan(8, 0), programPlan(8, 3)].map((p) => ({ planId: p.id, before: { work: structuredClone(p.work) }, title: p.title, date: p.date }));
  for (const p of [programPlan(8, 0), programPlan(8, 3)]) p.work = deload(p.work as Work);

  const plans: PlanItem[] = [
    ...programPlans,
    workout("p-2", addDays(lastMon, 1), easyRide, { kind: "done", entryId: "e-2" }),
    { ...plan("p-3", addDays(lastMon, 3), "moment", "Coffee with Jo", { kind: "replaced", entryId: "e-4" }), tags: ["friends"] },
    workout("p-6", addDays(lastMon, 5), longRide, { kind: "replaced", entryId: "e-5" }),
    plan("p-7", addDays(lastMon, 6), "meal", "Meal prep: chicken and rice", { kind: "skipped", reason: "Ate out instead." }),
    workout("p-11", addDays(mon, 1), easyRide),
    workout("p-13", addDays(mon, 5), longRide),
    { ...plan("p-14", addDays(mon, 3), "moment", "Dinner with Sam"), tags: ["friends"] },
    plan("p-15", addDays(mon, 6), "meal", "Meal prep: chicken and rice"),
    // Planned rest, which can share its date with other plan items but never with a planned workout.
    plan("p-r1", addDays(lastMon, 2), "rest", "Rest day", { kind: "done" }),
    plan("p-r2", addDays(lastMon, 6), "rest", "Rest day", { kind: "done" }),
    plan("p-r3", addDays(mon, 2), "rest", "Rest day"),
    plan("p-r4", addDays(mon, 6), "rest", "Rest day"),
  ];
  // Yesterday's dinner with Sam fulfils the plan when the plan was for yesterday.
  const dinner = plans.find((p) => p.id === "p-14");
  if (dinner && dinner.date === yesterday) dinner.outcome = { kind: "done", entryId: "e-15" };
  // Last Friday was set aside: nothing planned, day practices not judged.
  const offDays = [addDays(lastMon, 4)];
  // Give today a workout whatever weekday it is, unless rest is planned.
  if (!plans.some((p) => p.date === today && (p.kind === "workout" || p.kind === "rest"))) {
    plans.push(workout("p-today", today, easyRide));
  }

  // Rain matters for rides, so the agent suggests moving the next one.
  const nextRide = plans
    // The agent leaves off days alone.
    .filter((p) => p.kind === "workout" && p.activity === "ride" && p.date > today && !p.outcome && !offDays.includes(p.date) && !offDays.includes(addDays(p.date, 1)))
    .sort((a, b) => a.date.localeCompare(b.date))[0];
  const bench = (load: number, work: Work | undefined): Work | undefined =>
    work?.kind !== "strength"
      ? work
      : {
          ...work,
          exercises: work.exercises.map((x) =>
            x.exerciseId === "ex-bench" ? { ...x, sets: sets(3, { type: "working", reps: { kind: "range", min: 6, max: 8 }, load: lb(load), restSec: 150 }) } : x,
          ),
        };
  const benchWeeks = [4, 5, 6, 7, 8, 9].filter((w) => !programPlan(w, 0).outcome);
  const proposals: Proposal[] = [
    {
      id: "s-bench",
      title: "Rebuild bench press with lighter, higher-rep sets",
      rationale: "Bench has stalled at 115 lb: the last set fell short of its reps twice, the second time at effort 10. Six weeks of 3 × 6–8 at 105 lb should get it moving again.",
      origin: "suggestion",
      status: "open",
      edits: benchWeeks.map((w) => {
        const load = w === 8 ? 85 : 105;
        return {
          op: "revise" as const,
          planId: programPlan(w, 0).id,
          after: { work: bench(load, programPlan(w, 0).work) },
          why: `Week ${w}${w === 8 ? " (lighter week)" : ""}: bench 3 × 6–8 at ${load} lb instead of 2 × 5 and an AMRAP set at ${w === 8 ? 90 : 115} lb.`,
        };
      }),
    },
    {
      id: "s-1",
      title: "Lower the calorie target to about 2,150 kcal",
      rationale: "Weight is down 2.8 lb over four weeks, slightly faster than your aim. A gentler deficit protects training.",
      origin: "suggestion",
      status: "open",
      edits: [{ op: "setTarget", practiceId: "pr-calories", value: 2150, why: "Keeps the same ± 150 kcal tolerance." }],
    },
    {
      id: "s-start",
      title: "Start Autumn strength",
      rationale: "A 12-week strength block that fits around your rides.",
      origin: "suggestion",
      status: "applied",
      edits: [],
    },
    { id: "s-deload", title: "Make week 8 a lighter week", rationale: "", origin: "suggestion", status: "applied", edits: [] },
    { id: "s-setup", title: "Set up Autumn base", rationale: "", origin: "requested", status: "applied", edits: [], agent: "Claude" },
  ];
  // Rest never shares a date with a planned workout, so rest planned on the clear day swaps with the ride.
  const restAfterRide = nextRide ? plans.find((p) => p.kind === "rest" && p.date === addDays(nextRide.date, 1) && !p.outcome) : undefined;
  if (nextRide) {
    proposals.splice(1, 0, {
      id: "s-0",
      title: `Move ${nextRide.title} to ${shortDate(addDays(nextRide.date, 1))}`,
      rationale: `Heavy rain is forecast for ${shortDate(nextRide.date)}, and the next day is clear.`,
      origin: "suggestion",
      status: "open",
      edits: [
        { op: "revise", planId: nextRide.id, after: { date: addDays(nextRide.date, 1) }, why: restAfterRide ? "Only this ride moves." : "Only this ride moves; the rest of the week stays as planned." },
        ...(restAfterRide ? [{ op: "revise" as const, planId: restAfterRide.id, after: { date: nextRide.date }, why: "Your rest day moves to the rainy day." }] : []),
      ],
    });
  }
  const changes: Change[] = [
    {
      id: "c-setup",
      proposalId: "s-setup",
      title: "Set up Autumn base: 5 goals, 10 practices",
      origin: "requested",
      agent: "Claude",
      appliedOn: addDays(seasonStart, -1),
      edits: [],
    },
    {
      id: "c-start",
      proposalId: "s-start",
      title: "Started Autumn strength (12 weeks)",
      origin: "suggestion",
      appliedOn: addDays(programStart, -2),
      edits: programPlans.map((p) => ({ op: "add" as const, planId: p.id, summary: `Added ${p.title} on ${shortDate(p.date)} (week ${p.programWeek})` })),
    },
    {
      id: "c-deload",
      proposalId: "s-deload",
      title: "Made week 8 a lighter week",
      origin: "suggestion",
      appliedOn: addDays(today, -2),
      edits: deloadBefore.map((d) => ({ op: "revise" as const, planId: d.planId, before: d.before, summary: `${d.title} on ${shortDate(d.date)}: loads about 20% lighter` })),
    },
  ];

  // The conversation where those suggestions came from, so each has a visible origin.
  const benchCount = benchWeeks.length;
  const conversation: Turn[] = [
    // Claude, a connected agent, working through Koach's MCP server: its turns carry its name.
    {
      id: "t-c1",
      date: addDays(seasonStart, -1),
      time: "19:20",
      from: "agent",
      agent: "Claude",
      tools: [
        { tool: "read_profile", summary: "your profile", input: {}, read: ["Moderately active", "Aim: about 500 kcal a day below maintenance"] },
        { tool: "read_season", summary: "your seasons", input: { seasons: "all" }, read: ["Summer reset ended " + shortDate(summer.end as string)] },
        { tool: "draft_proposal", proposalId: "s-setup", input: { origin: "requested", goals: "5", practices: "10" } },
      ],
      text: "I've drafted Autumn base from what we talked about: five goals and ten practices. Nothing changes until you apply it in Koach.",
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
          summary: "Training · Strength B · 3 exercises",
          input: { kind: "training", from: "your spreadsheet", fulfils: "Strength B (week 2)" },
          entryId: "e-0",
          planId: "p-w2-3",
        },
      ],
      text: "Imported today's Strength B from your spreadsheet: deadlift 3 × 5 at 205 lb, overhead press 3 × 5 at 75 lb, and chin-ups at bodyweight. It fulfils week 2's Strength B.",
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
          summary: "bench press and squat, last 3 weeks",
          input: { exercises: "Bench press, Back squat", from: shortDate(addDays(lastMon, -14)), to: shortDate(lastMon) },
          read: [
            `Strength A, ${shortDate(lastMon)}: bench 5, 5, 4 reps at 115 lb, effort 10 on the last set`,
            `Strength A, ${shortDate(lastMon)}: squat 3 × 5 at 135 lb, effort 8 on the last set`,
            "Your reflection just now: “missed the last rep again”",
          ],
        },
        {
          tool: "read_plans",
          summary: `Autumn strength, weeks 4–9`,
          input: { program: "Autumn strength", weeks: "4–9" },
          read: ["Strength A every Monday: bench 2 × 5 and an AMRAP set at 115 lb", "Week 8 is already a lighter week (applied change)"],
        },
        { tool: "draft_proposal", proposalId: "s-bench", input: { origin: "suggestion", edits: `${benchCount} revised workouts` } },
      ],
      text: "Recorded. Your squats are moving well at 135 lb, so I'd leave them; tell me if your knees are still sore by Thursday.\n\nBench is stuck: the last set has now fallen short twice, this time at effort 10. Lighter sets with more reps usually get it moving again, so I've drafted a suggestion for the next six weeks. Nothing changes unless you apply it.",
    },
    {
      id: "t-3",
      date: yesterday,
      time: "21:30",
      from: "you",
      text: "Dinner with Sam: salmon, rice and greens, a bread roll, chocolate mousse, and a kombucha",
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
          about: "Dinner with Sam: salmon, rice and greens, a bread roll, chocolate mousse, and a kombucha",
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
        { tool: "record_entry", summary: "Moment · Dinner with Sam · friends", input: { kind: "moment", tags: "friends" }, entryId: "e-15" },
        { tool: "record_entry", summary: "Drink · Kombucha · ≈ 50 kcal", input: { kind: "drink", volume: "330 ml" }, entryId: "e-16" },
      ],
      text: "Recorded as three entries: the meal, time with Sam (it counts toward seeing a friend), and the kombucha. Estimates are marked ≈; change any of them.",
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
        { tool: "read_season", summary: "“Eat to my calorie target”", input: { practice: "Eat to my calorie target" }, read: ["About 2,200 kcal a day, ± 150"] },
        { tool: "draft_proposal", proposalId: "s-1", input: { origin: "suggestion", edits: "1 target change" } },
      ],
      text: "Your weigh-ins are down 2.8 lb in four weeks, a little faster than the pound a week your aim implies. Easing the target slightly should protect your training. It's a suggestion: your target stays as it is unless you apply it.",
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
  if (nextRide) {
    conversation.splice(9, 0, {
      id: "t-rain",
      date: today,
      time: "07:20",
      from: "agent",
      unprompted: true,
      tools: [
        { tool: "read_plans", summary: "rides in the next 7 days", input: { activity: "ride", days: "7" }, read: [`${nextRide.title} on ${shortDate(nextRide.date)}`, `${shortDate(addDays(nextRide.date, 1))}: ${restAfterRide ? "rest day" : "nothing planned"}`] },
        {
          tool: "read_weather",
          summary: "the forecast for Seattle",
          input: { location: "Seattle, WA", days: "7" },
          read: [`${shortDate(nextRide.date)}: heavy rain, 90%`, `${shortDate(addDays(nextRide.date, 1))}: clear, light wind`],
        },
        { tool: "draft_proposal", proposalId: "s-0", input: { origin: "suggestion", edits: restAfterRide ? "1 moved workout, 1 moved rest day" : "1 moved workout" } },
      ],
      text: `The forecast shows heavy rain on ${shortDate(nextRide.date)}, and the next day is clear. ${restAfterRide ? "I've suggested swapping that ride with your rest day." : "I've suggested moving just that ride."}`,
    });
  }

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
    checkIns: [
      { practiceId: "pr-protein", periodStart: yesterday, answer: true, source: "you" },
      { practiceId: "pr-protein", periodStart: addDays(today, -2), answer: false, source: "you" },
    ],
    programs: [autumnStrength, rideBase],
    proposals,
    changes,
    usualMeals: [oats, bowl],
    exercises,
    progressionRules: [
      { activity: "strength", text: "Add 5 lb to lower-body lifts and 2.5 lb to upper-body lifts when every working set hits its reps. Repeat the load otherwise." },
      { activity: "ride", text: "Add 10 minutes to the long ride every other week, up to 2 hours." },
    ],
  };
}

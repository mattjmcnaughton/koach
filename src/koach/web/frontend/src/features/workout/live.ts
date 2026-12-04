import { parseClock } from "@/features/today/planText";
import type { SetTargetOut } from "@/features/training/templates";
import {
  type Exercise,
  type RecordedSet,
  type Units,
  displayLoad,
  planLoad,
} from "@/features/training/training";
import type { components } from "@/lib/api.gen";

// A live workout (T74): the session in progress on the server, its plan, and
// what was done last time. Pre-filled values are the plan's, read here and
// never stored; only a ticked set is a row on the server, under the ID this
// screen chose for it, so a retry or a second tick records it once.

export type LiveWorkout = components["schemas"]["LiveWorkoutOut"];
export type LastTime = components["schemas"]["LastTimeOut"];
export type LiveSetIn = components["schemas"]["LiveSetIn"];

export const IN_PROGRESS = ["workout", "in-progress"] as const;

/** One line of the live screen: a planned set, a ticked set, or an added one. */
export type Row = {
  /** The set's ID on the server once ticked: stable for the row. */
  id: string;
  exerciseId: string;
  /** Its number among the exercise's rows, from 1: matches last time's set. */
  number: number;
  /** As the screen numbers it: "W" for a warm-up, else its working set's number. */
  label: string;
  target: SetTargetOut | null;
  set: RecordedSet | null;
  position: number;
};

export type Block = {
  exerciseId: string;
  planned: SetTargetOut[] | null;
  rows: Row[];
  last: LastTime | null;
};

/** A row added on this screen, not yet ticked: its future set ID and exercise. */
export type Added = { id: string; exerciseId: string };

/**
 * The screen's exercises in order: the plan's, then ones only ticked sets
 * have, then ones added here. Each lists its planned sets (with the set that
 * answers each), sets ticked without a plan, then rows added here.
 */
export function blocks(
  live: LiveWorkout,
  added: Added[],
  idFor: (targetId: string) => string,
): Block[] {
  const sets = live.session.sets;
  const byTarget = new Map(sets.filter((s) => s.set_target_id).map((s) => [s.set_target_id, s]));
  const planned = live.plan_item?.workout?.exercises ?? [];
  const targetIds = new Set(planned.flatMap((e) => e.sets.map((t) => t.id)));
  const order = [
    ...planned.map((e) => e.exercise_id),
    ...sets.map((s) => s.exercise_id),
    ...added.map((a) => a.exerciseId),
  ].filter((id, i, all) => all.indexOf(id) === i);
  const last = new Map(live.last_time.map((l) => [l.exercise_id, l]));
  return order.map((exerciseId, index) => {
    const plan = planned.find((e) => e.exercise_id === exerciseId) ?? null;
    const rows: Row[] = [];
    let working = 0;
    const push = (id: string, target: SetTargetOut | null, set: RecordedSet | null) => {
      const warmUp = (target?.set_type ?? set?.set_type) === "warm_up";
      if (!warmUp) working += 1;
      rows.push({
        id,
        exerciseId,
        number: rows.length + 1,
        label: warmUp ? "W" : String(working),
        target,
        set,
        position: index * 100 + rows.length,
      });
    };
    for (const target of plan?.sets ?? []) {
      const set = byTarget.get(target.id) ?? null;
      push(set?.id ?? idFor(target.id), target, set);
    }
    for (const set of sets) {
      if (set.exercise_id !== exerciseId) continue;
      if (set.set_target_id && targetIds.has(set.set_target_id)) continue;
      push(set.id, null, set);
    }
    const ticked = new Set(sets.map((s) => s.id));
    for (const a of added) {
      if (a.exerciseId === exerciseId && !ticked.has(a.id)) push(a.id, null, null);
    }
    return { exerciseId, planned: plan?.sets ?? null, rows, last: last.get(exerciseId) ?? null };
  });
}

/** What a row's inputs show greyed when empty: the plan's value, else the row before's. */
export type Shown = { load: string; amount: string; range: boolean };

export function loadShown(kg: string | null | undefined, exercise: Exercise | undefined): string {
  if (kg == null) return "";
  if (exercise?.load_convention === "bodyweight_plus" && !Number(kg)) return "BW";
  return displayLoad(kg, exercise?.unit ?? "kg");
}

function amountOf(
  set: Pick<RecordedSet, "reps" | "duration_seconds" | "distance_m">,
  units: Units,
  exercise: Exercise | undefined,
): string {
  switch (exercise?.measured_by) {
    case "time":
      return set.duration_seconds == null ? "" : clockText(set.duration_seconds);
    case "distance":
      return set.distance_m == null ? "" : distanceShown(set.distance_m, units);
    default:
      return set.reps == null ? "" : String(set.reps);
  }
}

function clockText(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function distanceShown(metres: string, units: Units): string {
  const value = Number(metres) / (units === "us" ? 1609.344 : 1000);
  return String(Math.round(value * 100) / 100);
}

/** The plan's values for a row, or the row before's for an added one. */
export function shown(
  row: Row,
  before: Row | undefined,
  exercise: Exercise | undefined,
  units: Units,
): Shown {
  const t = row.target;
  if (t) {
    const load = planShown(t.load_kg ?? t.resolved?.load_kg ?? null, exercise);
    let amount = "";
    let range = false;
    if (exercise?.measured_by === "time" && t.duration_seconds != null) {
      amount = clockText(t.duration_seconds);
    } else if (exercise?.measured_by === "distance" && t.distance_m != null) {
      amount = distanceShown(t.distance_m, units);
    } else if (t.amrap) {
      amount = t.reps_min == null ? "AMRAP" : `${t.reps_min}+`;
      range = true;
    } else if (t.reps_min != null) {
      range = t.reps_min !== t.reps_max;
      amount = range ? `${t.reps_min}–${t.reps_max}` : String(t.reps_min);
    }
    return { load, amount, range };
  }
  const from = before?.set ?? null;
  if (from) {
    return {
      load: loadShown(from.load_kg, exercise),
      amount: amountOf(from, units, exercise),
      range: false,
    };
  }
  if (before) return { ...shown(before, undefined, exercise, units), range: false };
  return { load: "", amount: "", range: false };
}

/** A plan's load as the inputs show it greyed: rounded to what can be loaded (redesign 22). */
function planShown(kg: string | null, exercise: Exercise | undefined): string {
  const load = loadShown(kg, exercise);
  return kg == null || exercise?.unit !== "lb" || load === "BW" ? load : planLoad(kg, exercise);
}

/**
 * A ticked set's values as the inputs show them. With its target, a set that
 * kept the plan's load reads as the plan does, rounded; one typed reads as typed.
 */
export function recorded(
  set: RecordedSet,
  exercise: Exercise | undefined,
  units: Units,
  target?: Row["target"],
) {
  const planned = target?.load_kg ?? target?.resolved?.load_kg ?? null;
  const kept = planned != null && set.load_kg != null && Number(set.load_kg) === Number(planned);
  return {
    load: kept ? planShown(set.load_kg, exercise) : loadShown(set.load_kg, exercise),
    amount: amountOf(set, units, exercise),
  };
}

/** Whether a value typed (or ticked) differs from the plan's: honey. */
export function differs(value: string, plan: string, range: boolean): boolean {
  if (!value || !plan) return false;
  if (range) {
    const [low, high] = plan.replace("+", "").split("–").map(Number);
    const n = Number(value);
    return Number.isFinite(n) && (n < low || (high != null && !Number.isNaN(high) && n > high));
  }
  return Number(value) !== Number(plan) && value !== plan;
}

/** "Last time" for a row: that session's set of the same number, else its last. */
export function lastText(
  last: LastTime | null,
  number: number,
  exercise: Exercise | undefined,
  units: Units,
): string {
  if (!last?.sets.length) return "–";
  const set = last.sets[Math.min(number, last.sets.length) - 1];
  return setText(
    { load: loadShown(set.load_kg, exercise), amount: amountOf(set, units, exercise) || "–" },
    exercise,
    units,
  );
}

/**
 * The set to send for a tick, or why it can't be ticked yet: a planned range
 * left blank asks for the reps (never guessed), as does an amount not typed
 * where nothing is planned.
 */
export function setToSend(
  row: Row,
  draft: { load: string; amount: string },
  plan: Shown,
  exercise: Exercise | undefined,
  units: Units,
): { body: LiveSetIn } | { ask: "amount" | "load" } {
  const amountText = draft.amount.trim() || (plan.range ? "" : plan.amount);
  if (!amountText) return { ask: "amount" };
  const body: LiveSetIn = {
    exercise_id: row.exerciseId,
    set_type: row.target?.set_type ?? "working",
    set_target_id: row.target?.id ?? null,
    position: row.position,
  };
  switch (exercise?.measured_by) {
    case "time": {
      const seconds = parseClock(amountText);
      if (seconds == null) return { ask: "amount" };
      body.duration_seconds = seconds;
      break;
    }
    case "distance": {
      const value = Number(amountText);
      if (!Number.isFinite(value) || value < 0) return { ask: "amount" };
      body.distance = { value: String(value), unit: units === "us" ? "mi" : "km" };
      break;
    }
    default: {
      const reps = Number(amountText);
      if (!Number.isInteger(reps) || reps < 0) return { ask: "amount" };
      body.reps = reps;
    }
  }
  const typed = draft.load.trim();
  const plannedKg = row.target?.load_kg ?? row.target?.resolved?.load_kg ?? null;
  if (!typed && plannedKg != null) {
    // The plan's load exactly, as stored, so an untouched load is never "changed".
    body.load = { value: plannedKg, unit: "kg" };
  } else {
    const text = typed || plan.load;
    if (text.toUpperCase() === "BW") body.load = { value: "0", unit: exercise?.unit ?? "kg" };
    else if (text) {
      const value = Number(text);
      if (!Number.isFinite(value) || value < 0) return { ask: "load" };
      body.load = { value: String(value), unit: exercise?.unit ?? "kg" };
    }
  }
  return { body };
}

/** The set as the screen shows it until the server answers. */
export function optimistic(id: string, body: LiveSetIn): RecordedSet {
  const kg =
    body.load == null
      ? null
      : body.load.unit === "lb"
        ? String(Number(body.load.value) * 0.45359237)
        : String(body.load.value);
  const metres =
    body.distance == null
      ? null
      : String(Number(body.distance.value) * (body.distance.unit === "mi" ? 1609.344 : 1000));
  return {
    id,
    exercise_id: body.exercise_id,
    set_type: body.set_type ?? "working",
    reps: body.reps ?? null,
    duration_seconds: body.duration_seconds ?? null,
    distance_m: metres,
    load_kg: kg,
    effort: null,
    estimated_one_rep_max_kg: null,
    set_target_id: body.set_target_id ?? null,
  };
}

/** "0:42", "1:05:09": how long it has run. */
export function elapsed(startedAt: string, now: number): string {
  const total = Math.max(0, Math.floor((now - Date.parse(startedAt)) / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** What was typed in a row; a field never typed is absent, not blank. */
export type Draft = { load?: string; amount?: string };

/** A row with the row before it (for its pre-filled values) and its exercise's block. */
export type Item = { row: Row; before: Row | undefined; block: Block };

/** A load as read, not typed: at most one decimal (A12). */
export function roundLoad(text: string): string {
  const n = Number(text);
  return text && Number.isFinite(n) ? String(Math.round(n * 10) / 10) : text;
}

/** The unit a distance is typed in; time and reps have none. */
export function amountUnit(exercise: Exercise | undefined, units: Units): string {
  return exercise?.measured_by === "distance" ? (units === "us" ? "mi" : "km") : "";
}

function loadText(load: string, exercise: Exercise | undefined): string {
  if (!load || load === "BW") return load;
  return `${roundLoad(load)} ${exercise?.unit ?? "kg"}`;
}

/** A set as one figure, always with its units: "100 kg × 5", "BW × 8", "5 km". */
export function setText(
  values: { load: string; amount: string },
  exercise: Exercise | undefined,
  units: Units,
): string {
  const unit = amountUnit(exercise, units);
  const amount = unit && values.amount !== "–" ? `${values.amount} ${unit}` : values.amount;
  const load = loadText(values.load, exercise);
  return load ? `${load} × ${amount}` : amount;
}

/**
 * What's left of one exercise as a prescription, "3 × 6–8 at 80 kg": its
 * working sets, with the first working set's figures (a warm-up isn't counted).
 */
export function prescription(group: Item[], exercise: Exercise | undefined, units: Units): string {
  const working = group.filter((item) => item.row.label !== "W");
  const lead = working[0] ?? group[0];
  const plan = shown(lead.row, lead.before, exercise, units);
  const unit = amountUnit(exercise, units);
  const amount = `${plan.amount || "–"}${unit && plan.amount ? ` ${unit}` : ""}`;
  const load = plan.load === "BW" ? "" : loadText(plan.load, exercise);
  return `${working.length || group.length} × ${amount}${load ? ` at ${load}` : ""}`;
}

/** Runs of upcoming rows of one exercise, so Then lists each exercise once. */
export function groups(items: Item[]): Item[][] {
  const out: Item[][] = [];
  for (const item of items) {
    const last = out[out.length - 1];
    if (last && last[0].row.exerciseId === item.row.exerciseId) last.push(item);
    else out.push([item]);
  }
  return out;
}

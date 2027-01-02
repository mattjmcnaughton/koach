import type { ApiResult } from "@/lib/api";
import type { components } from "@/lib/api.gen";

export type Exercise = components["schemas"]["ExerciseOut"];
export type Session = components["schemas"]["TrainingSessionOut"];
export type RecordedSet = components["schemas"]["RecordedSetOut"];
export type SessionIn = components["schemas"]["TrainingSessionIn"];
export type SetIn = components["schemas"]["RecordedSetIn"];
export type Record_ = components["schemas"]["RecordOut"];
export type ActivityType = Session["activity_type"];
export type MeasuredBy = Exercise["measured_by"];
export type LoadConvention = Exercise["load_convention"];
export type LoadUnit = Exercise["unit"];
export type Units = ApiResult<"/api/profile">["units"];

export const ACTIVITIES: { id: ActivityType; label: string }[] = [
  { id: "strength", label: "Strength" },
  { id: "run", label: "Run" },
  { id: "ride", label: "Ride" },
  { id: "walk", label: "Walk" },
  { id: "ruck", label: "Ruck" },
  { id: "other", label: "Other" },
];

export const MEASURED_BY: { id: MeasuredBy; label: string }[] = [
  { id: "reps", label: "Reps" },
  { id: "time", label: "Time" },
  { id: "distance", label: "Distance" },
];

export const LOAD_CONVENTIONS: { id: LoadConvention; label: string }[] = [
  { id: "total", label: "Total" },
  { id: "per_hand", label: "Per hand" },
  { id: "bodyweight_plus", label: "Bodyweight plus" },
];

/**
 * How a recorded set's amount is typed and read: a ruck's by its minutes and a
 * carry's by its time, each with its load and an optional distance (Matt, 2
 * Jan 2027); else by how the exercise is measured. Plans keep the measure.
 */
export type AmountBy = MeasuredBy | "minutes";

const CARRIES = new Set(["farmers_carry", "suitcase_carry"]);

export function amountBy(
  exercise: Pick<Exercise, "measured_by" | "seed_key"> | undefined,
): AmountBy {
  if (exercise?.seed_key === "ruck") return "minutes";
  if (exercise?.seed_key && CARRIES.has(exercise.seed_key)) return "time";
  return exercise?.measured_by ?? "reps";
}

/** Whether a set of it takes a load: a lift, or a carry or ruck (not a run). */
export function carriesLoad(
  exercise: Pick<Exercise, "measured_by" | "load_convention"> | undefined,
): boolean {
  const measured = exercise?.measured_by ?? "reps";
  return (
    measured === "reps" ||
    (measured === "distance" && exercise?.load_convention !== "bodyweight_plus")
  );
}

/** Seconds as minutes to type and read, to a tenth: 2700 is "45". */
export function minutesText(seconds: number): string {
  return String(Math.round((seconds / 60) * 10) / 10);
}

export function activityLabel(type: ActivityType): string {
  return ACTIVITIES.find((a) => a.id === type)?.label ?? type;
}

const KG_PER_LB = 0.45359237;
const METRES_PER_MILE = 1609.344;

/** A load stored in kg, in the exercise's unit, rounded for display only (D9). */
export function displayLoad(kg: string, unit: LoadUnit): string {
  const value = unit === "lb" ? Number(kg) / KG_PER_LB : Number(kg);
  return String(Math.round(value * 100) / 100);
}

/** A load to read, at most one decimal (audit A12): "220.5"; inputs keep displayLoad. */
export function readLoad(kg: string, unit: LoadUnit): string {
  return String(Math.round(Number(displayLoad(kg, unit)) * 10) / 10);
}

/**
 * A planned load as read, to what can be loaded (redesign 22): in lb, the
 * nearest 5 for a total load such as a barbell's and 2.5 for a load per hand
 * or added to bodyweight, as no exercise sets its own increment. Display only:
 * the stored load is unchanged. In kg the plan reads as readLoad.
 */
export function planLoad(kg: string, exercise: Pick<Exercise, "unit" | "load_convention">): string {
  if (exercise.unit !== "lb") return readLoad(kg, exercise.unit);
  const step = exercise.load_convention === "total" ? 5 : 2.5;
  return String(Math.round(Number(displayLoad(kg, "lb")) / step) * step);
}

/** The unit a session's distance is typed and read in, from the profile's units. */
export function distanceUnit(units: Units): "mi" | "km" {
  return units === "us" ? "mi" : "km";
}

export function displayDistance(metres: string, units: Units): string {
  const value = Number(metres) / (units === "us" ? METRES_PER_MILE : 1000);
  return String(Math.round(value * 100) / 100);
}

/** "1:30" for 90 seconds; "45 s" under a minute. */
export function formatSeconds(seconds: number): string {
  if (seconds < 60) return `${seconds} s`;
  const s = seconds % 60;
  return `${Math.floor(seconds / 60)}:${String(s).padStart(2, "0")}`;
}

/** A set being typed: every field is the text in its input; blank is unknown. */
export type SetDraft = {
  key: string;
  type: SetIn["set_type"] & string;
  amount: string;
  load: string;
  bodyweight: boolean;
  effort: string;
  /** Read back from a recorded session: kept on save even with every value unknown. */
  recorded?: boolean;
  /** The stored load and the text it was shown as, so an untouched load is resent exactly. */
  savedLoad?: { text: string; kg: string };
  /** Kept as read: the planned set it answers, and a run segment's time (T73). */
  setTargetId?: string | null;
  seconds?: number | null;
  /** Kept as read: a ruck's or carry's distance, which its row doesn't show. */
  metres?: string | null;
};

export type ExerciseDraft = { key: string; exerciseId: string; sets: SetDraft[] };

export function emptySet(type: SetDraft["type"] = "working"): SetDraft {
  return { key: crypto.randomUUID(), type, amount: "", load: "", bodyweight: false, effort: "" };
}

/** What was typed in a number field, without thousands commas; blank is unknown. */
export function typed(text: string): string | null {
  const value = text.trim().replace(/,/g, "");
  return value === "" ? null : value;
}

/**
 * The sets to send for what was typed. A new set left blank is left out; a
 * blank field stays unknown, never 0 (1.1); Bodyweight is a load of 0 (TRN-5a).
 * A load left as it was shown is resent in kg as stored, not as its rounding.
 */
export function setsIn(drafts: ExerciseDraft[], library: Map<string, Exercise>): SetIn[] {
  const out: SetIn[] = [];
  for (const draft of drafts) {
    const exercise = library.get(draft.exerciseId);
    if (!exercise) continue;
    for (const set of draft.sets) {
      const amount = typed(set.amount);
      const load = set.bodyweight ? "0" : typed(set.load);
      const effort = typed(set.effort);
      if (amount === null && load === null && effort === null && !set.recorded) continue;
      const row: SetIn = { exercise_id: exercise.id, set_type: set.type };
      const by = amountBy(exercise);
      if (amount !== null) {
        if (by === "reps") row.reps = Number(amount);
        else if (by === "minutes") row.duration_seconds = Math.round(Number(amount) * 60);
        else if (by === "time") row.duration_seconds = Number(amount);
        else row.distance = { value: amount, unit: "m" };
      }
      if (set.metres != null) row.distance = { value: set.metres, unit: "m" };
      if (load !== null)
        row.load =
          !set.bodyweight && set.savedLoad?.text === set.load
            ? { value: set.savedLoad.kg, unit: "kg" }
            : { value: load, unit: exercise.unit };
      if (effort !== null) row.effort = Number(effort);
      if (set.setTargetId) row.set_target_id = set.setTargetId;
      if (by === "distance" && set.seconds != null) row.duration_seconds = set.seconds;
      out.push(row);
    }
  }
  return out;
}

/** A recorded session's sets back as drafts, grouped by exercise in order. */
export function draftsOf(session: Session, library: Map<string, Exercise>): ExerciseDraft[] {
  const drafts: ExerciseDraft[] = [];
  for (const set of session.sets) {
    const exercise = library.get(set.exercise_id);
    let last = drafts[drafts.length - 1];
    if (!last || last.exerciseId !== set.exercise_id) {
      last = { key: crypto.randomUUID(), exerciseId: set.exercise_id, sets: [] };
      drafts.push(last);
    }
    // A distance set may hold its time too (a run segment): its amount is the distance.
    // A ruck's amount is its minutes and a carry's its time; a distance is kept aside.
    const by = amountBy(exercise);
    const keepsMetres = exercise?.measured_by === "distance" && by !== "distance";
    const amount =
      by === "minutes"
        ? set.duration_seconds == null
          ? null
          : minutesText(set.duration_seconds)
        : by === "distance"
          ? set.distance_m
          : (set.reps ?? set.duration_seconds ?? set.distance_m);
    const bodyweight =
      exercise?.load_convention === "bodyweight_plus" &&
      set.load_kg != null &&
      !Number(set.load_kg);
    const load =
      set.load_kg == null || bodyweight ? "" : displayLoad(set.load_kg, exercise?.unit ?? "kg");
    last.sets.push({
      key: crypto.randomUUID(),
      type: set.set_type,
      amount: amount == null ? "" : String(Number(amount)),
      load,
      bodyweight,
      effort: set.effort == null ? "" : String(set.effort),
      recorded: true,
      savedLoad: load && set.load_kg != null ? { text: load, kg: set.load_kg } : undefined,
      setTargetId: set.set_target_id ?? null,
      seconds: by === "distance" ? set.duration_seconds : null,
      metres: keepsMetres ? set.distance_m : null,
    });
  }
  return drafts;
}

/** The seeded Ruck exercise, whose one set holds a ruck's pack weight (and time, distance). */
export function ruckExercise(library: Iterable<Exercise>): Exercise | undefined {
  for (const exercise of library) if (exercise.seed_key === "ruck") return exercise;
  return undefined;
}

/** A ruck's pack weight as read, "35 lb", from its set with a load; null when unknown. */
export function packWeight(session: Session, units: Units): string | null {
  const kg = session.sets.find((s) => s.load_kg != null)?.load_kg;
  if (kg == null) return null;
  const unit = units === "us" ? "lb" : "kg";
  return `${readLoad(kg, unit)} ${unit}`;
}

/** The log row's line: "3 exercises · 9 sets · 45 min", or what is known. */
export function sessionDetail(session: Session, units: Units): string {
  const parts: string[] = [];
  // A ruck reads as its time, distance and pack weight, not as sets.
  if (session.activity_type === "ruck") {
    if (session.duration_seconds != null)
      parts.push(`${Math.round(session.duration_seconds / 60)} min`);
    if (session.distance_m != null)
      parts.push(`${displayDistance(session.distance_m, units)} ${distanceUnit(units)}`);
    const weight = packWeight(session, units);
    if (weight) parts.push(weight);
    if (session.effort != null) parts.push(`effort ${session.effort}`);
    return parts.join(" · ") || "No details yet";
  }
  const exercises = new Set(session.sets.map((s) => s.exercise_id)).size;
  if (exercises) parts.push(`${exercises} exercise${exercises === 1 ? "" : "s"}`);
  const working = session.sets.filter((s) => s.set_type === "working").length;
  if (session.sets.length) parts.push(`${working} working set${working === 1 ? "" : "s"}`);
  if (session.distance_m != null)
    parts.push(`${displayDistance(session.distance_m, units)} ${distanceUnit(units)}`);
  if (session.duration_seconds != null)
    parts.push(`${Math.round(session.duration_seconds / 60)} min`);
  if (session.effort != null) parts.push(`effort ${session.effort}`);
  return parts.join(" · ") || "No details yet";
}

/** One personal record as a label and its value, in the exercise's terms. */
export function recordLine(record: Record_, exercise: Exercise): { label: string; value: string } {
  const unit = exercise.unit;
  const load = (kg: string | null) => {
    if (kg == null) return "—";
    if (exercise.load_convention === "bodyweight_plus")
      return Number(kg) ? `+${readLoad(kg, unit)} ${unit}` : "Bodyweight";
    return `${readLoad(kg, unit)} ${unit}${exercise.load_convention === "per_hand" ? " per hand" : ""}`;
  };
  // Reps, seconds or metres, by how the exercise is measured.
  const amount = (value: string | null) => {
    const n = Math.round(Number(value) * 10) / 10;
    return exercise.measured_by === "time"
      ? formatSeconds(n)
      : exercise.measured_by === "distance"
        ? `${n} m`
        : String(n);
  };
  // A record for at least an amount: "5+ reps", "45+ s", "40+ m".
  const atLeast = (value: string | null) => {
    const n = Math.round(Number(value) * 10) / 10;
    if (exercise.measured_by === "time") return `${n}+ s`;
    if (exercise.measured_by === "distance") return `${n}+ m`;
    return `${n}+ rep${n === 1 ? "" : "s"}`;
  };
  const date = new Date(`${record.local_date}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
  switch (record.kind) {
    case "estimated_one_rep_max":
      return { label: "Est. one-rep max", value: `${load(record.load_kg)} · ${date}` };
    case "reps":
      return { label: atLeast(record.amount), value: `${load(record.load_kg)} · ${date}` };
    case "sets":
      return {
        label: `${record.sets} × ${amount(record.amount)}`,
        value: `${load(record.load_kg)} · ${date}`,
      };
    case "longest":
      return { label: "Longest set", value: `${amount(record.amount)} · ${date}` };
    default:
      return { label: atLeast(record.amount), value: `${load(record.load_kg)} · ${date}` };
  }
}

/** What the amount input of a set holds, by how the exercise is measured. */
export function amountLabel(by: AmountBy): string {
  return by === "minutes"
    ? "minutes"
    : by === "time"
      ? "seconds"
      : by === "distance"
        ? "metres"
        : "reps";
}

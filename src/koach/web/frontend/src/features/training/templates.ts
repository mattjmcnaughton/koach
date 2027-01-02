import { segmentsLine } from "@/features/today/planText";
import type { components } from "@/lib/api.gen";
import {
  type Exercise,
  type Units,
  amountBy,
  amountLabel,
  displayLoad,
  formatSeconds,
  minutesText,
  planLoad,
  typed,
} from "./training";

export type Template = components["schemas"]["TemplateOut"];
/** A template's or a planned workout's exercise; only a template's has an `id`. */
type WorkoutExercise = components["schemas"]["WorkoutExerciseOut"];
export type SetTargetIn = components["schemas"]["SetTargetIn"];
export type SetTargetOut = components["schemas"]["SetTargetOut"];
export type WorkoutExerciseIn = components["schemas"]["WorkoutExerciseIn"];

/** A set target being typed; every field is its input's text, blank is unstated. */
export type TargetDraft = {
  key: string;
  type: "warm_up" | "working";
  /** Reps as "5", "8-12", "5+" or "AMRAP"; or seconds or metres. */
  amount: string;
  load: string;
  rest: string;
  /**
   * The stored load, the text and unit it was shown in, so an untouched load is
   * resent exactly; a load shown in another unit is sent as typed.
   */
  savedLoad?: { text: string; kg: string; unit: Exercise["unit"] };
  /**
   * Kept as read, so a save never drops them (T73): a run segment's pace range
   * and label, and whether a distance exercise's segment is timed (a 2:00 jog).
   */
  kept?: Pick<SetTargetIn, "pace" | "label"> & { timed?: boolean };
};

export type TemplateExerciseDraft = {
  key: string;
  exerciseId: string;
  sets: TargetDraft[];
  /** Its progression rule's words (TRN-9), saved after the template (T56). */
  rule?: string;
};

/**
 * Whether a set target on `exercise` may load a percentage (TRN-7): it needs a
 * one-rep max, so reps only, and not bodyweight plus added (Q16 default).
 */
export function takesPercent(exercise: Exercise): boolean {
  return exercise.measured_by === "reps" && exercise.load_convention !== "bodyweight_plus";
}

export function emptyTarget(type: TargetDraft["type"] = "working"): TargetDraft {
  return { key: crypto.randomUUID(), type, amount: "", load: "", rest: "" };
}

/** A copy of `target` as a new row: "Add set" repeats the last one, as in 3 × 5. */
export function repeatTarget(target: TargetDraft | undefined): TargetDraft {
  return target ? { ...target, key: crypto.randomUUID() } : emptyTarget();
}

type Reps = Pick<SetTargetIn, "reps_min" | "reps_max" | "amrap">;

/** "5" exact, "8-12" or "8–12" a range, "5+" or "AMRAP" as many as possible. */
export function parseReps(text: string): Reps | null {
  const value = text.trim().toLowerCase();
  if (/^(amrap|max)$/.test(value)) return { amrap: true };
  let match = value.match(/^(\d+)\s*\+$/);
  if (match) return { amrap: true, reps_min: Number(match[1]) };
  match = value.match(/^(\d+)$/);
  if (match) return { amrap: false, reps_min: Number(match[1]), reps_max: Number(match[1]) };
  match = value.match(/^(\d+)\s*[-–]\s*(\d+)$/);
  if (match) return { amrap: false, reps_min: Number(match[1]), reps_max: Number(match[2]) };
  return null;
}

/** The reps of a stored target as the person types them. */
export function repsText(target: Pick<SetTargetOut, "reps_min" | "reps_max" | "amrap">): string {
  if (target.amrap) return target.reps_min == null ? "AMRAP" : `${target.reps_min}+`;
  if (target.reps_min == null) return "";
  return target.reps_min === target.reps_max
    ? String(target.reps_min)
    : `${target.reps_min}–${target.reps_max}`;
}

/**
 * The exercises to send for what was typed, or the first problem, named for the
 * person. Every target states its amount, as its exercise is measured; a load
 * left blank is unstated, and a load left as shown is resent in kg as stored.
 */
export function exercisesIn(
  drafts: TemplateExerciseDraft[],
  library: Map<string, Exercise>,
): WorkoutExerciseIn[] | string {
  const out: WorkoutExerciseIn[] = [];
  for (const draft of drafts) {
    const exercise = library.get(draft.exerciseId);
    if (!exercise) return "Choose an exercise from your library.";
    if (draft.sets.length === 0) return `Give ${exercise.name} at least one set.`;
    const sets: SetTargetIn[] = [];
    for (const [i, set] of draft.sets.entries()) {
      const where = `${exercise.name}, set ${i + 1}`;
      const row: SetTargetIn = { set_type: set.type, amrap: false };
      const amount = typed(set.amount);
      // A plan keeps a carry's distance; only a ruck is planned in minutes.
      const by = amountBy(exercise) === "minutes" ? "minutes" : exercise.measured_by;
      if (by === "reps") {
        const reps = amount === null ? null : parseReps(amount);
        if (!reps || (reps.reps_min ?? 1) < 1 || (reps.reps_max ?? 1) < 1)
          return `${where}: give reps such as 5, 8–12 or AMRAP.`;
        if (reps.reps_min != null && reps.reps_max != null && reps.reps_min > reps.reps_max)
          return `${where}: the fewest reps come first, as in 8–12.`;
        Object.assign(row, reps);
      } else {
        const n = amount === null ? Number.NaN : Number(amount);
        const what = amountLabel(by);
        if (!(n > 0)) return `${where}: give the ${what}, more than 0.`;
        if (by === "minutes") row.duration_seconds = Math.round(n * 60);
        else if (by === "time" || set.kept?.timed) row.duration_seconds = Math.round(n);
        else row.distance = { value: amount as string, unit: "m" };
      }
      const load = typed(set.load);
      const percent = load?.match(/^(\d+(?:\.\d+)?)\s*%$/);
      if (percent) {
        // A percentage of the training max, or the estimated one-rep max (TRN-7).
        if (!takesPercent(exercise))
          return `${where}: a percentage is only for a reps exercise with a one-rep max.`;
        if (!/^\d+(\.\d{1,4})?$/.test(percent[1]))
          return `${where}: a percentage has at most 4 decimal places.`;
        const n = Number(percent[1]);
        if (!(n > 0 && n <= 100)) return `${where}: a percentage is above 0 and at most 100.`;
        row.load_percent = percent[1];
      } else if (load !== null) {
        if (!(Number(load) >= 0)) return `${where}: the load is 0 or more, or a percentage.`;
        row.load =
          set.savedLoad?.text === set.load && set.savedLoad.unit === exercise.unit
            ? { value: set.savedLoad.kg, unit: "kg" }
            : { value: load, unit: exercise.unit };
      }
      const rest = typed(set.rest);
      if (rest !== null) {
        if (!(Number(rest) >= 0)) return `${where}: rest is 0 seconds or more.`;
        row.rest_seconds = Math.round(Number(rest));
      }
      if (set.kept?.pace) row.pace = set.kept.pace;
      if (set.kept?.label) row.label = set.kept.label;
      sets.push(row);
    }
    out.push({ exercise_id: exercise.id, sets });
  }
  return out;
}

/** A saved template's list, or a planned workout's, back as drafts. */
export function templateDrafts(
  template: Pick<Template, "exercises"> | { exercises: WorkoutExercise[] },
  library: Map<string, Exercise>,
): TemplateExerciseDraft[] {
  return template.exercises.map((e) => {
    const exercise = library.get(e.exercise_id);
    return {
      key: crypto.randomUUID(),
      exerciseId: e.exercise_id,
      sets: e.sets.map((s) => {
        const amount =
          s.duration_seconds != null
            ? amountBy(exercise) === "minutes"
              ? minutesText(s.duration_seconds)
              : String(s.duration_seconds)
            : s.distance_m != null
              ? String(Number(s.distance_m))
              : repsText(s);
        const load =
          s.load_percent != null
            ? `${Number(s.load_percent)}%`
            : s.load_kg == null
              ? ""
              : displayLoad(s.load_kg, exercise?.unit ?? "kg");
        return {
          key: crypto.randomUUID(),
          type: s.set_type,
          amount,
          load,
          rest: s.rest_seconds == null ? "" : String(s.rest_seconds),
          savedLoad:
            s.load_kg == null || s.load_percent != null
              ? undefined
              : { text: load, kg: s.load_kg, unit: exercise?.unit ?? "kg" },
          kept: {
            pace:
              s.pace_min_s_per_km != null && s.pace_max_s_per_km != null
                ? {
                    min_seconds: s.pace_min_s_per_km,
                    max_seconds: s.pace_max_s_per_km,
                    unit: "km" as const,
                  }
                : undefined,
            label: s.label ?? undefined,
            timed: exercise?.measured_by === "distance" && s.duration_seconds != null,
          },
        };
      }),
    };
  });
}

/**
 * A percentage target's load as read (TRN-7): "75% of training max 215 lb ≈ 160 lb",
 * "80% of 1RM 121 kg ≈ 97.5 kg", or "75% of 1RM, no recent sets" when nothing is known.
 */
export function percentLine(
  target: SetTargetOut,
  exercise: Pick<Exercise, "unit" | "load_convention">,
): string {
  const unit = exercise.unit;
  const pct = `${Number(target.load_percent)}%`;
  const r = target.resolved;
  if (!r?.basis || r.basis_kg == null || r.load_kg == null) return `${pct} of 1RM, no recent sets`;
  const basis = r.basis === "training_max" ? "training max" : "1RM";
  // The basis to a tenth: an estimate kept to 0.01 kg reads 247.5 lb, not 247.49.
  const shown = Math.round(Number(displayLoad(r.basis_kg, unit)) * 10) / 10;
  // What to load: in lb to the plate increment (planLoad), in kg to the nearest 2.5.
  const load =
    unit === "lb"
      ? planLoad(r.load_kg, exercise)
      : String(Math.round(Number(r.load_kg) / 2.5) * 2.5);
  return `${pct} of ${basis} ${shown} ${unit} ≈ ${load} ${unit}`;
}

/** One target's amount as read: "5", "8–12", "AMRAP", "45 s", "40 m". */
function amountLine(target: SetTargetOut): string {
  if (target.duration_seconds != null) return formatSeconds(target.duration_seconds);
  if (target.distance_m != null) return `${Math.round(Number(target.distance_m) * 10) / 10} m`;
  return repsText(target);
}

/**
 * The line under a template (UI-3): "3 exercises · Back squat 3 × 5 at 135 lb".
 * It names the first exercise's working sets, and their load when they share one.
 * A run's distance segments read as on Today: "4 mi at 8:20–8:40/mi".
 */
export function templateSummary(
  template: { exercises: WorkoutExercise[]; activity_type?: string },
  library: Map<string, Exercise>,
  units: Units,
): string {
  const count = template.exercises.length;
  if (count === 0) return "No exercises yet";
  const distance = (e: WorkoutExercise) => library.get(e.exercise_id)?.measured_by === "distance";
  // A run only: a carry keeps its name and load, as a lift does.
  if (template.activity_type === "run" && template.exercises.every(distance))
    return template.exercises.map((e) => segmentsLine(e.sets, units)).join(" · ");
  const parts = [`${count} exercise${count === 1 ? "" : "s"}`];
  const first = template.exercises[0];
  const exercise = library.get(first.exercise_id);
  const working = first.sets.filter((s) => s.set_type === "working");
  if (exercise && working.length) {
    const amounts = new Set(working.map(amountLine));
    const loads = new Set(working.map((s) => s.load_kg));
    const percents = new Set(working.map((s) => s.load_percent));
    let line = `${exercise.name} ${working.length} × ${amounts.size === 1 ? [...amounts][0] : "…"}`;
    const [load] = loads;
    const [percent] = percents;
    if (percents.size === 1 && percent != null) {
      line += ` at ${percentLine(working[0], exercise)}`;
    } else if (loads.size === 1 && load != null) {
      line +=
        exercise.load_convention === "bodyweight_plus" && !Number(load)
          ? " at bodyweight"
          : ` at ${planLoad(load, exercise)} ${exercise.unit}`;
    }
    parts.push(line);
  }
  return parts.join(" · ");
}

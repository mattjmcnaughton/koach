import type { TrainingSession } from "../lib/schedule";
import type { ActivityType } from "../lib/templates";

export interface ActualSetDraft {
  id: string;
  reps: string;
  load: string;
  unit: "kg" | "lb";
  basis: "total" | "per_hand";
}

export interface ActualExerciseDraft {
  id: string;
  name: string;
  sets: ActualSetDraft[];
}

export interface PerformanceDraft {
  duration: string;
  distance: string;
  distanceUnit: "km" | "mi";
  exercises: ActualExerciseDraft[];
}

export function emptyPerformance(): PerformanceDraft {
  return { duration: "", distance: "", distanceUnit: "km", exercises: [] };
}

export function performanceDraft(session: TrainingSession): PerformanceDraft {
  if (session.activity_type === "strength") {
    return {
      duration: session.performance.duration_minutes?.toString() ?? "",
      distance: "",
      distanceUnit: "km",
      exercises: session.performance.exercises.map((exercise) => ({
        id: crypto.randomUUID(),
        name: exercise.name,
        sets: exercise.sets.map((set) => ({
          id: crypto.randomUUID(),
          reps: set.reps?.toString() ?? "",
          load: set.load?.value ?? "",
          unit: set.load?.unit ?? "kg",
          basis: set.load?.basis ?? "total",
        })),
      })),
    };
  }
  return {
    duration: session.performance.duration_minutes?.toString() ?? "",
    distance: session.performance.distance?.value ?? "",
    distanceUnit: session.performance.distance?.unit ?? "km",
    exercises: [],
  };
}

export function emptyActualSet(): ActualSetDraft {
  return {
    id: crypto.randomUUID(),
    reps: "",
    load: "",
    unit: "kg",
    basis: "total",
  };
}

export function emptyActualExercise(): ActualExerciseDraft {
  return { id: crypto.randomUUID(), name: "", sets: [emptyActualSet()] };
}

const decimal = /^\d+(?:\.\d{1,3})?$/;
const positiveInteger = /^\d+$/;

export function performancePayload(
  activityType: ActivityType,
  draft: PerformanceDraft,
): { performance?: Record<string, unknown>; error?: string } {
  const duration = strictInteger(draft.duration, 1440, "Duration");
  if (duration.error) return duration;
  if (activityType !== "strength") {
    if (draft.distance && !validDecimal(draft.distance, false)) {
      return { error: "Distance must be greater than 0, at most 100000, with up to 3 decimals." };
    }
    return {
      performance: {
        schema_version: 1,
        ...(duration.value ? { duration_minutes: duration.value } : {}),
        ...(draft.distance
          ? { distance: { value: draft.distance, unit: draft.distanceUnit } }
          : {}),
      },
    };
  }
  if (draft.exercises.length > 30)
    return { error: "Actual work may contain at most 30 exercises." };
  let totalSets = 0;
  const exercises = [];
  for (const [exerciseIndex, exercise] of draft.exercises.entries()) {
    const name = exercise.name.trim();
    if (!name) return { error: `Exercise ${exerciseIndex + 1} needs a name.` };
    if (Array.from(name).length > 120) {
      return { error: `Exercise ${exerciseIndex + 1} name must be at most 120 characters.` };
    }
    if (exercise.sets.length > 50) {
      return { error: `Exercise ${exerciseIndex + 1} may contain at most 50 sets.` };
    }
    totalSets += exercise.sets.length;
    const sets = [];
    for (const [setIndex, set] of exercise.sets.entries()) {
      if (!set.reps && !set.load) {
        return { error: `Exercise ${exerciseIndex + 1}, set ${setIndex + 1} needs reps or load.` };
      }
      const reps = strictInteger(set.reps, 1000, "Reps");
      if (reps.error)
        return { error: `Exercise ${exerciseIndex + 1}, set ${setIndex + 1}: ${reps.error}` };
      if (set.load && !validDecimal(set.load, true)) {
        return { error: "Load must be 0 to 100000 with up to 3 decimals." };
      }
      sets.push({
        ...(reps.value ? { reps: reps.value } : {}),
        ...(set.load ? { load: { value: set.load, unit: set.unit, basis: set.basis } } : {}),
      });
    }
    exercises.push({ name, sets });
  }
  if (totalSets > 300) return { error: "Actual work may contain at most 300 sets." };
  return {
    performance: {
      schema_version: 1,
      exercises,
      ...(duration.value ? { duration_minutes: duration.value } : {}),
    },
  };
}

function strictInteger(
  raw: string,
  maximum: number,
  label: string,
): { value?: number; error?: string } {
  if (!raw) return {};
  if (!positiveInteger.test(raw)) return { error: `${label} must be a whole number.` };
  const value = Number(raw);
  if (value < 1 || value > maximum) return { error: `${label} must be from 1 to ${maximum}.` };
  return { value };
}

function validDecimal(raw: string, allowZero: boolean): boolean {
  if (raw.length > 32 || !decimal.test(raw)) return false;
  const [integer, fraction = ""] = raw.split(".");
  const significant = integer.replace(/^0+/, "") || "0";
  if (significant.length > 6 || (significant.length === 6 && significant > "100000")) return false;
  if (significant === "100000" && /[1-9]/.test(fraction)) return false;
  return allowZero || /[1-9]/.test(`${integer}${fraction}`);
}

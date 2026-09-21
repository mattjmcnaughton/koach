import type { ActivityType, WorkoutTemplate } from "../lib/templates";

export interface SetDraft {
  id: number;
  reps: string;
  load: string;
  unit: "kg" | "lb";
  basis: "total" | "per_hand";
}

export interface ExerciseDraft {
  id: number;
  name: string;
  sets: SetDraft[];
}

export interface TemplateDraft {
  name: string;
  activityType: ActivityType;
  exercises: ExerciseDraft[];
  duration: string;
  distance: string;
  distanceUnit: "km" | "mi";
}

let nextDraftId = 0;
const draftId = () => nextDraftId++;

export const emptySet = (): SetDraft => ({
  id: draftId(),
  reps: "",
  load: "",
  unit: "kg",
  basis: "total",
});

export const emptyExercise = (): ExerciseDraft => ({
  id: draftId(),
  name: "",
  sets: [emptySet()],
});

export function initialDraft(template?: WorkoutTemplate): TemplateDraft {
  if (!template) {
    return {
      name: "",
      activityType: "strength",
      exercises: [emptyExercise()],
      duration: "",
      distance: "",
      distanceUnit: "km",
    };
  }
  if (template.activity_type === "strength") {
    const prescription = template.prescription;
    return {
      name: template.name,
      activityType: "strength",
      exercises: prescription.exercises.map((exercise) => ({
        id: draftId(),
        name: exercise.name,
        sets: exercise.sets.map((set) => ({
          id: draftId(),
          reps: set.reps?.toString() ?? "",
          load: set.load?.value ?? "",
          unit: set.load?.unit ?? "kg",
          basis: set.load?.basis ?? "total",
        })),
      })),
      duration: prescription.duration_minutes?.toString() ?? "",
      distance: "",
      distanceUnit: "km",
    };
  }
  const prescription = template.prescription;
  return {
    name: template.name,
    activityType: template.activity_type,
    exercises: [emptyExercise()],
    duration: prescription.duration_minutes?.toString() ?? "",
    distance: prescription.distance?.value ?? "",
    distanceUnit: prescription.distance?.unit ?? "km",
  };
}

export function templateRequest(draft: TemplateDraft) {
  if (draft.activityType === "strength") {
    return {
      name: draft.name,
      activity_type: draft.activityType,
      prescription: {
        schema_version: 1,
        exercises: draft.exercises.map((exercise) => ({
          name: exercise.name,
          sets: exercise.sets.map((set) => ({
            ...(set.reps ? { reps: integer(set.reps, "Reps", 1000) } : {}),
            ...(set.load ? { load: { value: set.load, unit: set.unit, basis: set.basis } } : {}),
          })),
        })),
        ...(draft.duration ? { duration_minutes: integer(draft.duration, "Duration", 1440) } : {}),
      },
    };
  }
  return {
    name: draft.name,
    activity_type: draft.activityType,
    prescription: {
      schema_version: 1,
      ...(draft.duration ? { duration_minutes: integer(draft.duration, "Duration", 1440) } : {}),
      ...(draft.distance ? { distance: { value: draft.distance, unit: draft.distanceUnit } } : {}),
    },
  };
}

function integer(value: string, label: string, maximum: number): number {
  const parsed = Number(value);
  if (!/^\d+$/.test(value) || parsed < 1 || parsed > maximum) {
    throw new Error(`${label} must be a whole number from 1 to ${maximum}`);
  }
  return parsed;
}

export function moveItem<T>(items: T[], index: number, direction: -1 | 1): T[] {
  const target = index + direction;
  if (target < 0 || target >= items.length) return items;
  const reordered = [...items];
  [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
  return reordered;
}

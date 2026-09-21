import type {
  ActivityType,
  OtherPrescription,
  StrengthPrescription,
  WorkoutTemplate,
} from "../lib/templates";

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
    const prescription = template.prescription as StrengthPrescription;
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
  const prescription = template.prescription as OtherPrescription;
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
            ...(set.reps ? { reps: Number.parseInt(set.reps, 10) } : {}),
            ...(set.load ? { load: { value: set.load, unit: set.unit, basis: set.basis } } : {}),
          })),
        })),
        ...(draft.duration ? { duration_minutes: Number.parseInt(draft.duration, 10) } : {}),
      },
    };
  }
  return {
    name: draft.name,
    activity_type: draft.activityType,
    prescription: {
      schema_version: 1,
      ...(draft.duration ? { duration_minutes: Number.parseInt(draft.duration, 10) } : {}),
      ...(draft.distance ? { distance: { value: draft.distance, unit: draft.distanceUnit } } : {}),
    },
  };
}

import { queryOptions } from "@tanstack/react-query";
import { apiFetch } from "./api";
import type { SeasonDetail } from "./seasons";
import { prescriptionSummary } from "./templates";
import type { ActivityType, OtherPrescription, StrengthPrescription } from "./templates";

interface PlannedWorkoutIdentity {
  id: string;
  season_id: string;
  season_name: string;
  template_id: string | null;
  planned_on: string;
  name: string;
}

interface TrainingSessionBase {
  id: string;
  performed_on: string;
  name: string;
  note: string | null;
}

export interface ActualLoad {
  value: string;
  unit: "kg" | "lb";
  basis: "total" | "per_hand";
}

export interface ActualSet {
  reps?: number;
  load?: ActualLoad;
}

export interface ActualExercise {
  name: string;
  sets: ActualSet[];
}

interface StrengthTrainingSession extends TrainingSessionBase {
  activity_type: "strength";
  performance: {
    schema_version: 1;
    exercises: ActualExercise[];
    duration_minutes?: number;
  };
}

interface OtherTrainingSession extends TrainingSessionBase {
  activity_type: Exclude<ActivityType, "strength">;
  performance: {
    schema_version: 1;
    duration_minutes?: number;
    distance?: { value: string; unit: "km" | "mi" };
  };
}

export type TrainingSession = StrengthTrainingSession | OtherTrainingSession;

export type UnplannedTrainingSession = TrainingSession & {
  season_id: string;
  season_name: string;
};

export interface StrengthPlannedWorkout extends PlannedWorkoutIdentity {
  activity_type: "strength";
  prescription: StrengthPrescription;
}

export interface OtherPlannedWorkout extends PlannedWorkoutIdentity {
  activity_type: Exclude<ActivityType, "strength">;
  prescription: OtherPrescription;
}

type UnrecordedState = {
  outcome: null;
  outcome_note: null;
  actual_session: null;
};

type SkippedState = {
  outcome: "skipped";
  outcome_note: string | null;
  actual_session: null;
};

type SessionRecordedState = {
  outcome: "completed" | "partial" | "replaced";
  outcome_note: null;
  actual_session: TrainingSession;
};

type WorkoutPlan = StrengthPlannedWorkout | OtherPlannedWorkout;
export type RecordedWorkoutState = SkippedState | SessionRecordedState;
export type PlannedWorkout = WorkoutPlan & (UnrecordedState | RecordedWorkoutState);
export type RecordedPlannedWorkout = WorkoutPlan & RecordedWorkoutState;

export interface PlannedRest {
  id: string;
  season_id: string;
  season_name: string;
  planned_on: string;
}

export interface ScheduleDay {
  date: string;
  planned_workouts: PlannedWorkout[];
  planned_rest: PlannedRest | null;
  unplanned_sessions: UnplannedTrainingSession[];
}

export interface Today {
  local_date: string;
  current_season: SeasonDetail | null;
  day: ScheduleDay;
}

export interface Week {
  starts_on: string;
  ends_on: string;
  current_season: SeasonDetail | null;
  days: ScheduleDay[];
}

export type PlannedHistoryEntry = {
  kind: "planned";
  effective_on: string;
  workout: RecordedPlannedWorkout;
};

export type UnplannedHistoryEntry = {
  kind: "unplanned";
  effective_on: string;
  session: UnplannedTrainingSession;
};

export type HistoryEntry = PlannedHistoryEntry | UnplannedHistoryEntry;

export interface TrainingHistory {
  entries: HistoryEntry[];
}

export const scheduleKeys = {
  all: ["schedule"] as const,
  today: ["schedule", "today"] as const,
  week: (startsOn?: string) => ["schedule", "week", startsOn ?? "local-today"] as const,
  history: (seasonId?: string) => ["schedule", "history", seasonId ?? "all"] as const,
};

export const todayQueryOptions = queryOptions({
  queryKey: scheduleKeys.today,
  queryFn: () => apiFetch<Today>("/api/v1/today"),
});

export function weekQueryOptions(startsOn?: string) {
  const query = startsOn ? `?starts_on=${startsOn}` : "";
  return queryOptions({
    queryKey: scheduleKeys.week(startsOn),
    queryFn: () => apiFetch<Week>(`/api/v1/week${query}`),
  });
}

export function historyQueryOptions(seasonId?: string) {
  const query = seasonId ? `?season_id=${seasonId}` : "";
  return queryOptions({
    queryKey: scheduleKeys.history(seasonId),
    queryFn: () => apiFetch<TrainingHistory>(`/api/v1/history${query}`),
  });
}

export function addDays(isoDate: string, amount: number): string {
  let [year, month, day] = isoDate.split("-").map(Number);
  day += amount;
  while (day > daysInMonth(year, month)) {
    day -= daysInMonth(year, month);
    month += 1;
    if (month === 13) {
      month = 1;
      year += 1;
    }
  }
  while (day < 1) {
    month -= 1;
    if (month === 0) {
      month = 12;
      year -= 1;
    }
    day += daysInMonth(year, month);
  }
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function daysInMonth(year: number, month: number): number {
  if (month === 2) return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0) ? 29 : 28;
  return [4, 6, 9, 11].includes(month) ? 30 : 31;
}

export function planSummary(plan: PlannedWorkout): string {
  return prescriptionSummary(plan, "Targets left open");
}

import { queryOptions } from "@tanstack/react-query";
import { apiFetch } from "./api";

export type ActivityType = "strength" | "run" | "ride" | "ruck" | "walk" | "other";

export interface Load {
  value: string;
  unit: "kg" | "lb";
  basis: "total" | "per_hand";
}

export interface PrescriptionSet {
  reps?: number;
  load?: Load;
}

export interface StrengthPrescription {
  schema_version: 1;
  exercises: Array<{ name: string; sets: PrescriptionSet[] }>;
  duration_minutes?: number;
}

export interface OtherPrescription {
  schema_version: 1;
  duration_minutes?: number;
  distance?: { value: string; unit: "km" | "mi" };
}

export interface WorkoutTemplate {
  id: string;
  name: string;
  activity_type: ActivityType;
  prescription: StrengthPrescription | OtherPrescription;
  archived_at: string | null;
}

export const templateKeys = {
  all: ["templates"] as const,
  list: (includeArchived: boolean) => ["templates", "list", includeArchived] as const,
  detail: (templateId: string) => ["templates", "detail", templateId] as const,
};

export function templatesQueryOptions(includeArchived: boolean) {
  const suffix = includeArchived ? "?include_archived=true" : "";
  return queryOptions({
    queryKey: templateKeys.list(includeArchived),
    queryFn: () => apiFetch<WorkoutTemplate[]>(`/api/v1/templates${suffix}`),
  });
}

export function templateQueryOptions(templateId: string) {
  return queryOptions({
    queryKey: templateKeys.detail(templateId),
    queryFn: () => apiFetch<WorkoutTemplate>(`/api/v1/templates/${templateId}`),
  });
}

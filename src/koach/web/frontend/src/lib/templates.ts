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

interface TemplateBase {
  id: string;
  name: string;
  archived_at: string | null;
}

export interface StrengthTemplate extends TemplateBase {
  activity_type: "strength";
  prescription: StrengthPrescription;
}

export interface OtherTemplate extends TemplateBase {
  activity_type: Exclude<ActivityType, "strength">;
  prescription: OtherPrescription;
}

export type WorkoutTemplate = StrengthTemplate | OtherTemplate;

export function templateSummary(template: WorkoutTemplate): string {
  if (template.activity_type === "strength") {
    const count = template.prescription.exercises.length;
    return `${count} exercise${count === 1 ? "" : "s"}`;
  }
  const parts = [
    template.prescription.duration_minutes ? `${template.prescription.duration_minutes} min` : "",
    template.prescription.distance
      ? `${template.prescription.distance.value} ${template.prescription.distance.unit}`
      : "",
  ].filter(Boolean);
  return parts.join(" · ") || "Targets set during planning";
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

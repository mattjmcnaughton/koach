import { displayNumber } from "@/features/log/measurements";
import type { ApiResult } from "@/lib/api";

export type Profile = ApiResult<"/api/profile">;
export type CalorieTarget = ApiResult<"/api/calorie-target">;
export type ActivityLevel = NonNullable<Profile["activity_level"]>;
export type Sex = NonNullable<Profile["sex"]>;
type Units = Profile["units"];

const CM_PER_IN = 2.54;

// The five levels and their factors (R2 TDD 5.1, Q3 default, awaiting Matt).
export const activityLevels: { value: ActivityLevel; label: string; line: string }[] = [
  { value: "sedentary", label: "Sedentary", line: "Little or no exercise" },
  { value: "lightly_active", label: "Lightly active", line: "Exercise 1–3 days a week" },
  {
    value: "moderately_active",
    label: "Moderately active",
    line: "Exercise 3–5 days a week",
  },
  { value: "very_active", label: "Very active", line: "Hard exercise 6–7 days a week" },
  { value: "extra_active", label: "Extra active", line: "Hard daily exercise or a physical job" },
];

export function activityLabel(level: ActivityLevel): string {
  return activityLevels.find((l) => l.value === level)?.label ?? level;
}

/** The day before `today` (YYYY-MM-DD): the latest birth date Koach takes. */
export function dayBefore(today: string): string {
  const [y, m, d] = today.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d - 1)).toISOString().slice(0, 10);
}

/** The calorie inputs as the form holds them: strings, "" for not set. */
export interface CalorieDraft {
  birth_date: string;
  sex: Sex | "";
  height_cm: string;
  height_ft: string;
  height_in: string;
  activity_level: ActivityLevel | "";
  calorie_aim: string;
}

/** A stored height in feet and inches, inches to a tenth: 180.34 cm is 5 ft 11 in. */
export function feetAndInches(cm: string): { ft: string; in: string } {
  const total = Math.round((Number(cm) / CM_PER_IN) * 10) / 10;
  let ft = Math.floor(total / 12);
  let inches = Math.round((total - ft * 12) * 10) / 10;
  if (inches >= 12) {
    ft += 1;
    inches -= 12;
  }
  return { ft: String(ft), in: String(inches) };
}

export function draftOf(profile: Profile): CalorieDraft {
  const height = profile.height_cm == null ? null : feetAndInches(profile.height_cm);
  return {
    birth_date: profile.birth_date ?? "",
    sex: profile.sex ?? "",
    height_cm: profile.height_cm == null ? "" : String(Number(profile.height_cm)),
    height_ft: height?.ft ?? "",
    height_in: height?.in ?? "",
    activity_level: profile.activity_level ?? "",
    calorie_aim: profile.calorie_aim == null ? "" : String(profile.calorie_aim),
  };
}

type Height = { value: string; unit: "cm" | "in" } | null;

/**
 * The height to send, or undefined while it is unchanged. US units send inches,
 * which the server keeps in cm exactly (5 ft 11 in is 71 in, 180.34 cm).
 */
export function heightChange(
  draft: CalorieDraft,
  saved: CalorieDraft,
  units: Units,
): Height | undefined | "invalid" {
  if (units === "metric") {
    if (draft.height_cm === saved.height_cm) return undefined;
    if (draft.height_cm.trim() === "") return null;
    const cm = Number(draft.height_cm);
    return Number.isFinite(cm) && cm > 0
      ? { value: draft.height_cm.trim(), unit: "cm" }
      : "invalid";
  }
  if (draft.height_ft === saved.height_ft && draft.height_in === saved.height_in) return undefined;
  if (draft.height_ft.trim() === "" && draft.height_in.trim() === "") return null;
  const ft = Number(draft.height_ft || "0");
  const inches = Number(draft.height_in || "0");
  if (!Number.isInteger(ft) || ft < 0 || !Number.isFinite(inches) || inches < 0) {
    return "invalid";
  }
  // Tenths of an inch, summed as integers so no float creeps into what is sent.
  const tenths = ft * 120 + Math.round(inches * 10);
  if (tenths <= 0) return "invalid";
  return { value: String(tenths / 10), unit: "in" };
}

/** The calorie aim to send: a whole number of kcal, null when cleared. */
export function aimValue(text: string): number | null | "invalid" {
  const cleaned = text
    .trim()
    .replace(/^[\u2212\u2013]/, "-")
    .replace(/^\+/, "");
  if (cleaned === "") return null;
  if (!/^-?\d+$/.test(cleaned)) return "invalid";
  const aim = Number(cleaned);
  return aim >= -2000 && aim <= 2000 ? aim : "invalid";
}

/** "2,700" */
export function kcal(value: number): string {
  return value.toLocaleString("en-US");
}

/** A metric number for the calculation's lines: "80", "180.34", "1,757.13". */
export function plain(value: string | null | undefined, digits = 2): string {
  return Number(value ?? 0).toLocaleString("en-US", { maximumFractionDigits: digits });
}

/** The weight in the person's units, after the kg the formula uses. */
export function weightAside(kg: string, units: Units): string {
  if (units === "metric") return "";
  return ` (${displayNumber(kg, "lb").toLocaleString("en-US")} lb)`;
}

/** The target an adopted value takes: the direction in force, or about ± 150 (Q6). */
export function adoptedLine(habit: CalorieTarget["habits"][number], value: number): string {
  const target = habit.target;
  const amount = kcal(value);
  if (target?.value == null || target.direction == null) return `about ${amount} ± 150 kcal`;
  if (target.direction === "about") {
    return `about ${amount} ± ${kcal(Number(target.tolerance ?? 0))} kcal`;
  }
  return `${target.direction === "at_most" ? "at most" : "at least"} ${amount} kcal`;
}

/** Whether a habit's target in force today already is the suggested one. */
export function alreadyAdopted(habit: CalorieTarget["habits"][number], value: number): boolean {
  return habit.target?.value != null && Number(habit.target.value) === value;
}

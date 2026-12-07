import { type ApiResult, apiFetch } from "@/lib/api";

export type Entry = ApiResult<"/api/entries">["entries"][number];
export type MeasurementKind = NonNullable<Entry["measurement"]>["kind"];
export type Units = ApiResult<"/api/profile">["units"];
export type MeasurementUnit = "count" | "h" | "kg" | "lb";

export const KG_PER_LB = 0.45359237;

export const kindLabels: Record<MeasurementKind, string> = {
  steps: "Steps",
  sleep: "Sleep",
  body_weight: "Body weight",
};

/** The unit the person types and reads a kind in, from their profile's units. */
export function unitFor(kind: MeasurementKind, units: Units): MeasurementUnit {
  if (kind === "steps") return "count";
  if (kind === "sleep") return "h";
  return units === "us" ? "lb" : "kg";
}

/** How each unit reads after a number: "8,200 steps", "7.5 h", "185.4 lb". */
export const unitText: Record<MeasurementUnit, string> = {
  count: "steps",
  h: "h",
  kg: "kg",
  lb: "lb",
};

/**
 * A stored metric value in the person's unit, rounded for display only (D9):
 * the float never goes back to the server.
 */
export function displayNumber(metric: string, unit: MeasurementUnit): number {
  const value = Number(metric);
  if (unit === "lb") return Math.round((value / KG_PER_LB) * 10) / 10;
  if (unit === "count") return Math.round(value);
  return Math.round(value * 100) / 100;
}

/** "8,200 steps", "≈ 185.4 lb", "7.5 h", or "—" when no value is known (1.1). */
export function formatValue(entry: Entry, units: Units): string {
  const m = entry.measurement;
  if (m?.value == null) return "—";
  const unit = unitFor(m.kind, units);
  const number = displayNumber(m.value, unit).toLocaleString("en-US", {
    maximumFractionDigits: 2,
  });
  const text = `${number} ${unitText[unit]}`;
  return m.estimated.includes("value") ? `≈ ${text}` : text;
}

/** Today's date in the profile's time zone, as YYYY-MM-DD (constitution 6.1). */
export function todayIn(timeZone: string, now = new Date()): string {
  // en-CA formats as YYYY-MM-DD.
  return new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
}

/** Newest first: a timed entry by its time, untimed ones by when they were saved. */
export function newestFirst(entries: Entry[]): Entry[] {
  return [...entries].sort((a, b) => {
    const at = a.local_time ?? "";
    const bt = b.local_time ?? "";
    if (at !== bt) return bt.localeCompare(at);
    return b.created_at.localeCompare(a.created_at);
  });
}

/** Newest first by date, and within a day as newestFirst orders it. */
export function newestFirstByDate(entries: Entry[]): Entry[] {
  // The sort is stable, so entries of one day keep newestFirst's order.
  return newestFirst(entries).sort((a, b) => b.local_date.localeCompare(a.local_date));
}

/** How many body weights You's list shows. */
export const WEIGHTS_SHOWN = 5;

/**
 * The newest body weights in the year up to `today`, the longest span
 * /api/entries returns, newest first. The server sends only those You shows,
 * not the year's whole log.
 */
export function bodyWeightsQuery(today: string) {
  const day = new Date(`${today}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - 365);
  const from = day.toISOString().slice(0, 10);
  const query = {
    from,
    to: today,
    measurement_kind: "body_weight",
    limit: String(WEIGHTS_SHOWN),
  };
  return {
    queryKey: ["entries", query],
    queryFn: () => apiFetch("/api/entries", { query }),
    select: (data: { entries: Entry[] }) => newestFirstByDate(data.entries),
  };
}

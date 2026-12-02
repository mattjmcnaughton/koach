import { KG_PER_LB } from "@/features/log/measurements";
import { clock, shortDate } from "@/features/season/format";
import type { ApiResult } from "@/lib/api";

// A chart series as /api/series returns it (T87), and as T86 stores it on a
// tool call's reply: values are metric decimal strings in `unit`. Everything
// here is pure, so the app's charts and the agent's draw one way.

export type Series = ApiResult<"/api/series">;
export type SeriesPoint = Series["points"][number];
export type { Units } from "@/features/season/format";
import type { Units } from "@/features/season/format";

const METRES_PER_MILE = 1609.344;

/** A metric value in the person's units, for drawing (D9: rounding is display only). */
export function shown(series: Pick<Series, "unit">, value: string, units: Units): number {
  const v = Number(value);
  if (series.unit === "kg" && units === "us") return v / KG_PER_LB;
  if (series.unit === "s_per_km" && units === "us") return (v * METRES_PER_MILE) / 1000;
  return v;
}

/** The unit as words after a number: "lb", "/mi", "kcal", "" for a plain count. */
export function unitLabel(series: Pick<Series, "unit" | "kind">, units: Units): string {
  switch (series.unit) {
    case "kg":
      return units === "us" ? "lb" : "kg";
    case "s_per_km":
      return units === "us" ? "/mi" : "/km";
    case "count":
      return series.kind === "sessions" ? "sessions" : "";
    default:
      return series.unit ?? "";
  }
}

/** A drawn value as text: "245 lb", "7:54/mi", "1,850 kcal", "3". */
export function valueText(
  series: Pick<Series, "unit" | "kind">,
  value: number,
  units: Units,
): string {
  if (series.unit === "s_per_km") return `${clock(value)}${unitLabel(series, units)}`;
  const digits = series.unit === "kg" || series.unit === "h" ? 1 : 0;
  const n = value.toLocaleString("en-US", { maximumFractionDigits: digits });
  const unit = unitLabel(series, units);
  return unit ? `${n} ${unit}` : n;
}

/** A pace is better lower, so its axis runs the other way: faster is higher. */
export function lowerIsBetter(series: Pick<Series, "unit" | "direction">): boolean {
  return series.unit === "s_per_km" || series.direction === "at_most";
}

/** "No readings since 29 Nov": unknown is never a zero line (1.1). */
export function emptyText(series: Pick<Series, "start">): string {
  return `No readings since ${shortDate(series.start)}`;
}

/** A habit's streak in words, or null without one: "Streak · 4 days", "Streak · 0 weeks". */
export function streakText(series: Pick<Series, "streak" | "habit_period">): string | null {
  if (series.streak == null || series.habit_period == null) return null;
  const unit = series.habit_period === "day" ? "day" : "week";
  return `Streak · ${series.streak} ${unit}${series.streak === 1 ? "" : "s"}`;
}
// The habit row on Season shows the same words (SystemCard).

/**
 * The chart in one line, for everyone and first for screen readers:
 * "Squat 140 kg × 5: best 105 kg on 1 Dec, from 29 Nov. Goal 140 kg."
 */
export function summary(series: Series, units: Units): string {
  const title = series.title ?? "Chart";
  const goal =
    series.threshold == null
      ? ""
      : series.threshold_high != null
        ? ` Goal ${valueText(series, shown(series, series.threshold, units), units)} to ${valueText(series, shown(series, series.threshold_high, units), units)}.`
        : ` Goal ${valueText(series, shown(series, series.threshold, units), units)}.`;
  const streak = streakText(series);
  const tail = `${goal}${streak ? ` ${streak.replace(" ·", ":")}.` : ""}`;
  if (series.points.length === 0)
    return `${title}: no readings since ${shortDate(series.start)}.${tail}`;
  if (series.period === "week") {
    const last = series.points[series.points.length - 1];
    const target = last.target == null ? "" : ` of ${Number(last.target)}`;
    return `${title}: ${Number(last.value)}${target} the week of ${shortDate(last.on)}.${tail}`;
  }
  const latest = series.points[series.points.length - 1];
  const latestText = valueText(series, shown(series, latest.value, units), units);
  // A state (keep) goal, body weight and a nutrient have no "best": only how
  // they stand now.
  if (series.goal_kind === "keep" || series.kind === "body_weight" || series.kind === "nutrient") {
    return `${title}: latest ${latestText} on ${shortDate(latest.on)}, from ${shortDate(series.start)}.${tail}`;
  }
  const values = series.points.map((p) => shown(series, p.value, units));
  const pick = lowerIsBetter(series) ? Math.min(...values) : Math.max(...values);
  const best = series.points[values.indexOf(pick)];
  const bestPart = `best ${valueText(series, pick, units)} on ${shortDate(best.on)}`;
  const latestPart = latest === best ? "" : `, latest ${latestText} on ${shortDate(latest.on)}`;
  return `${title}: ${bestPart}${latestPart}, from ${shortDate(series.start)}.${tail}`;
}

/** Days from `a` to `b`, both ISO dates. */
export function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 86_400_000);
}

/**
 * A line's runs: consecutive days join, and a day with no reading breaks the
 * line, so a gap is drawn as a gap, never bridged (1.1).
 */
export function runs(points: SeriesPoint[]): SeriesPoint[][] {
  const found: SeriesPoint[][] = [];
  for (const p of points) {
    const run = found[found.length - 1];
    const prev = run?.[run.length - 1];
    if (prev && daysBetween(prev.on, p.on) === 1) run.push(p);
    else found.push([p]);
  }
  return found;
}

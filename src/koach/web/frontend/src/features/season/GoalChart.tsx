import { Chart } from "@/features/charts/Chart";
import { useSeries } from "@/features/charts/useSeries";
import type { GoalView } from "./GoalCard";
import type { Units } from "./format";

/**
 * A goal's progress (T87): the reading since the day it counts from, with its
 * threshold or band, its time axis running on to the season's end. Season
 * reads every goal's series in one request, so a card never waits for it.
 */
export function GoalChart({ view, compact = false }: { view: GoalView; compact?: boolean }) {
  if (!view.series) {
    return <div className={compact ? "h-16" : "h-44"} aria-hidden="true" />;
  }
  return (
    <Chart
      series={view.series}
      units={view.units}
      compact={compact}
      until={view.until}
      step={view.goal.reads === "personal_record"}
    />
  );
}

/**
 * A habit's weekly hits against its target (T87), led by its streak as the
 * sheet's number. The streak skips off days; a break is just the new count.
 */
export function HabitChart({ habitId, units }: { habitId: string; units: Units }) {
  const series = useSeries({ kind: "habit", habit_id: habitId });
  if (!series.data) return <div className="h-60" aria-hidden="true" />;
  const { streak, habit_period } = series.data;
  const unit = habit_period === "week" ? "week" : "day";
  return (
    <div className="space-y-3">
      {streak != null && (
        <p className="flex items-baseline gap-2 tabular-nums">
          <span
            className={`text-3xl font-semibold tracking-tight ${streak > 0 ? "text-pine-strong" : "text-faint"}`}
          >
            {streak} {unit}
            {streak === 1 ? "" : "s"}
          </span>
          <span className="text-sm text-muted">streak</span>
        </p>
      )}
      {/* The streak leads above, so the chart doesn't say it again. */}
      <Chart series={{ ...series.data, streak: null }} units={units} />
    </div>
  );
}

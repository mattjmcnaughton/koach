import { Chart } from "@/features/charts/Chart";
import type { Series } from "@/features/charts/series";
import { useSeries } from "@/features/charts/useSeries";
import { type Goal, type Units, shortDate } from "./format";
import { Sheet } from "./ui";

/**
 * A goal's progress on its card (T87): the reading since the day it counts
 * from, with its threshold. Tapping it opens the full chart. Season reads
 * every goal's series in one request, so the card never waits for it.
 */
export function GoalChartPreview({
  goal,
  series,
  units,
  onOpen,
}: {
  goal: Goal;
  /** Undefined until Season's goal series are read. */
  series: Series | undefined;
  units: Units;
  onOpen: () => void;
}) {
  if (!series) return <div className="mt-2 h-16" aria-hidden="true" />;
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`Chart for ${goal.title}`}
      className="mt-2 block w-full rounded-2xl px-1 py-1 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
    >
      <Chart series={series} units={units} compact />
    </button>
  );
}

/** The goal's full chart, in a sheet that only closes (T87). */
export function GoalChartSheet({
  goal,
  series,
  units,
  onClose,
}: {
  goal: Goal;
  series: Series;
  units: Units;
  onClose: () => void;
}) {
  return (
    <Sheet
      title={goal.title}
      busy={false}
      error={null}
      submitLabel="Close"
      onSubmit={onClose}
      onClose={onClose}
      closeOnly
    >
      <p className="-mt-2 text-xs text-muted">Counts from {shortDate(goal.started_on)}</p>
      <Chart series={series} units={units} />
    </Sheet>
  );
}

/** A habit's weekly hits against its target, with its streak (T87). */
export function HabitChart({ habitId, units }: { habitId: string; units: Units }) {
  const series = useSeries({ kind: "habit", habit_id: habitId });
  if (!series.data) return null;
  return (
    <div className="rounded-2xl bg-cream p-3">
      <Chart series={series.data} units={units} />
    </div>
  );
}

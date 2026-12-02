import { Chart } from "@/features/charts/Chart";
import type { Units } from "@/features/charts/series";
import { shortDate } from "@/features/season/format";
import type { ShownChart } from "./conversation";
import "./conversation.css";

/**
 * A chart the agent showed with `show_chart` (T86), under its words. The
 * series is the one the server read from the log when it was shown, kept on
 * the tool call, so a later look shows it as it was, labelled with that day.
 */
export function ChartCard({ series, units }: { series: ShownChart; units: Units }) {
  const title = series.title ?? "Chart";
  return (
    <section className="chart-card" aria-label={`Chart: ${title}`}>
      <div className="mb-1.5 flex items-baseline justify-between gap-3">
        <p className="min-w-0 truncate text-sm font-semibold">{title}</p>
        <p className="shrink-0 text-xs text-faint">As of {shortDate(series.today)}</p>
      </div>
      <Chart series={series} units={units} />
    </section>
  );
}

import { shortDate } from "@/features/season/format";
import { addDays, weekStart } from "@/features/week/dates";
import { useId } from "react";
import {
  type Series,
  type Units,
  daysBetween,
  emptyText,
  lowerIsBetter,
  runs,
  shown,
  streakText,
  summary,
  valueText,
} from "./series";

// One in-house chart in Koach's tokens (T87, plan 4.6): no chart library.
// A line for values over time, with the goal's threshold dashed or a keep
// goal's band; bars for counts per week, each with its own target. Every
// chart has a one-line summary, and a table for screen readers. A day with
// no reading is a gap, never a zero, and nothing is ever red (design.md).
// T86 draws the agent's chart cards with this same component.

const W = 320;

type Box = { left: number; right: number; top: number; bottom: number; height: number };

function box(compact: boolean): Box {
  return compact
    ? { left: 4, right: 4, top: 6, bottom: 6, height: 64 }
    : { left: 46, right: 10, top: 10, bottom: 22, height: 176 };
}

/** Round numbers for the y axis: 3 ticks inside the domain. */
function ticks(lo: number, hi: number): number[] {
  const step = (hi - lo) / 2;
  return [lo, lo + step, hi];
}

export function Chart({
  series,
  units,
  compact = false,
  until,
  step = false,
}: {
  series: Series;
  units: Units;
  /** The small chart on a card: no axes, no summary line. */
  compact?: boolean;
  /**
   * Run the time axis on to this day, such as the season's last, with a rule
   * at today, so a line shows how much of the time is gone (mock 4).
   */
  until?: string;
  /**
   * A best so far, such as a personal record: it holds from one reading to the
   * next and on to today, so the line steps instead of joining (A6).
   */
  step?: boolean;
}) {
  const titleId = useId();
  const text = summary(series, units);
  const streak = streakText(series);
  return (
    <figure className="m-0" aria-labelledby={titleId}>
      {!compact && streak && (
        <p className="mb-1 text-sm font-semibold text-pine-strong tabular-nums">{streak}</p>
      )}
      {series.points.length === 0 ? (
        <div
          className={`grid place-items-center rounded-2xl bg-stone-soft text-xs text-muted ${compact ? "h-16" : "h-44"}`}
          aria-hidden="true"
        >
          {emptyText(series)}
        </div>
      ) : series.period === "week" ? (
        <Bars series={series} units={units} compact={compact} />
      ) : (
        <Line series={series} units={units} compact={compact} until={until} step={step} />
      )}
      <figcaption id={titleId} className={compact ? "sr-only" : "mt-2 text-sm text-muted"}>
        {text}
      </figcaption>
      <table className="sr-only">
        <caption>{series.title ?? "Readings"}</caption>
        <thead>
          <tr>
            <th scope="col">{series.period === "week" ? "Week of" : "Day"}</th>
            <th scope="col">Value</th>
            {series.period === "week" && <th scope="col">Target</th>}
          </tr>
        </thead>
        <tbody>
          {series.points.map((p) => (
            <tr key={p.on}>
              <td>{shortDate(p.on)}</td>
              <td>
                {p.estimated ? "about " : ""}
                {valueText(series, shown(series, p.value, units), units)}
                {p.incomplete ? " or more" : ""}
              </td>
              {series.period === "week" && <td>{p.target == null ? "none" : Number(p.target)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

/**
 * The latest reading draws full size. On a card, or among many readings in a
 * full chart, the rest draw small so the line still reads.
 */
function pointRadius(compact: boolean, last: boolean, n: number): number {
  if (last) return 3.5;
  if (compact) return 2.5;
  return n > 20 ? 2.25 : 3.5;
}

function Line({
  series,
  units,
  compact,
  until,
  step,
}: { series: Series; units: Units; compact: boolean; until?: string; step: boolean }) {
  const b = box(compact);
  const end = until && until > series.end ? until : series.end;
  const span = Math.max(1, daysBetween(series.start, end));
  const values = series.points.map((p) => shown(series, p.value, units));
  const lines = [series.threshold, series.threshold_high]
    .filter((v): v is string => v != null)
    .map((v) => shown(series, v, units));
  let lo = Math.min(...values, ...lines);
  let hi = Math.max(...values, ...lines);
  const pad = (hi - lo) * 0.12 || Math.abs(hi) * 0.05 || 1;
  lo -= pad;
  hi += pad;
  const flip = lowerIsBetter(series);
  // A card's small line joins every reading into one trend; the full chart
  // keeps each unrecorded day a dotted gap (1.1).
  const segments = step ? [] : compact ? [series.points] : runs(series.points);
  const x = (on: string) =>
    b.left + ((W - b.left - b.right) * daysBetween(series.start, on)) / span;
  const y = (v: number) => {
    const t = (v - lo) / (hi - lo);
    const inner = b.height - b.top - b.bottom;
    return flip ? b.top + t * inner : b.height - b.bottom - t * inner;
  };
  const band =
    series.threshold != null && series.threshold_high != null
      ? [shown(series, series.threshold, units), shown(series, series.threshold_high, units)]
      : null;
  return (
    <svg
      viewBox={`0 0 ${W} ${b.height}`}
      className="block h-auto w-full overflow-visible"
      aria-hidden="true"
    >
      {!compact &&
        ticks(lo + pad, hi - pad).map((t) => (
          <g key={t}>
            <line x1={b.left} x2={W - b.right} y1={y(t)} y2={y(t)} stroke="var(--color-line)" />
            <text
              x={b.left - 6}
              y={y(t)}
              textAnchor="end"
              dominantBaseline="middle"
              className="fill-muted text-[11px] font-medium tabular-nums"
            >
              {valueText(series, t, units)}
            </text>
          </g>
        ))}
      {band && (
        <rect
          x={b.left}
          width={W - b.left - b.right}
          y={Math.min(y(band[0]), y(band[1]))}
          height={Math.abs(y(band[1]) - y(band[0]))}
          fill="var(--color-pine-soft)"
        />
      )}
      {!band &&
        lines.map((v) => (
          <line
            key={v}
            data-testid="threshold"
            x1={b.left}
            x2={W - b.right}
            y1={y(v)}
            y2={y(v)}
            stroke="var(--color-muted)"
            strokeDasharray="4 4"
            strokeWidth={1.25}
          />
        ))}
      {end !== series.end && series.today < end && (
        <line
          data-testid="today"
          x1={x(series.today)}
          x2={x(series.today)}
          y1={b.top - 4}
          y2={b.height - b.bottom}
          stroke="var(--color-line-strong)"
        />
      )}
      {/* Days with no reading between two readings: a faint dotted join, so
          the gap reads as a gap and never as a value (1.1). */}
      {step && (
        <path
          data-testid="step"
          fill="none"
          stroke="var(--color-chart)"
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
          d={series.points
            .map((p, i) => {
              const px = x(p.on).toFixed(1);
              const py = y(shown(series, p.value, units)).toFixed(1);
              return i === 0 ? `M${px} ${py}` : `H${px}V${py}`;
            })
            // On to the series' last day: today, or the day before a removed goal ended.
            .concat(`H${x(series.end).toFixed(1)}`)
            .join("")}
        />
      )}
      {segments.map((run, i, all) => {
        const next = all[i + 1]?.[0];
        if (!next) return null;
        const from = run[run.length - 1];
        return (
          <line
            key={`gap-${from.on}`}
            data-testid="gap"
            x1={x(from.on)}
            y1={y(shown(series, from.value, units))}
            x2={x(next.on)}
            y2={y(shown(series, next.value, units))}
            stroke="var(--color-chart)"
            strokeOpacity={0.45}
            strokeDasharray="1 4"
            strokeLinecap="round"
            strokeWidth={1.5}
          />
        );
      })}
      {segments.map((run) =>
        run.length > 1 ? (
          <polyline
            key={run[0].on}
            fill="none"
            stroke="var(--color-chart)"
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
            points={run.map((p) => `${x(p.on)},${y(shown(series, p.value, units))}`).join(" ")}
          />
        ) : null,
      )}
      {series.points.map((p, i, all) => {
        const v = shown(series, p.value, units);
        const last = i === all.length - 1;
        // A small chart with a dense line marks only its latest reading; a few
        // readings, or a keep band, show every one (mock 4).
        if (compact && !last && !band && all.length > 12) return null;
        // On a card, a reading outside its band is honey, never red (design.md).
        const outside = compact && band && (v < Math.min(...band) || v > Math.max(...band));
        const colour = outside ? "var(--color-honey)" : "var(--color-chart)";
        return (
          <circle
            key={p.on}
            data-testid="point"
            cx={x(p.on)}
            cy={y(v)}
            r={pointRadius(compact, last, all.length)}
            // An estimate is a hollow point (design.md: ≈ is never a colour).
            fill={p.estimated ? "var(--color-card)" : colour}
            stroke={compact && !p.estimated ? "var(--color-card)" : colour}
            strokeWidth={1.5}
          />
        );
      })}
      {!compact && (
        <>
          <text x={b.left} y={b.height - 4} className="fill-muted text-[11px] font-medium">
            {shortDate(series.start)}
          </text>
          <text
            x={W - b.right}
            y={b.height - 4}
            textAnchor="end"
            className="fill-muted text-[11px] font-medium"
          >
            {shortDate(end)}
          </text>
        </>
      )}
    </svg>
  );
}

function Bars({ series, units, compact }: { series: Series; units: Units; compact: boolean }) {
  const b = box(compact);
  const first = weekStart(series.start);
  const weeks = Math.max(1, Math.floor(daysBetween(first, series.end) / 7) + 1);
  const values = series.points.map((p) => shown(series, p.value, units));
  const targets = series.points
    .map((p) => p.target)
    .filter((t): t is string => t != null)
    .map((t) => shown(series, t, units));
  const hi = Math.max(...values, ...targets, 1) * 1.1;
  const inner = b.height - b.top - b.bottom;
  const slot = (W - b.left - b.right) / weeks;
  const width = Math.min(28, slot * 0.6);
  const y = (v: number) => b.height - b.bottom - (v / hi) * inner;
  const xOf = (on: string) => b.left + slot * Math.floor(daysBetween(first, on) / 7) + slot / 2;
  return (
    <svg viewBox={`0 0 ${W} ${b.height}`} className="block h-auto w-full" aria-hidden="true">
      <line x1={b.left} x2={W - b.right} y1={y(0)} y2={y(0)} stroke="var(--color-line-strong)" />
      {series.points.map((p) => {
        const v = shown(series, p.value, units);
        const target = p.target == null ? null : shown(series, p.target, units);
        // The server judges each bar by the habit's own rule, so an "at most"
        // limit reads the right way round.
        const met = p.reached !== false;
        const cx = xOf(p.on);
        return (
          <g key={p.on}>
            <rect
              data-testid="bar"
              x={cx - width / 2}
              width={width}
              y={y(v)}
              height={Math.max(0, y(0) - y(v))}
              rx={3}
              // Short of its target is a quieter bar, never red (design.md).
              fill={met ? "var(--color-chart)" : "var(--color-sage-soft)"}
              stroke={met ? "none" : "var(--color-sage)"}
              strokeWidth={1}
            />
            {target != null && (
              <line
                data-testid="target"
                x1={cx - width / 2 - 4}
                x2={cx + width / 2 + 4}
                y1={y(target)}
                y2={y(target)}
                stroke="var(--color-ink)"
                strokeDasharray="3 3"
                strokeWidth={1.25}
              />
            )}
            {!compact && (
              <text
                x={cx}
                y={y(v) - 4}
                textAnchor="middle"
                className="fill-ink text-[11px] font-semibold tabular-nums"
              >
                {Number(p.value).toLocaleString("en-US", { maximumFractionDigits: 1 })}
              </text>
            )}
          </g>
        );
      })}
      {!compact &&
        Array.from({ length: weeks }, (_, i) => {
          const on = addDays(first, i * 7);
          // Label every week on a short span, then about four.
          if (weeks > 6 && i % Math.ceil(weeks / 4) !== 0) return null;
          return (
            <text
              key={on}
              x={b.left + slot * i + slot / 2}
              y={b.height - 6}
              textAnchor="middle"
              className="fill-muted text-[11px] font-medium"
            >
              {shortDate(on)}
            </text>
          );
        })}
    </svg>
  );
}

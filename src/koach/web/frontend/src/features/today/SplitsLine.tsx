import type { SetTargetOut } from "@/features/training/templates";
import type { Units } from "@/features/training/training";
import { distanceText, paceClock, paceUnit } from "./planText";
import { SPLIT, type SplitOut, judged, splitPaces } from "./splits";

/**
 * A run's splits as recorded: each mile's pace, in order, a mile slower than
 * a steady run's range in honey. A shorter last split says its distance.
 */
export function SplitsLine({
  splits,
  target,
  units,
  className = "",
}: {
  splits: SplitOut[];
  target: SetTargetOut | null;
  units: Units;
  className?: string;
}) {
  if (!splits.length) return null;
  const rows = splits.map((s) => ({
    duration_seconds: s.duration_seconds,
    distance_m: Number(s.distance_m),
  }));
  const paces = splitPaces(rows, target);
  return (
    <p aria-label={`${SPLIT.name} splits`} className={`tabular-nums ${className}`}>
      <span className="text-muted">{SPLIT.name} splits </span>
      {paces.map(({ pace, off }, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: splits are in order
        <span key={i}>
          {i > 0 && " · "}
          <span
            data-off-pace={off || undefined}
            className={off ? "font-semibold text-honey" : undefined}
          >
            {pace == null ? "–" : paceClock(pace, units)}
          </span>
          {!judged(rows, i) && (
            <span className="text-faint"> ({distanceText(rows[i].distance_m, units)})</span>
          )}
        </span>
      ))}
      {` ${paceUnit(units)}`}
    </p>
  );
}

import type { SetTargetOut } from "@/features/training/templates";
import type { Exercise } from "@/features/training/training";
import type { components } from "@/lib/api.gen";
import { isSegments, segmentPace } from "./planText";
import type { Workout } from "./planText";

// A run's splits: each its time over its distance, in order. Mile splits for
// now; the split length lives only here, so 800 m splits are this constant
// and its name. Each split keeps its own distance, so the last can be the
// 0.2 mi left over.

export const SPLIT = { metres: 1609.344, name: "Mile", length: "1", unit: "mi" } as const;

export type SplitIn = components["schemas"]["SplitIn"];
export type SplitOut = components["schemas"]["SplitOut"];

/** How many whole splits a planned distance holds: 5 for 5 mi, 3 for 5 km. */
export function wholeSplits(metres: number | null): number {
  return metres ? Math.floor(metres / SPLIT.metres + 1e-9) : 0;
}

/**
 * A steady run's one target, whose splits judge its pace, as the server
 * judges it: a plan whose only target is a rep with a pace range.
 */
export function steadyTarget(
  workout: Workout | null | undefined,
  library: Map<string, Exercise>,
): SetTargetOut | null {
  const targets = (workout?.exercises ?? []).flatMap((e) => e.sets);
  const run = workout?.exercises.find((e) => isSegments(library.get(e.exercise_id)));
  if (!run || targets.length !== 1) return null;
  const [target] = targets;
  const easy = ["warm_up", "jog", "cool_down"].includes(target.label ?? "");
  return target.pace_max_s_per_km != null && target.set_type === "working" && !easy ? target : null;
}

/** Whether a split is judged: every one but a last one shorter than the rest. */
export function judged(splits: { distance_m: number }[], index: number): boolean {
  if (index !== splits.length - 1 || splits.length < 2) return true;
  const longest = Math.max(...splits.slice(0, -1).map((s) => s.distance_m));
  return splits[index].distance_m >= longest;
}

/**
 * Each split's pace, null without a time, and whether it ran slower than the
 * steady target's range: the miss the server counts. A faster mile is no miss.
 */
export function splitPaces(
  splits: { duration_seconds: number | null; distance_m: number }[],
  target: SetTargetOut | null,
): { pace: number | null; off: boolean }[] {
  const limit = target?.pace_max_s_per_km == null ? null : Number(target.pace_max_s_per_km);
  return splits.map((s, i) => {
    const pace = s.duration_seconds ? segmentPace(s.duration_seconds, s.distance_m) : null;
    // Compared at the precision the limit is stored in, as the server does.
    const slow = pace != null && limit != null && Math.round(pace * 1e6) / 1e6 > limit;
    return { pace, off: slow && judged(splits, i) };
  });
}

/**
 * The splits typed, as the API takes them, up to the last row with a time.
 * A blank distance is one whole split; a distance is typed in the split's unit. A row before it without a time, or
 * with a distance that isn't a number above 0, is `bad` (its index), since
 * a gap would misnumber every split after it.
 */
export function typedSplits(
  times: (number | null)[],
  distances: string[],
): { splits: SplitIn[]; bad: number } {
  let last = -1;
  times.forEach((t, i) => {
    if (t != null) last = i;
  });
  const splits: SplitIn[] = [];
  for (let i = 0; i <= last; i++) {
    const seconds = times[i];
    const text = distances[i]?.trim() ?? "";
    if (seconds == null || seconds <= 0 || (text !== "" && !(Number(text) > 0))) {
      return { splits: [], bad: i };
    }
    splits.push({
      duration_seconds: seconds,
      distance: { value: text || SPLIT.length, unit: SPLIT.unit },
    });
  }
  return { splits, bad: -1 };
}

// Exercises, set targets and derived training numbers.
import { type Entry, type Exercise, type ExerciseTarget, type LoadTarget, type RepTarget, type SetTarget, formatReps } from "./domain";

/**
 * Estimated one-rep max (Epley) from recorded working sets. Derived, never
 * entered; warm-up sets and sets with unknown reps or load never count.
 */
export function estimatedOneRepMax(entries: Entry[], exerciseId: string): number | undefined {
  let best: number | undefined;
  for (const e of entries) {
    if (e.kind !== "training") continue;
    for (const x of e.exercises) {
      if (x.exerciseId !== exerciseId) continue;
      for (const s of x.sets) {
        if (s.type !== "working" || s.reps === undefined || s.load === undefined || s.reps < 1 || s.reps > 12) continue;
        const est = s.load * (1 + s.reps / 30);
        if (best === undefined || est > best) best = est;
      }
    }
  }
  return best === undefined ? undefined : Math.round(best);
}

export function recordedSetCount(entries: Entry[], exerciseId: string): number {
  return entries.reduce((n, e) => n + (e.kind === "training" ? e.exercises.filter((x) => x.exerciseId === exerciseId).reduce((m, x) => m + x.sets.length, 0) : 0), 0);
}

/** Round to a loadable weight: 5 lb or 2.5 kg. */
const plate = (v: number, unit: string) => (unit === "kg" ? Math.round(v / 2.5) * 2.5 : Math.round(v / 5) * 5);

export function formatLoad(load: LoadTarget | undefined, ex: Exercise | undefined, e1rm: number | undefined): string {
  const unit = ex?.unit ?? "lb";
  if (!load) return ex?.loadConvention === "bodyweight" ? "bodyweight" : "";
  const suffix = ex?.loadConvention === "perHand" ? " per hand" : "";
  const plus = ex?.loadConvention === "bodyweight" ? "+" : "";
  if (load.kind === "absolute") return `${plus}${load.value} ${unit}${suffix}`;
  return `${load.value}%${e1rm !== undefined ? ` (≈ ${plate((e1rm * load.value) / 100, unit)} ${unit})` : " of est. 1RM"}`;
}

export function formatRest(sec: number): string {
  return sec >= 60 ? `${Math.floor(sec / 60)}${sec % 60 ? `:${String(sec % 60).padStart(2, "0")}` : ""} min` : `${sec} s`;
}

const sameSet = (a: SetTarget, b: SetTarget) => JSON.stringify(a) === JSON.stringify(b);

/** Lines such as "Warm-up 5 @ 45 lb" and "3 × 5 @ 135 lb · rest 3 min", grouping identical sets. */
export function describeSets(target: ExerciseTarget, ex: Exercise | undefined, e1rm: number | undefined): string[] {
  const lines: string[] = [];
  let i = 0;
  while (i < target.sets.length) {
    const s = target.sets[i];
    let n = 1;
    while (i + n < target.sets.length && sameSet(target.sets[i + n], s)) n++;
    const load = formatLoad(s.load, ex, e1rm);
    const parts = [`${s.type === "warmup" ? "Warm-up " : ""}${n > 1 ? `${n} × ` : ""}${formatReps(s.reps)}${load ? ` @ ${load}` : ""}`];
    if (s.restSec) parts.push(`rest ${formatRest(s.restSec)}`);
    lines.push(parts.join(" · "));
    i += n;
  }
  return lines;
}

// ---- Text forms used by editors ----

export function repsText(r: RepTarget): string {
  return r.kind === "exact" ? String(r.reps) : r.kind === "range" ? `${r.min}-${r.max}` : "AMRAP";
}

export function parseReps(text: string): RepTarget | null {
  const t = text.trim().toLowerCase();
  if (/^(amrap|max|as many)/.test(t)) return { kind: "amrap" };
  const range = t.match(/^(\d+)\s*[-–]\s*(\d+)$/);
  if (range) {
    const [min, max] = [Number(range[1]), Number(range[2])];
    return min >= 1 && max > min ? { kind: "range", min, max } : null;
  }
  return /^\d+$/.test(t) && Number(t) >= 1 ? { kind: "exact", reps: Number(t) } : null;
}

export function loadText(l: LoadTarget | undefined): string {
  return !l ? "" : l.kind === "absolute" ? String(l.value) : `${l.value}%`;
}

export function parseLoad(text: string): LoadTarget | undefined | null {
  const t = text.trim();
  if (t === "") return undefined;
  const pct = t.match(/^(\d+(?:\.\d+)?)\s*%$/);
  if (pct) return Number(pct[1]) > 0 && Number(pct[1]) <= 120 ? { kind: "percent", value: Number(pct[1]) } : null;
  return /^\d+(\.\d+)?$/.test(t) ? { kind: "absolute", value: Number(t) } : null;
}

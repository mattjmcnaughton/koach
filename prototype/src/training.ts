// Exercises, set targets and derived training numbers.
import { type Entry, type Exercise, type ExerciseTarget, type LoadTarget, type RecordedSet, type RepTarget, type SetTarget, addDays, recordedAmount, targetAmount } from "./domain";

/** Above this many reps the Epley estimate overstates strength, so those sets don't count. */
export const E1RM_MAX_REPS = 10;
/** Percentage loads use the best estimate from this many recent weeks, not the best ever. */
export const RECENT_WEEKS = 8;
/** Rep counts that get their own record: the heaviest load lifted for at least that many reps. */
export const RECORD_REPS = [1, 3, 5, 8, 10];
/** Times (s) and distances (m) that get their own record: the heaviest load for at least that long or far. */
export const RECORD_SECONDS = [30, 45, 60, 90, 120];
export const RECORD_METRES = [20, 40, 60, 100];

type Dated = { value: number; date: string };

function workingSets(entries: Entry[], exerciseId: string, since?: string) {
  const out: { entry: Extract<Entry, { kind: "training" }>; sets: RecordedSet[] }[] = [];
  for (const e of entries) {
    if (e.kind !== "training" || (since && e.date < since)) continue;
    for (const x of e.exercises) if (x.exerciseId === exerciseId) out.push({ entry: e, sets: x.sets.filter((s) => s.type === "working") });
  }
  return out;
}

/**
 * Best estimated one-rep max (Epley) from recorded working sets, optionally
 * since a date. Derived, never entered; warm-up sets, sets over ten reps and
 * sets with unknown reps or load never count. Bodyweight exercises get none,
 * because the estimate would need body weight on the day; nor do exercises
 * measured by time or distance, which have no reps.
 */
export function bestOneRepMax(entries: Entry[], exercise: Exercise | undefined, since?: string): Dated | undefined {
  if (!exercise || exercise.loadConvention === "bodyweight" || exercise.measuredBy !== "reps") return undefined;
  let best: Dated | undefined;
  for (const { entry, sets } of workingSets(entries, exercise.id, since)) {
    for (const s of sets) {
      if (s.reps === undefined || s.load === undefined || s.reps < 1 || s.reps > E1RM_MAX_REPS) continue;
      const est = s.load * (1 + s.reps / 30);
      if (!best || est > best.value) best = { value: est, date: entry.date };
    }
  }
  return best && { ...best, value: Math.round(best.value) };
}

/** The estimate percentage loads use: the best from the last eight weeks, or unknown. */
export function recentOneRepMax(state: { entries: Entry[]; exercises: Exercise[] }, exerciseId: string, today: string): number | undefined {
  return bestOneRepMax(state.entries, state.exercises.find((x) => x.id === exerciseId), addDays(today, -7 * RECENT_WEEKS))?.value;
}

export interface PersonalRecords {
  oneRepMax?: Dated;
  /** Reps exercises: heaviest load for at least N reps. */
  reps: { reps: number; load: number; date: string }[];
  /** Reps exercises: heaviest load at which every working set in one session reached at least N reps, e.g. best 3 × 5. */
  sets: { sets: number; reps: number; load: number; date: string }[];
  /** Time and distance exercises: the longest working set, in seconds or metres. */
  longest?: Dated;
  /** Time and distance exercises: heaviest load held or carried for at least this many seconds or metres. */
  loadFor: { amount: number; load: number; date: string }[];
}

/** Derived from recorded working sets only; unknown values never make a record. */
export function personalRecords(entries: Entry[], exercise: Exercise): PersonalRecords {
  const sessions = workingSets(entries, exercise.id);
  if (exercise.measuredBy !== "reps") {
    let longest: Dated | undefined;
    for (const { entry, sets } of sessions)
      for (const s of sets) {
        const a = recordedAmount(s, exercise);
        if (a !== undefined && (!longest || a > longest.value)) longest = { value: a, date: entry.date };
      }
    const loadFor: PersonalRecords["loadFor"] = [];
    for (const n of exercise.measuredBy === "time" ? RECORD_SECONDS : RECORD_METRES) {
      let best: { load: number; date: string } | undefined;
      for (const { entry, sets } of sessions)
        for (const s of sets) {
          const a = recordedAmount(s, exercise);
          if (a !== undefined && s.load !== undefined && a >= n && (!best || s.load > best.load)) best = { load: s.load, date: entry.date };
        }
      if (best) loadFor.push({ amount: n, ...best });
    }
    return { reps: [], sets: [], longest, loadFor };
  }
  const reps: PersonalRecords["reps"] = [];
  for (const n of RECORD_REPS) {
    let best: { load: number; date: string } | undefined;
    for (const { entry, sets } of sessions)
      for (const s of sets) if (s.reps !== undefined && s.load !== undefined && s.reps >= n && (!best || s.load > best.load)) best = { load: s.load, date: entry.date };
    if (best) reps.push({ reps: n, ...best });
  }
  const schemes = new Map<string, { sets: number; reps: number; load: number; date: string }>();
  for (const { entry, sets } of sessions) {
    if (sets.length < 2 || sets.some((s) => s.reps === undefined || s.load === undefined)) continue;
    const r = Math.min(...sets.map((s) => s.reps as number));
    const load = Math.min(...sets.map((s) => s.load as number));
    const key = `${sets.length}x${r}`;
    const prev = schemes.get(key);
    if (!prev || load > prev.load) schemes.set(key, { sets: sets.length, reps: r, load, date: entry.date });
  }
  return { oneRepMax: bestOneRepMax(entries, exercise), reps, sets: [...schemes.values()].sort((a, b) => b.sets - a.sets || a.reps - b.reps), loadFor: [] };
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
  return `${load.value}%${e1rm !== undefined ? ` (≈ ${plate((e1rm * load.value) / 100, unit)} ${unit})` : " of 1RM, no recent sets"}`;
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
    const parts = [`${s.type === "warmup" ? "Warm-up " : ""}${n > 1 ? `${n} × ` : ""}${targetAmount(s, ex)}${load ? ` @ ${load}` : ""}`];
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

/** A set target's reps, seconds or metres as editable text. Only one is ever set. */
export function amountText(s: SetTarget): string {
  return s.reps ? repsText(s.reps) : String(s.durationSec ?? s.distanceM ?? "");
}

/** Seconds or metres: a whole number, 1 or more. */
export function parseWhole(text: string): number | null {
  const t = text.trim();
  return /^\d+$/.test(t) && Number(t) >= 1 ? Number(t) : null;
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

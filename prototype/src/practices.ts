import {
  ACTIVITY_LEVELS,
  FOOD_LABELS,
  type Entry,
  type Matcher,
  type Practice,
  type Profile,
  type State,
  type TargetChange,
  type TargetDirection,
  activityLabel,
  addDays,
  appliesOn,
  daysBetween,
  isOffDay,
  pauseOn,
  periodStart,
} from "./domain";
import { labelCount, mealNutrition } from "./food";

// ---- Matching ----

export function matcherLabel(m: Matcher): string {
  switch (m.type) {
    case "training":
      return m.activity ? `${activityLabel(m.activity)} sessions` : "Training sessions";
    case "moments":
      return `Moments tagged “${m.tag}”`;
    case "reflections":
      return "Reflections";
    case "meals":
      return "Meals";
    case "water":
      return "Water (L)";
    case "calories":
      return "Calories from meals and drinks (kcal)";
    case "protein":
      return "Protein from meals (g)";
    case "foodLabel":
      return `Portions labelled “${FOOD_LABELS.find((l) => l.id === m.label)?.label.toLowerCase() ?? m.label}”`;
    case "measurement":
      return m.name === "steps" ? "Steps" : m.name === "sleep" ? "Sleep (h)" : "Body weight (lb)";
  }
}

export function unitFor(m: Matcher): string {
  switch (m.type) {
    case "water":
      return "L";
    case "calories":
      return "kcal";
    case "protein":
      return "g";
    case "foodLabel":
      return "portions";
    case "measurement":
      return m.name === "steps" ? "steps" : m.name === "sleep" ? "h" : "lb";
    default:
      return "";
  }
}

export function matches(m: Matcher, e: Entry): boolean {
  switch (m.type) {
    case "training":
      return e.kind === "training" && (!m.activity || e.activity === m.activity);
    case "moments":
      return e.kind === "moment" && e.tags.includes(m.tag.toLowerCase());
    case "reflections":
      return e.kind === "reflection";
    case "meals":
      return e.kind === "meal";
    case "water":
      // Only plain water counts toward a water practice; drinks have no labels.
      return e.kind === "drink" && e.what.trim().toLowerCase() === "water" && e.volumeMl !== undefined;
    case "calories":
      if (e.kind === "meal") return mealNutrition(e).values.calories !== undefined;
      return e.kind === "drink" && e.calories !== undefined;
    case "protein":
      return e.kind === "meal" && mealNutrition(e).values.protein !== undefined;
    case "foodLabel":
      // Only meals broken into portions say anything about labels; a totals-only meal is unknown.
      return e.kind === "meal" && e.portions.length > 0;
    case "measurement":
      return e.kind === "measurement" && e.name === m.name;
  }
}

/** The quantity an amount measure sums from one matching entry. */
function quantity(m: Matcher, e: Entry): { value: number; estimated: boolean } {
  const est = (field: string) => e.estimates?.includes(field) ?? false;
  if (m.type === "water" && e.kind === "drink") return { value: (e.volumeMl ?? 0) / 1000, estimated: est("volumeMl") };
  if (e.kind === "meal" && (m.type === "calories" || m.type === "protein")) {
    const n = mealNutrition(e);
    return { value: n.values[m.type] ?? 0, estimated: n.estimated.includes(m.type) };
  }
  if (m.type === "calories" && e.kind === "drink") return { value: e.calories ?? 0, estimated: est("calories") };
  if (m.type === "foodLabel" && e.kind === "meal") return { value: labelCount(e, m.label), estimated: false };
  if (e.kind === "measurement") return { value: e.value, estimated: est("value") };
  return { value: 1, estimated: false };
}

// ---- Progress ----

/** The practice target change in force on a date, if any. */
export function targetChangeOn(p: Practice, date: string): TargetChange | undefined {
  let found: TargetChange | undefined;
  for (const change of p.targets) if (change.from <= date) found = change;
  return found;
}

export function targetOn(p: Practice, date: string): number | undefined {
  return targetChangeOn(p, date)?.value;
}

/** "at least 2 L", "at most 1 portion", "about 2,200 kcal (± 150)". */
export function targetPhrase(change: Pick<TargetChange, "value" | "direction" | "tolerance"> | undefined, unit: string): string {
  if (change?.value === undefined) return "no target";
  const v = formatAmount(change.value, unit);
  switch (change.direction ?? "atLeast") {
    case "atLeast":
      return `at least ${v}`;
    case "atMost":
      return `at most ${v}`;
    case "about":
      return `about ${v}${change.tolerance ? ` (± ${formatAmount(change.tolerance, unit)})` : ""}`;
  }
}

interface Judged {
  target?: number;
  direction: TargetDirection;
  tolerance: number;
}

export type Progress =
  /** A day practice on an off day, or a week entirely inside a pause: not judged at all. */
  | { kind: "off"; paused?: boolean }
  | { kind: "checkin"; answer: boolean | undefined }
  | ({ kind: "count"; value: number; unit: string; entries: Entry[] } & Judged)
  /** value undefined means nothing recorded, which is not zero. */
  | ({ kind: "amount"; value: number | undefined; unit: string; estimated: boolean; entries: Entry[] } & Judged);

export function periodDates(p: Practice, date: string): { start: string; end: string } {
  const start = periodStart(p.period, date);
  return { start, end: p.period === "day" ? start : addDays(start, 6) };
}

export function progress(state: State, p: Practice, date: string): Progress {
  const { start, end } = periodDates(p, date);
  const change = targetChangeOn(p, start);
  const judged: Judged = { target: change?.value, direction: change?.direction ?? "atLeast", tolerance: change?.tolerance ?? 0 };
  if (p.period === "day" && isOffDay(state, start)) return { kind: "off" };
  // Partly paused weeks are judged as usual.
  const pause = pauseOn(state, start);
  if (p.period === "week" && pause && pause === pauseOn(state, end)) return { kind: "off", paused: true };
  if (p.measure.kind === "checkin") {
    return { kind: "checkin", answer: state.checkIns.find((c) => c.practiceId === p.id && c.periodStart === start)?.answer };
  }
  const m = p.measure.matcher;
  const inPeriod = state.entries.filter((e) => e.date >= start && e.date <= end && matches(m, e));
  if (p.measure.kind === "count") return { kind: "count", value: inPeriod.length, unit: "", entries: inPeriod, ...judged };
  if (inPeriod.length === 0) return { kind: "amount", value: undefined, unit: unitFor(m), estimated: false, entries: [], ...judged };
  let value = 0;
  let estimated = false;
  // Measurements such as steps are a day's total; for a week, sum the days.
  for (const e of inPeriod) {
    const q = quantity(m, e);
    value += q.value;
    estimated ||= q.estimated;
  }
  return { kind: "amount", value, unit: unitFor(m), estimated, entries: inPeriod, ...judged };
}

export function formatAmount(value: number, unit: string): string {
  const rounded = unit === "L" || unit === "h" ? Math.round(value * 10) / 10 : Math.round(value);
  const u = unit === "portions" && rounded === 1 ? "portion" : unit;
  return `${rounded.toLocaleString()}${u === "steps" || u === "" ? "" : ` ${u}`}`;
}

/** In full, for the practice sheet and screen readers: "1 L, target at least 2 L · 1 L to go". */
export function progressText(pr: Progress, periodOver = false): string {
  switch (pr.kind) {
    case "off":
      return pr.paused ? "Paused" : "Off day";
    case "checkin":
      return pr.answer === undefined ? "Not answered" : pr.answer ? "Yes" : "No";
    case "count":
    case "amount": {
      if (pr.value === undefined) return "Not recorded";
      const actual = `${pr.kind === "amount" && pr.estimated ? "≈ " : ""}${formatAmount(pr.value, pr.unit)}`;
      if (pr.target === undefined) return actual;
      const note = progressNote(pr, periodOver);
      return `${actual}, target ${targetPhrase({ value: pr.target, direction: pr.direction, tolerance: pr.tolerance }, pr.unit)}${note ? ` · ${note.text}` : ""}`;
    }
  }
}

/** Compact, for rows: "1 / 2 L", "520 / ~2,200 kcal", "1 / ≤1 portion", "—" when nothing is recorded. */
export function progressShort(pr: Progress): string {
  if (pr.kind === "off") return pr.paused ? "Paused" : "Off";
  if (pr.kind === "checkin") return pr.answer === undefined ? "—" : pr.answer ? "Yes" : "No";
  if (pr.value === undefined) return "—";
  const approx = pr.kind === "amount" && pr.estimated ? "≈" : "";
  if (pr.target === undefined) return `${approx}${formatAmount(pr.value, pr.unit)}`;
  const n = formatAmount(pr.value, "");
  const mark = pr.direction === "atMost" ? "≤" : pr.direction === "about" ? "~" : "";
  return `${approx}${n} / ${mark}${formatAmount(pr.target, pr.unit)}`;
}

/** Colour stands in for the state word: grey unknown, ink in progress, green reached or on target, honey over. */
export type ProgressTone = "faint" | "ink" | "pine" | "honey";

export function progressTone(pr: Progress, periodOver = false): ProgressTone {
  if (pr.kind === "off") return "faint";
  if (pr.kind === "checkin") return pr.answer === undefined ? "faint" : "ink";
  if (pr.value === undefined) return "faint";
  const note = progressNote(pr, periodOver);
  return note?.tone === "honey" ? "honey" : note?.tone === "pine" ? "pine" : "ink";
}

export const TONE_TEXT: Record<ProgressTone, string> = { faint: "text-faint", ink: "text-ink", pine: "text-pine-strong", honey: "text-honey" };

export type Tone = "pine" | "honey" | "muted";

/** How the period reads against its target and direction, e.g. "Over by 1". */
export function progressNote(pr: Progress, periodOver: boolean): { text: string; tone: Tone } | null {
  if (pr.kind === "off" || pr.kind === "checkin" || pr.target === undefined || pr.value === undefined) return null;
  const { value: v, target: t, unit } = pr;
  const f = (n: number) => formatAmount(n, unit);
  switch (pr.direction) {
    case "atLeast":
      return v >= t ? { text: "Reached", tone: "pine" } : { text: periodOver ? `Short by ${f(t - v)}` : `${f(t - v)} to go`, tone: "muted" };
    case "atMost":
      // Going over is the miss for "at most"; staying under is on track.
      if (v > t) return { text: `Over by ${f(v - t)}`, tone: "honey" };
      return { text: v === t ? "At the limit" : `Within limit · ${f(t - v)} left`, tone: "pine" };
    case "about":
      if (Math.abs(v - t) <= pr.tolerance) return { text: "On target", tone: "pine" };
      if (v > t) return { text: `Over by ${f(v - t)}`, tone: "honey" };
      return { text: periodOver ? `Under by ${f(t - v)}` : `${f(t - v)} to go`, tone: "muted" };
  }
}

/** What a progress bar draws: a fill (0–1) and, where it helps, the on-track band or limit. */
export interface Meter {
  fill: number | null;
  tone: Tone;
  /** "about": the on-track band; "at most": the limit as [limit, limit]. */
  band?: [number, number];
}

export function meter(pr: Progress, periodOver = false): Meter {
  if (pr.kind === "off") return { fill: null, tone: "pine" };
  if (pr.kind === "checkin") return { fill: pr.answer === undefined ? null : pr.answer ? 1 : 0, tone: "pine" };
  if (pr.target === undefined || pr.target === 0 || pr.value === undefined) return { fill: null, tone: "pine" };
  const tone = progressNote(pr, periodOver)?.tone ?? "pine";
  const v = pr.value;
  const t = pr.target;
  if (pr.direction === "atLeast") return { fill: Math.min(1, v / t), tone: "pine" };
  // Leave headroom past the target so going over is visible.
  const max = pr.direction === "about" ? (t + pr.tolerance) * 1.2 : t * 1.5;
  const band: [number, number] = pr.direction === "about" ? [(t - pr.tolerance) / max, (t + pr.tolerance) / max] : [t / max, t / max];
  return { fill: Math.min(1, v / max), tone: tone === "muted" ? "pine" : tone, band };
}

/** A season's practices; given a date, only those still applying then (ended ones keep earlier days and weeks). */
export function allPractices(state: State, seasonId: string | null, on?: string): { practice: Practice; goalTitle: string }[] {
  const season = state.seasons.find((s) => s.id === seasonId);
  if (!season) return [];
  const applies = (item: { ended?: string }) => on === undefined || appliesOn(item, on);
  return season.goals.filter(applies).flatMap((g) => g.practices.filter(applies).map((practice) => ({ practice, goalTitle: g.title })));
}

// ---- Calorie math (Mifflin–St Jeor) ----

export interface CalorieEstimate {
  weightLb: number;
  weightDate: string;
  age: number;
  bmr: number;
  factor: number;
  factorLabel: string;
  maintenance: number;
  adjustment: number;
  suggested: number;
}

export function latestWeight(state: State): { value: number; date: string } | undefined {
  const weights = state.entries
    .filter((e): e is Extract<Entry, { kind: "measurement" }> => e.kind === "measurement" && e.name === "weight")
    .sort((a, b) => a.date.localeCompare(b.date));
  const last = weights[weights.length - 1];
  return last ? { value: last.value, date: last.date } : undefined;
}

export function estimateCalories(profile: Profile, state: State, today: string): CalorieEstimate | undefined {
  const weight = latestWeight(state);
  if (!weight) return undefined;
  const age = Math.floor(daysBetween(profile.birthDate, today) / 365.25);
  const kg = weight.value * 0.453592;
  const cm = profile.heightIn * 2.54;
  const bmr = Math.round(10 * kg + 6.25 * cm - 5 * age + (profile.sex === "male" ? 5 : -161));
  const level = ACTIVITY_LEVELS.find((l) => l.id === profile.activityLevel) ?? ACTIVITY_LEVELS[2];
  const maintenance = Math.round(bmr * level.factor);
  const suggested = Math.round((maintenance + profile.calorieAdjustment) / 50) * 50;
  return {
    weightLb: weight.value,
    weightDate: weight.date,
    age,
    bmr,
    factor: level.factor,
    factorLabel: level.label,
    maintenance,
    adjustment: profile.calorieAdjustment,
    suggested,
  };
}

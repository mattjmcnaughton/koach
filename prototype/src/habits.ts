import {
  ACTIVITY_LEVELS,
  FOOD_LABELS,
  type Entry,
  type Goal,
  type System,
  type Matcher,
  type Habit,
  type Profile,
  type State,
  type TargetChange,
  type TargetDirection,
  activityLabel,
  addDays,
  appliesOn,
  daysBetween,
  fromISO,
  isOffDay,
  pauseOn,
  periodStart,
  todayISO,
} from "./domain";
import { labelCount, mealNutrition } from "./food";

// ---- Matching ----

export function matcherLabel(m: Matcher): string {
  switch (m.type) {
    case "training":
      return m.activity ? `${activityLabel(m.activity)} sessions` : "Training sessions";
    case "reflections":
      return "Reflections";
    case "meals":
      return "Meals";
    case "calories":
      return "Calories from meals and drinks (kcal)";
    case "protein":
      return "Protein from meals (g)";
    case "foodLabel":
      return `Portions labelled “${FOOD_LABELS.find((l) => l.id === m.label)?.label.toLowerCase() ?? m.label}”`;
    case "measurement":
      return m.name === "steps" ? "Steps" : "Sleep (h)";
  }
}

export function unitFor(m: Matcher): string {
  switch (m.type) {
    case "calories":
      return "kcal";
    case "protein":
      return "g";
    case "foodLabel":
      return "portions";
    case "measurement":
      return m.name === "steps" ? "steps" : "h";
    default:
      return "";
  }
}

export function matches(m: Matcher, e: Entry): boolean {
  switch (m.type) {
    case "training":
      return e.kind === "training" && (!m.activity || e.activity === m.activity);
    case "reflections":
      return e.kind === "reflection";
    case "meals":
      return e.kind === "meal";
    // Every meal and drink matches; one that lacks the value is a gap in the total, not zero.
    case "calories":
      return e.kind === "meal" || e.kind === "drink";
    case "protein":
      return e.kind === "meal";
    case "foodLabel":
      // Only meals broken into portions say anything about labels; a totals-only meal is a gap.
      return e.kind === "meal";
    case "measurement":
      return e.kind === "measurement" && e.name === m.name;
  }
}

/** What a gap in an amount is: a drink, portion, meal or day that lacks the value. */
type GapNoun = "drink" | "portion" | "meal" | "day";

/**
 * The quantity an amount measure sums from one matching entry: the known part,
 * if any, and how many parts lack the value.
 */
function quantity(m: Matcher, e: Entry): { value?: number; estimated: boolean; gaps: Partial<Record<GapNoun, number>> } {
  const est = (field: string) => e.estimates?.includes(field) ?? false;
  if (e.kind === "meal" && (m.type === "calories" || m.type === "protein")) {
    const n = mealNutrition(e);
    const value = n.values[m.type];
    if (e.portions.length === 0) return { value, estimated: n.estimated.includes(m.type), gaps: value === undefined ? { meal: 1 } : {} };
    const missing = e.portions.filter((p) => p[m.type] === undefined).length;
    return { value, estimated: n.estimated.includes(m.type), gaps: missing ? { portion: missing } : {} };
  }
  if (m.type === "calories" && e.kind === "drink") return { value: e.calories, estimated: est("calories"), gaps: e.calories === undefined ? { drink: 1 } : {} };
  if (m.type === "foodLabel" && e.kind === "meal") return e.portions.length ? { value: labelCount(e, m.label), estimated: false, gaps: {} } : { estimated: false, gaps: { meal: 1 } };
  if (e.kind === "measurement") return { value: e.value, estimated: est("value"), gaps: {} };
  return { value: 1, estimated: false, gaps: {} };
}

/** What a gap lacks, for "1 drink without calories" or "2 days without steps". */
function gapWhat(m: Matcher): string {
  switch (m.type) {
    case "calories":
      return "calories";
    case "protein":
      return "protein";
    case "foodLabel":
      return "portions";
    case "measurement":
      return m.name;
    default:
      return "a value";
  }
}

// ---- Progress ----

/** The habit target change in force on a date, if any. */
export function targetChangeOn(p: Habit, date: string): TargetChange | undefined {
  let found: TargetChange | undefined;
  for (const change of p.targets) if (change.from <= date) found = change;
  return found;
}

export function targetOn(p: Habit, date: string): number | undefined {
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
  /** A day habit on an off day, or a week entirely inside a pause: not judged at all. */
  | { kind: "off"; paused?: boolean }
  | { kind: "checkin"; answer: boolean | undefined }
  | ({ kind: "count"; value: number; unit: string; entries: Entry[] } & Judged)
  /**
   * value undefined means nothing known, which is not zero. With gaps in
   * missing (such as "1 drink without calories"), value is the known sum and
   * reads with a trailing "+".
   */
  | ({ kind: "amount"; value: number | undefined; unit: string; estimated: boolean; missing: string[]; entries: Entry[] } & Judged);

/** An amount where some matching entry lacks the value: the known sum, shown with a trailing "+". */
export function isIncomplete(pr: Progress): boolean {
  return pr.kind === "amount" && pr.missing.length > 0;
}

export function periodDates(p: Habit, date: string): { start: string; end: string } {
  const start = periodStart(p.period, date);
  return { start, end: p.period === "day" ? start : addDays(start, 6) };
}

export function progress(state: State, p: Habit, date: string): Progress {
  const { start, end } = periodDates(p, date);
  const change = targetChangeOn(p, start);
  const judged: Judged = { target: change?.value, direction: change?.direction ?? "atLeast", tolerance: change?.tolerance ?? 0 };
  if (p.period === "day" && isOffDay(state, start)) return { kind: "off" };
  // Partly paused weeks are judged as usual.
  const pause = pauseOn(state, start);
  if (p.period === "week" && pause && pause === pauseOn(state, end)) return { kind: "off", paused: true };
  if (p.measure.kind === "checkin") {
    return { kind: "checkin", answer: state.checkIns.find((c) => c.habitId === p.id && c.periodStart === start)?.answer };
  }
  const m = p.measure.matcher;
  const inPeriod = state.entries.filter((e) => e.date >= start && e.date <= end && matches(m, e));
  if (p.measure.kind === "count") return { kind: "count", value: inPeriod.length, unit: "", entries: inPeriod, ...judged };
  let value: number | undefined;
  let estimated = false;
  const gaps: Partial<Record<GapNoun, number>> = {};
  const addGaps = (g: Partial<Record<GapNoun, number>>) => {
    for (const [noun, n] of Object.entries(g) as [GapNoun, number][]) gaps[noun] = (gaps[noun] ?? 0) + n;
  };
  for (const e of inPeriod) {
    const q = quantity(m, e);
    if (q.value !== undefined) value = (value ?? 0) + q.value;
    estimated ||= q.estimated;
    addGaps(q.gaps);
  }
  // Measurements such as steps are a day's total; for a week, sum the days. A day so far without one is a gap.
  if (m.type === "measurement" && p.period === "week" && value !== undefined) {
    const last = end < todayISO() ? end : todayISO();
    let missingDays = 0;
    for (let d = start; d <= last; d = addDays(d, 1)) if (!isOffDay(state, d) && !inPeriod.some((e) => e.date === d)) missingDays += 1;
    if (missingDays) addGaps({ day: missingDays });
  }
  const what = gapWhat(m);
  const missing = (Object.entries(gaps) as [GapNoun, number][]).map(([noun, n]) => `${n} ${noun}${n === 1 ? "" : "s"} without ${what}`);
  return { kind: "amount", value, unit: unitFor(m), estimated, missing, entries: inPeriod, ...judged };
}

/** "650 kcal", or with plus for an incomplete total, "650+ kcal" and "2+ portions". */
export function formatAmount(value: number, unit: string, plus = false): string {
  const rounded = unit === "L" || unit === "h" ? Math.round(value * 10) / 10 : Math.round(value);
  const u = unit === "portions" && rounded === 1 && !plus ? "portion" : unit;
  return `${rounded.toLocaleString()}${plus ? "+" : ""}${u === "steps" || u === "" ? "" : ` ${u}`}`;
}

/**
 * In full, for the habit sheet and screen readers: "8,000 steps, target at least 8,000 · Reached",
 * or naming the gap: "≈ 650 kcal so far, 1 drink without calories; target about 2,200 kcal (± 150) · In progress".
 */
export function progressText(pr: Progress, periodOver = false): string {
  switch (pr.kind) {
    case "off":
      return pr.paused ? "Paused" : "Off day";
    case "checkin":
      return pr.answer === undefined ? "Not answered" : pr.answer ? "Yes" : "No";
    case "count":
    case "amount": {
      const missing = pr.kind === "amount" ? pr.missing : [];
      if (pr.value === undefined) return missing.length ? `Not recorded · ${missing.join(", ")}` : "Not recorded";
      const known = `${pr.kind === "amount" && pr.estimated ? "≈ " : ""}${formatAmount(pr.value, pr.unit)}`;
      const actual = missing.length ? `${known} so far, ${missing.join(", ")}` : known;
      if (pr.target === undefined) return actual;
      const note = progressNote(pr, periodOver);
      return `${actual}${missing.length ? ";" : ","} target ${targetPhrase({ value: pr.target, direction: pr.direction, tolerance: pr.tolerance }, pr.unit)}${note ? ` · ${note.text}` : ""}`;
    }
  }
}

/** Compact, for rows: "1 / 2 L", "520 / ~2,200 kcal", "≈650+ / ~2,200 kcal", "1 / ≤1 portion", "—" when nothing is known. */
export function progressShort(pr: Progress): string {
  if (pr.kind === "off") return pr.paused ? "Paused" : "Off";
  if (pr.kind === "checkin") return pr.answer === undefined ? "—" : pr.answer ? "Yes" : "No";
  if (pr.value === undefined) return "—";
  const approx = pr.kind === "amount" && pr.estimated ? "≈" : "";
  const plus = isIncomplete(pr);
  if (pr.target === undefined) return `${approx}${formatAmount(pr.value, pr.unit, plus)}`;
  const n = formatAmount(pr.value, "", plus);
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
  // An incomplete total is judged only where the gap can't change the verdict; otherwise it's still in progress.
  if (isIncomplete(pr)) {
    const inProgress = { text: "In progress", tone: "muted" as const };
    const overBy = { text: `Over by ${formatAmount(v - t, unit, true)}`, tone: "honey" as const };
    switch (pr.direction) {
      case "atLeast":
        return v >= t ? { text: "Reached", tone: "pine" } : inProgress;
      case "atMost":
        return v > t ? overBy : inProgress;
      case "about":
        return v > t + pr.tolerance ? overBy : inProgress;
    }
  }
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

export interface LocatedHabit {
  habit: Habit;
  system: System;
  goal: Goal;
}

/** A season's habits with their system and goal; given a date, only those still applying then (ended ones keep earlier days and weeks). */
export function allHabits(state: State, seasonId: string | null, on?: string): LocatedHabit[] {
  const season = state.seasons.find((s) => s.id === seasonId);
  if (!season) return [];
  const applies = (item: { ended?: string }) => on === undefined || appliesOn(item, on);
  return season.goals.filter(applies).flatMap((goal) => goal.systems.filter(applies).flatMap((system) => system.habits.filter(applies).map((habit) => ({ habit, system, goal }))));
}

/** Any season's habit by ID, with the system and goal it belongs to. */
export function locateHabit(state: State, habitId: string): LocatedHabit | undefined {
  for (const season of state.seasons) for (const goal of season.goals) for (const system of goal.systems) for (const habit of system.habits) if (habit.id === habitId) return { habit, system, goal };
  return undefined;
}

// ---- Recent record ----

/**
 * One period of a habit's recent record: reached; recorded but not reached;
 * not recorded; off (an off day, or a week inside a pause); or before the habit began.
 */
export type RecordMark = "reached" | "recorded" | "none" | "off" | "before";

export const RECORD_LABELS: Record<Exclude<RecordMark, "before">, string> = {
  reached: "Reached",
  recorded: "Recorded, not reached",
  none: "Not recorded",
  off: "Off",
};

function markFor(pr: Progress, periodOver: boolean): RecordMark {
  if (pr.kind === "off") return "off";
  if (pr.kind === "checkin") return pr.answer === undefined ? "none" : pr.answer ? "reached" : "recorded";
  if (pr.value === undefined || pr.entries.length === 0) {
    // Nothing in the log for the period. Staying within an "at most" count is still reached once the period is over.
    return pr.kind === "count" && pr.target !== undefined && pr.direction === "atMost" && periodOver ? "reached" : "none";
  }
  return progressNote(pr, periodOver)?.tone === "pine" ? "reached" : "recorded";
}

/** The last 7 days of a day habit or the last 4 weeks of a week habit, oldest first, ending with the current period. Never a streak. */
export function recentRecord(state: State, habit: Habit, today: string): { start: string; mark: RecordMark }[] {
  const n = habit.period === "day" ? 7 : 4;
  const step = habit.period === "day" ? 1 : 7;
  const current = periodStart(habit.period, today);
  const began = habit.targets[0]?.from;
  return Array.from({ length: n }, (_, i) => {
    const start = addDays(current, -step * (n - 1 - i));
    const { end } = periodDates(habit, start);
    if ((began !== undefined && end < began) || (habit.ended !== undefined && start >= habit.ended)) return { start, mark: "before" as const };
    return { start, mark: markFor(progress(state, habit, start), end < today) };
  });
}

/** The recent record in words, for screen readers: "Last 7 days: Mon reached, Tue not recorded, …". */
export function recordLabel(state: State, habit: Habit, today: string): string {
  const name = (iso: string) =>
    habit.period === "day" ? fromISO(iso).toLocaleDateString(undefined, { weekday: "short" }) : `week of ${fromISO(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" })}`;
  const parts = recentRecord(state, habit, today)
    .filter((m) => m.mark !== "before")
    .map((m) => `${name(m.start)} ${RECORD_LABELS[m.mark as Exclude<RecordMark, "before">].toLowerCase()}`);
  return `${habit.period === "day" ? "Last 7 days" : "Last 4 weeks"}: ${parts.join(", ")}`;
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

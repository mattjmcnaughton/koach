import {
  ACTIVITY_LEVELS,
  type Entry,
  type Matcher,
  type Practice,
  type Profile,
  type State,
  activityLabel,
  addDays,
  daysBetween,
  periodStart,
} from "./domain";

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
      return e.kind === "drink" && e.what.toLowerCase().includes("water") && e.volumeMl !== undefined;
    case "calories":
      return (e.kind === "meal" || e.kind === "drink") && e.calories !== undefined;
    case "protein":
      return e.kind === "meal" && e.protein !== undefined;
    case "measurement":
      return e.kind === "measurement" && e.name === m.name;
  }
}

/** The quantity an amount measure sums from one matching entry. */
function quantity(m: Matcher, e: Entry): { value: number; estimated: boolean } {
  const est = (field: string) => e.estimates?.includes(field) ?? false;
  if (m.type === "water" && e.kind === "drink") return { value: (e.volumeMl ?? 0) / 1000, estimated: est("volumeMl") };
  if (m.type === "calories" && (e.kind === "meal" || e.kind === "drink")) return { value: e.calories ?? 0, estimated: est("calories") };
  if (m.type === "protein" && e.kind === "meal") return { value: e.protein ?? 0, estimated: est("protein") };
  if (e.kind === "measurement") return { value: e.value, estimated: est("value") };
  return { value: 1, estimated: false };
}

// ---- Progress ----

export function targetOn(p: Practice, date: string): number | undefined {
  let value: number | undefined;
  for (const change of p.targets) if (change.from <= date) value = change.value;
  return value;
}

export type Progress =
  | { kind: "checkin"; answer: boolean | undefined }
  | { kind: "count"; value: number; target?: number; entries: Entry[] }
  /** value undefined means nothing recorded, which is not zero. */
  | { kind: "amount"; value: number | undefined; target?: number; unit: string; estimated: boolean; entries: Entry[] };

export function periodDates(p: Practice, date: string): { start: string; end: string } {
  const start = periodStart(p.period, date);
  return { start, end: p.period === "day" ? start : addDays(start, 6) };
}

export function progress(state: State, p: Practice, date: string): Progress {
  const { start, end } = periodDates(p, date);
  const target = targetOn(p, start);
  if (p.measure.kind === "checkin") {
    return { kind: "checkin", answer: state.checkIns.find((c) => c.practiceId === p.id && c.periodStart === start)?.answer };
  }
  const m = p.measure.matcher;
  const inPeriod = state.entries.filter((e) => e.date >= start && e.date <= end && matches(m, e));
  if (p.measure.kind === "count") return { kind: "count", value: inPeriod.length, target, entries: inPeriod };
  if (inPeriod.length === 0) return { kind: "amount", value: undefined, target, unit: unitFor(m), estimated: false, entries: [] };
  let value = 0;
  let estimated = false;
  // Measurements such as steps are a day's total; for a week, sum the days.
  for (const e of inPeriod) {
    const q = quantity(m, e);
    value += q.value;
    estimated ||= q.estimated;
  }
  return { kind: "amount", value, target, unit: unitFor(m), estimated, entries: inPeriod };
}

export function formatAmount(value: number, unit: string): string {
  const rounded = unit === "L" || unit === "h" ? Math.round(value * 10) / 10 : Math.round(value);
  return `${rounded.toLocaleString()}${unit === "steps" || unit === "" ? "" : ` ${unit}`}`;
}

export function progressText(pr: Progress): string {
  switch (pr.kind) {
    case "checkin":
      return pr.answer === undefined ? "Not answered" : pr.answer ? "Yes" : "No";
    case "count":
      return pr.target !== undefined ? `${pr.value} of ${pr.target}` : `${pr.value}`;
    case "amount":
      if (pr.value === undefined) return "Not recorded";
      return `${pr.estimated ? "≈ " : ""}${formatAmount(pr.value, pr.unit)}${pr.target !== undefined ? ` of ${formatAmount(pr.target, pr.unit)}` : ""}`;
  }
}

/** 0–1 toward the target, or null when there is no target or nothing is known. */
export function fraction(pr: Progress): number | null {
  if (pr.kind === "checkin") return pr.answer === undefined ? null : pr.answer ? 1 : 0;
  if (pr.target === undefined || pr.target === 0) return null;
  if (pr.kind === "amount" && pr.value === undefined) return null;
  return Math.min(1, (pr.value ?? 0) / pr.target);
}

export function allPractices(state: State, seasonId: string | null): { practice: Practice; goalTitle: string }[] {
  const season = state.seasons.find((s) => s.id === seasonId);
  return season ? season.goals.flatMap((g) => g.practices.map((practice) => ({ practice, goalTitle: g.title }))) : [];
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

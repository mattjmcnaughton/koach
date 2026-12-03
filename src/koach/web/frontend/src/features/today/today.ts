import type { UsualMeal } from "@/features/food/food";
import type { Entry } from "@/features/log/measurements";
import type { Habit, Target } from "@/features/season/format";
import type { Reading } from "@/features/season/progress";

// ---- Today's numbers (UI-2 item 2, mock 1) ----

const RINGS: { label: string; is: (h: Habit) => boolean }[] = [
  { label: "Steps", is: (h) => h.matcher === "measurement" && h.measurement_kind === "steps" },
  { label: "Calories", is: (h) => h.matcher === "nutrient" && h.nutrient === "calories" },
  { label: "Protein", is: (h) => h.matcher === "nutrient" && h.nutrient === "protein" },
  { label: "Vegetables", is: (h) => h.matcher === "food_label" && h.food_label === "vegetable" },
];

/**
 * Up to four numbers: for each of steps, calories, protein and vegetables in
 * that order, the first day habit summing it, in the season's own order.
 * Check-ins and week habits never get a number; the rest are Today's habit rows.
 */
export function ringHabits<H extends { habit: Habit }>(
  habits: H[],
): { rings: (H & { label: string })[]; rest: H[] } {
  const rings: (H & { label: string })[] = [];
  for (const ring of RINGS) {
    const found = habits.find(
      (h) => h.habit.period === "day" && h.habit.measure !== "check_in" && ring.is(h.habit),
    );
    if (found) rings.push({ ...found, label: ring.label });
  }
  const ringed = new Set(rings.map((r) => r.habit.id));
  return { rings, rest: habits.filter((h) => !ringed.has(h.habit.id)) };
}

/** The value of a number: "4,100", "≈650+", "1.2k+" when too long, "—" unknown, "Off". */
export function ringValue(reading: Reading): string {
  if (reading.state === "off") return "Off";
  if (reading.value == null) return "—";
  const value = Number(reading.value);
  const approx = reading.estimated ? "≈" : "";
  const plus = reading.incomplete ? "+" : "";
  const full = `${approx}${Math.round(value).toLocaleString("en-US")}${plus}`;
  return full.length > 6 && value >= 1000 ? `${approx}${(value / 1000).toFixed(1)}k${plus}` : full;
}

/** How full a ring is, 0 to 1; null for an empty bar (not recorded). */
export function ringFill(reading: Reading, target: Target | null): number | null {
  if (reading.value == null) return null;
  if (!target?.value || Number(target.value) <= 0) return 1;
  return Math.min(1, Number(reading.value) / Number(target.value));
}

// ---- Quick-add chips (UI-10) ----

export type Chip =
  | { id: "steps"; entry: Entry | undefined }
  | { id: "breakfast"; meal: UsualMeal }
  | { id: "weigh" }
  | { id: "reflect" };

// The morning, for the chips; meals timed before its end are breakfast, as the
// server's usual breakfast counts them (BREAKFAST_BEFORE).
const MORNING = { from: 5, until: 11 };
const BREAKFAST_BEFORE = `${MORNING.until}:00`;
// The evening, for "How was today?": from 18:00 until midnight (TDD R2 Q13,
// default awaiting Matt).
const EVENING_FROM = 18;

/** The hour on the clock in the profile's time zone (constitution 6.1). */
export function hourIn(timeZone: string, now = new Date()): number {
  const hour = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hour: "numeric",
    hourCycle: "h23",
  }).format(now);
  return Number(hour);
}

/** "08:05" on the clock in the profile's time zone. */
export function timeIn(timeZone: string, now = new Date()): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(now);
}

/**
 * The chips for this hour and today's log: steps at any time, opening today's
 * entry once there is one; then in the morning the usual breakfast until a
 * breakfast is recorded, and Weigh in until a body weight is. A breakfast is a
 * meal today timed before 11:00, or untimed. In the evening, "How was today?"
 * until a reflection is recorded today. On an off day the chips that ask for
 * something don't appear (PLAN-9, UI-10): Weigh in and "How was today?"; steps
 * and the usual breakfast record what the person did, which an off day still
 * takes.
 */
export function quickChips({
  hour,
  today,
  usualMeals,
  usualBreakfastId,
  offDay = false,
}: {
  hour: number;
  today: Entry[];
  usualMeals: UsualMeal[];
  usualBreakfastId: string | null | undefined;
  offDay?: boolean;
}): Chip[] {
  const steps = today.find((e) => e.measurement?.kind === "steps");
  const chips: Chip[] = [{ id: "steps", entry: steps }];
  if (hour >= EVENING_FROM) {
    if (!offDay && !today.some((e) => e.kind === "reflection")) chips.push({ id: "reflect" });
    return chips;
  }
  const morning = hour >= MORNING.from && hour < MORNING.until;
  if (!morning) return chips;
  const breakfast = usualMeals.find((m) => m.id === usualBreakfastId);
  const hadBreakfast = today.some(
    (e) => e.kind === "meal" && (e.local_time == null || e.local_time < BREAKFAST_BEFORE),
  );
  if (breakfast && !hadBreakfast) chips.push({ id: "breakfast", meal: breakfast });
  if (!offDay && !today.some((e) => e.measurement?.kind === "body_weight")) {
    chips.push({ id: "weigh" });
  }
  return chips;
}

/** "Sunday, November 29" from a YYYY-MM-DD date, never the device's zone. */
export function dayLine(iso: string): string {
  return new Date(`${iso}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

/** The season's week holding `today`, counting from 1 on its first day. */
export function seasonWeek(startsOn: string, today: string): number {
  const days =
    (Date.parse(`${today}T00:00:00Z`) - Date.parse(`${startsOn}T00:00:00Z`)) / 86_400_000;
  return Math.floor(days / 7) + 1;
}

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

// ---- The morning suggestion (UI-10) ----

// The morning, for the suggestion; meals timed before its end are breakfast, as the
// server's usual breakfast counts them (BREAKFAST_BEFORE).
const MORNING = { from: 5, until: 11 };
const BREAKFAST_BEFORE = `${MORNING.until}:00`;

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
 * The morning's one suggestion: the usual breakfast until a breakfast is
 * recorded. A breakfast is a meal today timed before 11:00, or untimed. It
 * records what the person did, so an off day still shows it (PLAN-9).
 */
export function breakfastSuggestion({
  hour,
  today,
  usualMeals,
  usualBreakfastId,
}: {
  hour: number;
  today: Entry[];
  usualMeals: UsualMeal[];
  usualBreakfastId: string | null | undefined;
}): UsualMeal | null {
  if (hour < MORNING.from || hour >= MORNING.until) return null;
  const hadBreakfast = today.some(
    (e) => e.kind === "meal" && (e.local_time == null || e.local_time < BREAKFAST_BEFORE),
  );
  if (hadBreakfast) return null;
  return usualMeals.find((m) => m.id === usualBreakfastId) ?? null;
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

/**
 * The day Today shows: the URL's `?date=` when it is a real date before today,
 * otherwise today. Today is the profile's date, so there is no day after it.
 */
export function shownDay(requested: string | undefined, today: string): string {
  if (!requested || requested >= today) return today;
  const parsed = new Date(`${requested}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(requested)
    ? requested
    : today;
}

/** The screen's title for `day`: "Today", "Yesterday", or its weekday within a week. */
export function dayTitle(day: string, today: string): string {
  const back = (Date.parse(`${today}T00:00:00Z`) - Date.parse(`${day}T00:00:00Z`)) / 86_400_000;
  if (back <= 0) return "Today";
  if (back === 1) return "Yesterday";
  return new Date(`${day}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    ...(back < 7 ? { weekday: "long" } : { month: "short", day: "numeric" }),
  });
}

/** The season's week holding `today`, counting from 1 on its first day. */
export function seasonWeek(startsOn: string, today: string): number {
  const days =
    (Date.parse(`${today}T00:00:00Z`) - Date.parse(`${startsOn}T00:00:00Z`)) / 86_400_000;
  return Math.floor(days / 7) + 1;
}

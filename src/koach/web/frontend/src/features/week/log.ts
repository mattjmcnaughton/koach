import { readLog } from "@/features/log/EntryRows";
import type { Entry } from "@/features/log/measurements";
import { addDays } from "./dates";
import { type PlanItem, linkedEntries } from "./plans";

export type Filter =
  | "all"
  | "training"
  | "meals"
  | "drinks"
  | "reflections"
  | "measurements"
  | "plans";

// The Log's filters (UI-6), with Reflections from R2 beside the other kinds.
export const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "Everything" },
  { id: "training", label: "Training" },
  { id: "meals", label: "Meals" },
  { id: "drinks", label: "Drinks" },
  { id: "reflections", label: "Reflections" },
  { id: "measurements", label: "Measurements" },
  { id: "plans", label: "Plans" },
];

const KIND: Record<Exclude<Filter, "all" | "plans">, Entry["kind"]> = {
  training: "training_session",
  meals: "meal",
  drinks: "drink",
  reflections: "reflection",
  measurements: "measurement",
};

/** Whether the filter shows this entry. Plans shows plan items only, so no entry. */
export function shows(filter: Filter, entry: Entry): boolean {
  if (filter === "all") return true;
  if (filter === "plans") return false;
  return entry.kind === KIND[filter];
}

/** Oldest first within a day: timed entries by time, untimed ones after, by when saved. */
export function inDayOrder(entries: Entry[]): Entry[] {
  return [...entries].sort((a, b) => {
    const at = a.local_time ?? "99";
    const bt = b.local_time ?? "99";
    if (at !== bt) return at.localeCompare(bt);
    return a.created_at.localeCompare(b.created_at);
  });
}

/** The entries of each date, in day order. */
export function byDate(entries: Entry[]): Map<string, Entry[]> {
  const days = new Map<string, Entry[]>();
  for (const entry of entries) {
    const list = days.get(entry.local_date);
    if (list) list.push(entry);
    else days.set(entry.local_date, [entry]);
  }
  for (const [date, list] of days) days.set(date, inDayOrder(list));
  return days;
}

export type ShownDay = { date: string; entries: Entry[]; plans: PlanItem[] };

/**
 * The dates with something the filter shows, newest first. Everything and
 * Plans show plan items (PLAN-7: rest too); under Everything an entry an
 * outcome links shows through its plan item, not twice.
 */
export function shownDays(entries: Entry[], plans: PlanItem[], filter: Filter): ShownDay[] {
  const withPlans = filter === "all" || filter === "plans";
  const linked = withPlans ? linkedEntries(plans) : new Set<string>();
  const days = byDate(entries.filter((e) => shows(filter, e) && !linked.has(e.id)));
  const planned = new Map<string, PlanItem[]>();
  for (const item of withPlans ? plans : []) {
    planned.set(item.local_date, [...(planned.get(item.local_date) ?? []), item]);
  }
  const dates = new Set([...days.keys(), ...planned.keys()]);
  return [...dates]
    .sort((a, b) => b.localeCompare(a))
    .map((date) => ({ date, entries: days.get(date) ?? [], plans: planned.get(date) ?? [] }));
}

const COUNTED: [Entry["kind"], string, string][] = [
  ["training_session", "workout", "workouts"],
  ["meal", "meal", "meals"],
  ["drink", "drink", "drinks"],
  ["reflection", "reflection", "reflections"],
];

/**
 * A day in one line (mock 3): "1 workout · 3 meals · 2 drinks · 6,200 steps",
 * counting what is shown, with the day's steps by value; plan items count as
 * "N planned". Empty when nothing is shown.
 */
export function daySummary(entries: Entry[], plans: PlanItem[]): string {
  // A plan item done in part or whole, or linked to a session (which then
  // shows through it), is a workout; one still open is "planned".
  const did = (p: PlanItem) =>
    p.kind !== "rest" &&
    (!!p.outcome?.entry_id ||
      p.outcome?.outcome === "done" ||
      p.outcome?.outcome === "partly_done");
  const parts = COUNTED.flatMap(([kind, one, many]) => {
    const n =
      entries.filter((e) => e.kind === kind).length +
      (kind === "training_session" ? plans.filter(did).length : 0);
    return n ? [`${n} ${n === 1 ? one : many}`] : [];
  });
  const steps = entries.find((e) => e.measurement?.kind === "steps")?.measurement?.value;
  if (steps != null) parts.push(`${Number(steps).toLocaleString("en-US")} steps`);
  const others = entries.filter(
    (e) => e.kind === "measurement" && e.measurement?.kind !== "steps",
  ).length;
  if (others) parts.push(`${others} ${others === 1 ? "measurement" : "measurements"}`);
  const open = plans.filter((p) => !p.outcome).length;
  if (open) parts.push(`${open} planned`);
  return parts.join(" · ");
}

/**
 * A week's log, one range read each of entries, training sessions and plan
 * items. Week and each page of the Log read a week this way, under the "entries" key, so a save or
 * an agent's write refreshes both together.
 */
export async function readWeek(start: string) {
  return { start, ...(await readLog(start, addDays(start, 6))) };
}

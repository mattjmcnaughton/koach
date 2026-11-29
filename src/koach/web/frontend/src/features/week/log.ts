import { readLog } from "@/features/log/EntryRows";
import type { Entry } from "@/features/log/measurements";
import { addDays } from "./dates";
import { type PlanItem, linkedEntries } from "./plans";

export type Filter = "all" | "training" | "meals" | "drinks" | "measurements" | "plans";

// Earlier's filters (UI-6), in the PRD's order. Reflections join in R2, by
// adding a filter with its `ready` set once they land.
export const FILTERS: { id: Filter; label: string; ready: boolean }[] = [
  { id: "all", label: "Everything", ready: true },
  { id: "training", label: "Training", ready: true },
  { id: "meals", label: "Meals", ready: true },
  { id: "drinks", label: "Drinks", ready: true },
  { id: "measurements", label: "Measurements", ready: true },
  { id: "plans", label: "Plans", ready: true },
];

const KIND: Record<Exclude<Filter, "all" | "plans">, Entry["kind"]> = {
  training: "training_session",
  meals: "meal",
  drinks: "drink",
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

/**
 * A week's log, one range read each of entries, training sessions and plan
 * items. Week and each Earlier page read a week this way, under the "entries" key, so a save or
 * an agent's write refreshes both together.
 */
export async function readWeek(start: string) {
  return { start, ...(await readLog(start, addDays(start, 6))) };
}

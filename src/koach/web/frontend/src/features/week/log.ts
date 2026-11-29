import type { Entry } from "@/features/log/measurements";

export type Filter = "all" | "training" | "meals" | "drinks" | "measurements" | "plans";

// Earlier's filters (UI-6), in the PRD's order. Training waits for training
// sessions (T13) and Plans for plan items (T15): each turns on by setting its
// `ready` once its ticket lands. Reflections join in R2.
export const FILTERS: { id: Filter; label: string; ready: boolean }[] = [
  { id: "all", label: "Everything", ready: true },
  { id: "training", label: "Training", ready: false },
  { id: "meals", label: "Meals", ready: true },
  { id: "drinks", label: "Drinks", ready: true },
  { id: "measurements", label: "Measurements", ready: true },
  { id: "plans", label: "Plans", ready: false },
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

/** The dates with something the filter shows, newest first. */
export function shownDates(entries: Entry[], filter: Filter): [string, Entry[]][] {
  return [...byDate(entries.filter((e) => shows(filter, e)))].sort(([a], [b]) =>
    b.localeCompare(a),
  );
}

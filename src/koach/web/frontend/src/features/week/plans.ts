import type { components } from "@/lib/api.gen";

// Plan items and planned rest (T15, PLAN-1 to PLAN-7). Week and each Earlier
// page read a week's plan items in one range read, beside its entries and
// sessions (readLog in features/log/EntryRows.tsx), never one per day, and
// Today reads today's the same way. Each day then shows
// its planned rest and planned workouts with the pills of design.md: dashed for
// planned and not recorded, filled for an outcome, and sky for planned rest.

export type PlanItem = components["schemas"]["PlanItemOut"];
export type Outcome = NonNullable<PlanItem["outcome"]>;
export type OutcomeKind = Outcome["outcome"];

export type DayPlans = { workouts: PlanItem[]; rest: PlanItem | null };

const NOTHING: DayPlans = { workouts: [], rest: null };

/** The plan items of each date, rest apart from workouts. */
export function plansByDate(items: PlanItem[]): (date: string) => DayPlans {
  const days = new Map<string, DayPlans>();
  for (const item of items) {
    const day = days.get(item.local_date) ?? { workouts: [], rest: null };
    if (item.kind === "rest") day.rest = item;
    else day.workouts.push(item);
    days.set(item.local_date, day);
  }
  return (date) => days.get(date) ?? NOTHING;
}

/** An open day has nothing planned and no planned rest (UI-5); off days join in R2. */
export function isOpen(plans: DayPlans): boolean {
  return plans.workouts.length === 0 && !plans.rest;
}

/** The entries an outcome links, which show through their plan item instead. */
export function linkedEntries(items: PlanItem[]): Set<string> {
  return new Set(items.flatMap((p) => (p.outcome?.entry_id ? [p.outcome.entry_id] : [])));
}

/**
 * A day's mark in Week's strip (mock 3): done once a workout is recorded or a
 * planned one is done in part or whole; otherwise planned while a workout
 * waits; otherwise rest when rest is planned. A skipped plan marks nothing.
 */
export type DayMark = "done" | "planned" | "rest" | null;
export function dayMark(plans: DayPlans, recorded: number): DayMark {
  const did = (p: PlanItem) =>
    p.outcome?.outcome === "done" || p.outcome?.outcome === "partly_done";
  if (recorded > 0 || plans.workouts.some(did)) return "done";
  if (plans.workouts.some((p) => !p.outcome)) return "planned";
  if (plans.rest) return "rest";
  return null;
}

/** "2 sessions recorded, 4 planned to come": the week in one line (mock 3). */
export function weekSummary(recorded: number, toCome: number): string {
  const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
  const parts = [
    ...(recorded ? [`${count(recorded, "session")} recorded`] : []),
    ...(toCome ? [`${toCome} planned to come`] : []),
  ];
  return parts.length ? parts.join(", ") : "Nothing recorded or planned yet";
}

export const OUTCOME_LABELS: Record<OutcomeKind, string> = {
  done: "Done",
  partly_done: "Partly done",
  skipped: "Skipped",
  replaced: "Replaced",
};

/** Filled pills read an outcome back in full; colour carries which (design.md). */
export const OUTCOME_TONES: Record<OutcomeKind, string> = {
  done: "bg-pine-soft text-pine-strong",
  partly_done: "bg-honey-soft text-honey",
  skipped: "bg-stone-soft text-muted",
  replaced: "bg-plum-soft text-plum",
};

/** A plan item's title: the workout's name, or "Rest day". */
export function planTitle(item: PlanItem): string {
  return item.workout?.name ?? "Rest day";
}

/**
 * What a date's unlinked sessions (the caller leaves linked ones out) offer to
 * its unrecorded plan items, by plan item ID; Koach assumes nothing, and the
 * person's tap records it.
 * - A planned workout is offered the first session of its activity type, to
 *   mark done: the one-tap choice an agent's `fulfils: "auto"` leaves when two
 *   plans match, or for `other` (D6).
 * - Planned rest is offered the first session, to mark replaced (PLAN-11),
 *   when no planned workout matches one.
 */
export function planOffers(
  plans: DayPlans,
  workouts: { id: string; activity_type?: string }[],
): Map<string, string> {
  const offers = new Map<string, string>();
  for (const item of plans.workouts) {
    const match = workouts.find((w) => w.activity_type === item.workout?.activity_type);
    if (!item.outcome && match) offers.set(item.id, match.id);
  }
  if (plans.rest && !plans.rest.outcome && offers.size === 0 && workouts[0]) {
    offers.set(plans.rest.id, workouts[0].id);
  }
  return offers;
}

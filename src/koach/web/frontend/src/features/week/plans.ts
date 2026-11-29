// The seam for plan items and planned rest (T15, PLAN-1 to PLAN-7). Until T15
// lands nothing is planned, so every day reads as open. T15 replaces `usePlans`
// with one read of the week's plan items (`from` to `to`), never one per day,
// and the day row and Earlier render `DayPlans` with the pills in design.md:
// dashed for planned and not recorded, filled for an outcome, a sky card for
// planned rest. It also gives future days their "+" (Plan something, Rest day).

export type DayPlans = { items: never[]; rest: boolean };

const NOTHING: DayPlans = { items: [], rest: false };

/** The plan items and planned rest of each date from `from` to `to`. */
export function usePlans(_from: string, _to: string): (date: string) => DayPlans {
  return () => NOTHING;
}

/** An open day has nothing planned and no planned rest (UI-5); off days join in R2. */
export function isOpen(plans: DayPlans): boolean {
  return plans.items.length === 0 && !plans.rest;
}

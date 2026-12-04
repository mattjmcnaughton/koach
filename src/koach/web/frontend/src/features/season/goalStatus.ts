import type { ApiResult } from "@/lib/api";
import { type Goal, type Units, clock, goalGap, goalValueText, shortDate } from "./format";
import type { RecordMark } from "./progress";

export type GoalStatus = ApiResult<"/api/goal-status">["goals"][number];
export type GoalWeek = GoalStatus["weeks"][number];

function nothingYet(goal: Goal): string {
  // An achievement counts from the day it was created (T71).
  const since = goal.kind === "reach" ? ` since ${shortDate(goal.counts_from)}` : "";
  if (goal.reads === "best_time") return `no runs${since}`;
  if (goal.reads === "personal_record") return `no sets${since}`;
  if (goal.reads === "body_weight") return "no weigh-ins";
  return "no values";
}

function windowOver(goal: Goal, status: GoalStatus): boolean {
  return goal.end_date != null && status.as_of > goal.end_date;
}

/**
 * The goal card's status line (design.md, Goal card): "Not yet · best 25.4 min",
 * "Reached Nov 22", "Holding · 76.4 kg on Nov 26", "Kept · 3 of 4 weeks recorded".
 * It shows the date of its evidence and never how long (SEA-12).
 */
export function goalStatusLine(goal: Goal, status: GoalStatus, units: Units): string {
  const approx = status.estimated ? "≈ " : "";
  const v = status.value;
  const shown = v ? `${approx}${goalValueText(goal, v.value, units)}` : null;
  const on = v ? shortDate(v.on_date) : "";
  const weeks = `${status.weeks_recorded ?? 0} of ${status.weeks_total ?? 0} weeks recorded`;
  // An achievement counts from the day it was created; a better value from
  // before then shows beside it and never reaches it (T71).
  const ever = status.all_time_best;
  const allTime =
    ever && (!v || ever.value !== v.value || ever.on_date !== v.on_date)
      ? ` · all-time ${goalValueText(goal, ever.value, units)} on ${shortDate(ever.on_date)}`
      : "";
  switch (status.state) {
    case "reached": {
      // A best time says what it was: "Reached Nov 28 · 49:08 · 7:54/mi".
      const time = goal.reads === "best_time" && shown ? ` · ${shown}` : "";
      return `Reached ${on}${status.estimated ? " ≈" : ""}${time}`.trim();
    }
    case "not_yet":
      return `Not yet · ${shown ? `best ${shown}` : nothingYet(goal)}${allTime}`;
    case "not_reached_by":
      return `Not reached by ${goal.end_date ? shortDate(goal.end_date) : ""} · ${shown ? `best ${shown}` : nothingYet(goal)}${allTime}`;
    case "holding":
      return `Holding · ${shown} on ${on}`;
    case "slipped":
      return `Slipped · ${shown} on ${on}`;
    case "kept":
      return `Kept · ${weeks}`;
    case "not_kept":
      return `Not kept · ${weeks}`;
    default: {
      const ended =
        goal.end_date != null && status.weeks_total != null && status.as_of > goal.end_date;
      if (ended) return `Not known · ${weeks}`;
      if (!v) return "Not known";
      const last = goal.reads === "body_weight" ? "last weigh-in" : "last value";
      return `Not known · ${last} ${on}`;
    }
  }
}

/**
 * A goal's lead number and the few words after it (mock 4): "81 kg" then
 * "best · 1 kg to go", "132.5 kg × 3" then "best · 7.5 kg to go", "56 bpm"
 * then "holding · Nov 28". With nothing recorded the number is null and the
 * words say what is missing, never a zero (constitution 1.1).
 */
export function goalStat(
  goal: Goal,
  status: GoalStatus,
  units: Units,
): { value: string | null; note: string } {
  const v = status.value;
  let value: string | null = null;
  if (v) {
    const approx = status.estimated ? "≈ " : "";
    // The pace and the reps follow a time and a load in the full status line;
    // the lead number keeps to what the goal names.
    if (goal.reads === "best_time") value = `${approx}${clock(Number(v.value))}`;
    else if (goal.reads === "personal_record")
      value = `${approx}${goalValueText(goal, v.value, units)} × ${goal.reps}`;
    else value = `${approx}${goalValueText(goal, v.value, units)}`;
  }
  const on = v ? shortDate(v.on_date) : "";
  const gap = goalGap(goal, status.state, v, units);
  const weeks = `${status.weeks_recorded ?? 0} of ${status.weeks_total ?? 0} weeks recorded`;
  switch (status.state) {
    case "reached":
      return { value, note: `reached ${on}` };
    case "not_yet":
      return { value, note: v ? (gap ? `best · ${gap} to go` : "best") : nothingYet(goal) };
    case "not_reached_by":
      return {
        value,
        note: `${v ? "best · " : `${nothingYet(goal)} · `}not reached by ${shortDate(goal.end_date ?? status.as_of)}`,
      };
    case "holding":
      return { value, note: `holding · ${on}` };
    case "slipped": {
      const over =
        goal.direction === "at_most" ||
        (goal.direction === "between" &&
          v != null &&
          goal.threshold_high != null &&
          Number(v.value) > Number(goal.threshold_high));
      return { value, note: gap ? `slipped · ${gap} ${over ? "over" : "under"}` : "slipped" };
    }
    case "kept":
      return { value: value ?? "Kept", note: value ? `kept · ${weeks}` : weeks };
    case "not_kept":
      return { value: value ?? "Not kept", note: value ? `not kept · ${weeks}` : weeks };
    default:
      // Once a keep window is over, how much of it was recorded is the news.
      if (windowOver(goal, status) && status.weeks_total != null)
        return { value, note: `not known · ${weeks}` };
      return {
        value,
        note: v
          ? `not known · ${goal.reads === "body_weight" ? "last weigh-in" : "last value"} ${on}`
          : nothingYet(goal),
      };
  }
}

/** Colour carries the state (design.md, UI-4): grey unknown, ink not yet, pine met, honey slipped. */
export function goalStatusTone(status: GoalStatus): string {
  switch (status.state) {
    case "reached":
    case "holding":
    case "kept":
      return "text-pine-strong";
    case "slipped":
    case "not_kept":
      return "text-honey";
    case "not_known":
      return "text-faint";
    default:
      return status.value ? "text-ink" : "text-faint";
  }
}

/** "Last 4 weeks" while the window runs, "Its last 6 weeks" once it is over. */
export function weeksCaption(goal: Goal, status: GoalStatus): string {
  const n = status.weeks.length;
  const over = windowOver(goal, status);
  const weeks = `${n} week${n === 1 ? "" : "s"}`;
  return over ? `Its last ${weeks}` : `Last ${weeks}`;
}

const WEEK_WORD = { held: "held", slipped: "slipped", not_recorded: "not recorded" } as const;
// A week reuses the habit record's shapes: held filled, slipped a hollow ring.
const WEEK_MARK = { held: "reached", slipped: "recorded", not_recorded: "not_recorded" } as const;

/** The weeks as recent-record marks, so Season keeps one set of shapes and one key. */
export function weekMarks(status: GoalStatus): RecordMark[] {
  return status.weeks.map((w) => ({
    period_start: w.first,
    period_end: w.last,
    mark: WEEK_MARK[w.state],
  }));
}

/** The weekly marks in words, for screen readers. */
export function weeksLabel(goal: Goal, status: GoalStatus): string {
  const parts = status.weeks.map((w) => `week of ${shortDate(w.first)} ${WEEK_WORD[w.state]}`);
  return `${weeksCaption(goal, status)}: ${parts.join(", ")}`;
}

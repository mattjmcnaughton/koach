import type { ApiResult } from "@/lib/api";
import type { Exercise, Units } from "./format";

export type Session = ApiResult<"/api/training-sessions">["training_sessions"][number];

/** A session that served a goal, as the goal card lists it (T75). */
export type Served = { id: string; day: string; what: string; focus: boolean };

const ACTIVITY: Record<Session["activity_type"], string> = {
  strength: "Strength",
  run: "Run",
  ride: "Ride",
  walk: "Walk",
  ruck: "Ruck",
  other: "Training",
};

/** "Squat, Deadlift", "Bench Press +2", "Run 6.2 mi", "Ruck". */
export function sessionWhat(session: Session, exercises: Exercise[], units: Units): string {
  const names = [
    ...new Set(
      session.sets.map((s) => exercises.find((e) => e.id === s.exercise_id)?.name).filter(Boolean),
    ),
  ] as string[];
  if (names.length > 0) {
    const more = names.length > 2 ? ` +${names.length - 2}` : "";
    return `${names.slice(0, 2).join(", ")}${more}`;
  }
  const label = ACTIVITY[session.activity_type];
  if (session.distance_m == null) return label;
  const metres = Number(session.distance_m);
  const distance = units === "us" ? metres / 1609.344 : metres / 1000;
  return `${label} ${distance.toLocaleString("en-US", { maximumFractionDigits: 1 })} ${units === "us" ? "mi" : "km"}`;
}

/**
 * The finished sessions that served each goal, oldest first, the focus marked.
 * A session still in progress is not in the log yet (T74), and an undecided or
 * No goal session served nothing (T72).
 */
export function servedByGoal(
  sessions: Session[],
  exercises: Exercise[],
  units: Units,
): Map<string, Served[]> {
  const byGoal = new Map<string, Served[]>();
  for (const session of sessions) {
    if (session.started_at && !session.finished_at) continue;
    if (session.goal_links !== "linked") continue;
    const day = new Date(`${session.local_date}T12:00:00`).toLocaleDateString("en-US", {
      weekday: "short",
    });
    const what = sessionWhat(session, exercises, units);
    for (const link of session.goals ?? []) {
      const list = byGoal.get(link.goal_id) ?? [];
      list.push({ id: session.id, day, what, focus: link.is_focus });
      byGoal.set(link.goal_id, list);
    }
  }
  return byGoal;
}

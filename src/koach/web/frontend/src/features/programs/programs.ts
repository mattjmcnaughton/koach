import type { Preview } from "@/components/ConfirmSheet";
import type { components } from "@/lib/api.gen";

// Programs on screen (T49, PROP-1, PROP-2): a program is a sequence of
// workouts by week and weekday. The person sees programs and starts them; the
// workouts a start plans are ordinary plan items marked with the program and
// week. There is no program editor by hand: programs arrive as offers.

export type Program = components["schemas"]["ProgramOut"];
type StartPreview = components["schemas"]["StartPreviewOut"];
type PlannedWorkout = components["schemas"]["PlannedWorkoutOut"];
type LeftOut = components["schemas"]["LeftOutOut"];

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

/** "Strength block · week 4", for a workout a program planned; it stays once removed (Q17). */
export function programMark(workout: Pick<PlannedWorkout, "program"> | null): string | null {
  const program = workout?.program;
  return program ? `${program.name} · week ${program.week}` : null;
}

const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");

/** "Mon 7 Dec", as the server writes a preview's lines. */
export function dayLabel(iso: string): string {
  const day = new Date(`${iso}T12:00:00Z`);
  return `${WEEKDAYS[(day.getUTCDay() + 6) % 7]} ${day.getUTCDate()} ${MONTHS[day.getUTCMonth()]}`;
}

const REASONS: Record<LeftOut["reason"], string> = {
  before_start: "before the start",
  off_day: "off day",
  template_removed: "workout removed",
};

/**
 * A start's confirmation: each workout it plans, then each slot it leaves out
 * and why (Q10 and Q11 defaults, awaiting Matt), counting only what it plans.
 */
export function startConfirmation(preview: StartPreview): Preview {
  const left = preview.left_out.map(
    (l) =>
      `${dayLabel(l.on_date)} · ${l.template_name} · week ${l.week} · Not planned: ${REASONS[l.reason]}`,
  );
  return { lines: [...preview.lines, ...left], count: preview.count, basis: preview.basis };
}

/** A program's slots by week, each week's in weekday order: "Mon · Upper A". */
export function slotsByWeek(program: Program): { week: number; slots: string[] }[] {
  return Array.from({ length: program.weeks }, (_, i) => {
    const slots = program.slots
      .filter((s) => s.week === i + 1)
      .sort((a, b) => a.weekday - b.weekday || a.position - b.position)
      .map(
        (s) =>
          `${WEEKDAYS[s.weekday - 1]} · ${s.template_name}${s.template_removed ? " (removed)" : ""}`,
      );
    return { week: i + 1, slots };
  });
}

export const workouts = (n: number) => `${n} workout${n === 1 ? "" : "s"}`;

/** "4 weeks · 8 workouts". */
export function programLine(program: Program): string {
  return `${program.weeks} week${program.weeks === 1 ? "" : "s"} · ${workouts(program.slots.length)}`;
}

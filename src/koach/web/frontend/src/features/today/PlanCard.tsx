import type { Goal } from "@/features/season/format";
import type { GoalStatus } from "@/features/season/goalStatus";
import type { SetTargetOut } from "@/features/training/templates";
import {
  type Exercise,
  type RecordedSet,
  type Session,
  type Units,
  activityLabel,
  ruckExercise,
  sessionDetail,
} from "@/features/training/training";
import { RunForecast } from "@/features/weather/Weather";
import { OutcomePill, changeLink } from "@/features/week/PlanRows";
import type { OutcomeKind, PlanItem } from "@/features/week/plans";
import { Icon, card, primaryButton, secondaryButton } from "@/ui";
import { SplitsLine } from "./SplitsLine";
import {
  changedLoad,
  changedReps,
  distanceText,
  doneAmount,
  focusOf,
  isSegments,
  offPace,
  paceClock,
  paceUnit,
  planParts,
  recordedLoad,
  segmentPace,
} from "./planText";
import { steadyTarget } from "./splits";

export type CardAction =
  | "start"
  | "as_planned"
  | "record_run"
  | "record_ruck"
  | "open"
  | OutcomeKind;

/**
 * A planned workout on Today (T73), as in the prototype: ◎ its focus goal
 * with best, gap and today's target, the plan in short lines, then the ways
 * to record it (mock 1): one filled action, ▶ Start workout (T74) or Record
 * run, then Done as planned; tapping the card opens its sheet for Partly,
 * Skipped, Something else, Change the plan and Tell Koach (Matt, 4 Dec).
 * While its workout is in progress, Resume workout. A
 * run shows the forecast at its planned hour (T78). Recorded, it shows the outcome, what was
 * done (a value off the plan in honey), and the best and gap as they read now.
 */
export function PlanCard({
  item,
  today,
  units,
  library,
  goals,
  statuses,
  session,
  pending,
  live,
  onAction,
}: {
  item: PlanItem;
  today: string;
  units: Units;
  library: Map<string, Exercise>;
  goals: Goal[];
  statuses: GoalStatus[];
  session: Session | undefined;
  /** The action in flight for this card, if any. */
  pending: CardAction | null;
  /** Its workout is in progress (T74): Resume replaces the ways to record it. */
  live: boolean;
  onAction: (action: CardAction) => void;
}) {
  const workout = item.workout;
  if (!workout) return null;
  const run = workout.activity_type === "run";
  // A ruck with nothing planned set by set is recorded as its time, pack and distance.
  const ruck =
    workout.activity_type === "ruck" &&
    !workout.exercises.length &&
    !!ruckExercise(library.values());
  const recorded = item.outcome != null;
  const come = item.local_date <= today;
  const focus = focusOf(workout, goals, statuses, library, units);
  const targets = new Map<string, SetTargetOut>(
    workout.exercises.flatMap((e) => e.sets.map((s) => [s.id, s] as const)),
  );

  return (
    <article
      aria-label={workout.name}
      className={`${card} transition-colors duration-300 ${recorded ? "bg-pine-soft/60" : ""}`}
    >
      <button
        type="button"
        onClick={() => onAction("open")}
        className="flex w-full items-start justify-between gap-2 text-left"
      >
        <span>
          <span className="block text-xs text-muted">
            {activityLabel(workout.activity_type)} · planned
          </span>
          <span className="mt-0.5 block font-display text-2xl leading-7 font-medium">
            {workout.name}
          </span>
        </span>
        {live ? (
          <span className="shrink-0 rounded-full bg-pine px-2.5 py-1 text-2xs font-semibold text-on-pine">
            In progress
          </span>
        ) : (
          <OutcomePill item={item} today={today} />
        )}
      </button>

      {/* The focus goal in one sentence-case line (A3). */}
      {focus && (
        <p className="mt-2 text-sm text-pine-strong">
          <span className="font-semibold">Focus: {focus.goal.title}</span>
          <span className="text-muted">
            {" · best "}
            <span className="tabular-nums">{focus.best}</span>
            {focus.gap !== "–" && (
              <>
                {" · "}
                <span className="tabular-nums">{focus.gap}</span>
                {/^(Reached|Holding)$/.test(focus.gap) ? "" : " to go"}
              </>
            )}
            {focus.today ? ` · today ${focus.today}` : ""}
          </span>
        </p>
      )}

      {/* The forecast at its planned hour, until it's recorded (T78). */}
      {run && !recorded && <RunForecast date={item.local_date} localTime={item.local_time} />}

      <div className="mt-2 text-base leading-6 tabular-nums">
        {recorded && session && session.activity_type === "ruck" ? (
          <p className="text-sm text-muted">{sessionDetail(session, units)}</p>
        ) : recorded && session ? (
          <div className="text-sm text-muted">
            <Done session={session} targets={targets} library={library} units={units} />
            <SplitsLine
              splits={session.splits ?? []}
              target={steadyTarget(workout, library)}
              units={units}
            />
          </div>
        ) : workout.exercises.length ? (
          planParts(workout, library, units).map((part, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: exercises in plan order
            <p key={i}>
              {part.name && `${part.name} `}
              <span className="text-muted">
                {part.amount}
                {part.load ? " at" : ""}
              </span>
              {part.load ? ` ${part.load}` : ""}
            </p>
          ))
        ) : (
          <p>{activityLabel(workout.activity_type)}</p>
        )}
      </div>

      {live ? (
        // Before `recorded`: the plan may be marked another way while its
        // workout is still open, and Resume stays the way back in (T74).
        <div className="mt-3">
          <button
            type="button"
            onClick={() => onAction("start")}
            className={`${primaryButton} w-full`}
          >
            <Icon name="play" className="size-3.5" />
            Resume workout
          </button>
        </div>
      ) : recorded ? (
        <div className="mt-1 text-center">
          <button type="button" onClick={() => onAction("open")} className={changeLink}>
            Open workout
          </button>
        </div>
      ) : come ? (
        <div className="mt-4 flex gap-1.5">
          <button
            type="button"
            disabled={!!pending}
            aria-busy={pending === "start"}
            onClick={() => onAction(run ? "record_run" : ruck ? "record_ruck" : "start")}
            className={`${primaryButton} min-w-0 flex-1 px-3 whitespace-nowrap`}
          >
            {!run && !ruck && <Icon name="play" className="size-3.5" />}
            {run
              ? "Record run"
              : ruck
                ? "Record ruck"
                : pending === "start"
                  ? "Starting…"
                  : "Start workout"}
          </button>
          <button
            type="button"
            disabled={!!pending}
            aria-busy={pending === "as_planned"}
            onClick={() => onAction("as_planned")}
            className={`${secondaryButton} min-w-0 flex-1 px-3 whitespace-nowrap`}
          >
            {pending === "as_planned" ? "Saving…" : "Done as planned"}
          </button>
        </div>
      ) : null}
    </article>
  );
}

/** What was done: "Bench press 5, 5, 4 @ 175", a value off the plan in honey. */
function Done({
  session,
  targets,
  library,
  units,
}: {
  session: Session;
  targets: Map<string, SetTargetOut>;
  library: Map<string, Exercise>;
  units: Units;
}) {
  const groups: { exercise: Exercise | undefined; sets: RecordedSet[] }[] = [];
  // Warm-ups aside, as the plan's lines read (T74).
  const working = session.sets.filter((s) => s.set_type !== "warm_up");
  for (const set of working.length ? working : session.sets) {
    const last = groups[groups.length - 1];
    if (last && last.sets[0].exercise_id === set.exercise_id) last.sets.push(set);
    else groups.push({ exercise: library.get(set.exercise_id), sets: [set] });
  }
  if (!groups.length) return <p>Recorded</p>;
  return (
    <>
      {groups.map(({ exercise, sets }, i) => {
        if (isSegments(exercise)) {
          return (
            // biome-ignore lint/suspicious/noArrayIndexKey: groups in session order
            <p key={i}>
              {sets.map((s, j) => {
                const target = s.set_target_id ? targets.get(s.set_target_id) : undefined;
                const metres = s.distance_m != null ? Number(s.distance_m) : null;
                const pace = segmentPace(s.duration_seconds, metres);
                return (
                  // biome-ignore lint/suspicious/noArrayIndexKey: sets in order
                  <span key={j}>
                    {j > 0 && " · "}
                    {pace ? (
                      <span className={offPace(pace, target) ? "font-semibold text-honey" : ""}>
                        {paceClock(pace, units)}
                      </span>
                    ) : metres != null ? (
                      distanceText(metres, units)
                    ) : (
                      "–"
                    )}
                  </span>
                );
              })}
              {sets.some((s) => s.duration_seconds != null) ? ` ${paceUnit(units)}` : ""}
            </p>
          );
        }
        // Each set's load as read: a kept plan load reads as planned, rounded (redesign 22).
        const loads = [
          ...new Set(
            sets.map((s) => recordedLoad(s, targets.get(s.set_target_id ?? ""), exercise)),
          ),
        ];
        const [load] = loads;
        return (
          // biome-ignore lint/suspicious/noArrayIndexKey: groups in session order
          <p key={i}>
            {exercise?.name ?? "Exercise"}{" "}
            {sets.map((s, j) => {
              const target = s.set_target_id ? targets.get(s.set_target_id) : undefined;
              return (
                // biome-ignore lint/suspicious/noArrayIndexKey: sets in order
                <span key={j}>
                  {j > 0 && ", "}
                  <span className={changedReps(s, target) ? "font-semibold text-honey" : ""}>
                    {doneAmount(s, exercise, units)}
                  </span>
                </span>
              );
            })}
            {loads.length === 1 && load != null && load !== "BW" && (
              <span
                className={
                  sets.some((s) => changedLoad(s, targets.get(s.set_target_id ?? ""), exercise))
                    ? "font-semibold text-honey"
                    : ""
                }
              >
                {` @ ${load} ${exercise?.unit ?? "kg"}`}
              </span>
            )}
          </p>
        );
      })}
    </>
  );
}

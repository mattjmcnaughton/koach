import { useConversationOpener } from "@/components/TellKoach";
import type { Goal } from "@/features/season/format";
import type { GoalStatus } from "@/features/season/goalStatus";
import type { SetTargetOut } from "@/features/training/templates";
import {
  type Exercise,
  type RecordedSet,
  type Session,
  type Units,
  activityLabel,
} from "@/features/training/training";
import { RunForecast } from "@/features/weather/Weather";
import { OutcomePill, changeLink } from "@/features/week/PlanRows";
import type { OutcomeKind, PlanItem } from "@/features/week/plans";
import { primaryButton, secondaryButton } from "@/ui";
import { SplitsLine } from "./SplitsLine";
import {
  changedLoad,
  changedReps,
  distanceText,
  focusOf,
  isSegments,
  loadText,
  offPace,
  paceClock,
  paceUnit,
  planLines,
  segmentPace,
} from "./planText";
import { steadyTarget } from "./splits";

// The quiet ways to record it, in one line at 390 wide, as in the prototype.
const row = "min-w-0 px-1.5 text-[0.8125rem] whitespace-nowrap";

export type CardAction = "start" | "as_planned" | "record_run" | "open" | "change" | OutcomeKind;

/**
 * A planned workout on Today (T73), as in the prototype: ◎ its focus goal
 * with best, gap and today's target, the plan in short lines, then the ways
 * to record it. A lift: ▶ Start workout (T74), then Did it as planned, Skipped
 * and Something else; while its workout is in progress, Resume workout. A
 * run: Record run, Did it as planned and Skipped, under the forecast at its
 * planned hour (T78).
 * Change the plan… is a quiet link. Recorded, it shows the outcome, what was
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
  const { openNew } = useConversationOpener();
  const workout = item.workout;
  if (!workout) return null;
  const run = workout.activity_type === "run";
  const recorded = item.outcome != null;
  const come = item.local_date <= today;
  const focus = focusOf(workout, goals, statuses, library, units);
  const targets = new Map<string, SetTargetOut>(
    workout.exercises.flatMap((e) => e.sets.map((s) => [s.id, s] as const)),
  );
  const tone = run ? "bg-sage-soft text-sage" : "bg-pine-soft text-pine-strong";

  return (
    <article
      aria-label={workout.name}
      className={`rounded-3xl p-4 shadow-soft transition-colors duration-300 ${recorded ? "bg-pine-soft/60" : "bg-card"}`}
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
          <span className="block font-display text-2xl leading-tight font-medium">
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

      {focus && (
        <section aria-label="Focus" className={`mt-3 rounded-2xl px-3 py-2.5 ${tone}`}>
          <p className="text-2xs font-bold tracking-wide uppercase">◎ Focus · {focus.goal.title}</p>
          <dl className="mt-1 grid grid-cols-[1fr_1fr_1.3fr] gap-1.5 text-2xs text-muted">
            <div>
              <dt>Best</dt>
              <dd className="text-base font-semibold text-ink tabular-nums">{focus.best}</dd>
            </div>
            <div>
              <dt>Gap</dt>
              <dd className="text-base font-semibold text-ink tabular-nums">{focus.gap}</dd>
            </div>
            <div>
              <dt>Today</dt>
              <dd className="text-base leading-tight font-semibold text-ink">
                {focus.today ?? "–"}
              </dd>
            </div>
          </dl>
        </section>
      )}

      {/* The forecast at its planned hour, until it's recorded (T78). */}
      {run && !recorded && <RunForecast date={item.local_date} localTime={item.local_time} />}

      <div className="mt-2 text-sm leading-relaxed text-muted">
        {recorded && session ? (
          <>
            <Done session={session} targets={targets} library={library} units={units} />
            <SplitsLine
              splits={session.splits ?? []}
              target={steadyTarget(workout, library)}
              units={units}
            />
          </>
        ) : workout.exercises.length ? (
          planLines(workout, library, units).map((line) => <p key={line}>{line}</p>)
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
            className={`${primaryButton} min-h-12 w-full text-base`}
          >
            ▶︎ Resume workout
          </button>
        </div>
      ) : recorded ? (
        <div className="mt-1 text-center">
          <button type="button" onClick={() => onAction("open")} className={changeLink}>
            Open workout
          </button>
        </div>
      ) : come ? (
        <div className="mt-3 space-y-2">
          <button
            type="button"
            disabled={!!pending}
            aria-busy={pending === "start"}
            onClick={() => onAction(run ? "record_run" : "start")}
            className={`${primaryButton} min-h-12 w-full text-base`}
          >
            {run ? "Record run" : pending === "start" ? "Starting…" : "▶︎ Start workout"}
          </button>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!!pending}
              aria-busy={pending === "as_planned"}
              onClick={() => onAction("as_planned")}
              className={`${secondaryButton} ${row} flex-[1.4]`}
            >
              {pending === "as_planned" ? "Saving…" : "Did it as planned"}
            </button>
            <button
              type="button"
              disabled={!!pending}
              onClick={() => onAction("skipped")}
              className={`${secondaryButton} ${row} flex-1`}
            >
              Skipped
            </button>
            {!run && (
              <button
                type="button"
                disabled={!!pending}
                onClick={() => onAction("replaced")}
                className={`${secondaryButton} ${row} flex-[1.4]`}
              >
                Something else
              </button>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-center gap-x-4">
            {/* A new chat about this workout, its words ready to finish (T81). */}
            <button
              type="button"
              onClick={() => openNew(`${workout.name}: as planned, except `)}
              className={`${changeLink} inline-flex items-center gap-1.5 text-plum`}
            >
              <span className="size-1.5 rounded-full bg-plum" aria-hidden="true" />
              Tell Koach how it went
            </button>
            {workout.activity_type === "strength" && (
              <button type="button" onClick={() => onAction("change")} className={changeLink}>
                Change the plan…
              </button>
            )}
          </div>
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
        const loads = [...new Set(sets.map((s) => s.load_kg))];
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
                    {s.reps ?? "–"}
                  </span>
                </span>
              );
            })}
            {loads.length === 1 && load != null && loadText(load, exercise) !== "BW" && (
              <span
                className={
                  sets.some((s) => changedLoad(s, targets.get(s.set_target_id ?? "")))
                    ? "font-semibold text-honey"
                    : ""
                }
              >
                {` @ ${loadText(load, exercise)}`}
              </span>
            )}
          </p>
        );
      })}
    </>
  );
}

import type { Series } from "@/features/charts/series";
import { Icon, IconButton, secondaryButton } from "@/ui";
import { GoalChartPreview } from "./GoalChart";
import { LinkChips, useServe } from "./Links";
import { RecordMarks } from "./RecordMarks";
import {
  type Exercise,
  type Goal,
  type SystemNode,
  type Units,
  goalGap,
  goalKindLine,
  goalThreshold,
} from "./format";
import {
  type GoalStatus,
  goalStatusLine,
  goalStatusTone,
  weekMarks,
  weeksCaption,
  weeksLabel,
} from "./goalStatus";
import type { Served } from "./served";

export type GoalActions = {
  editGoal: (goal: Goal) => void;
  addValue: (goal: Goal) => void;
  /** Add a system, already serving these goals. */
  addSystem: (goalIds: string[]) => void;
  /** The goal's full chart (T87). */
  openChart: (goal: Goal) => void;
};

/**
 * A goal on Season (T75): its kind and the day it counts from, the result it
 * states, who the person is becoming, what it reads, how it stands with its
 * best and the gap left, its progress chart since then (T87), the systems serving it, edited in place, and the
 * sessions that served it this week. Its systems are peers further down.
 */
export function GoalCard({
  goal,
  systems,
  liveGoals,
  units,
  exercises,
  status,
  series,
  served,
  actions,
}: {
  goal: Goal;
  /** The season's live systems, to link from. */
  systems: SystemNode["system"][];
  /** The season's live goals. */
  liveGoals: Set<string>;
  units: Units;
  exercises: Exercise[];
  status: GoalStatus | undefined;
  /** The goal's chart series (T87); undefined until read. */
  series: Series | undefined;
  /** Undefined until this week's sessions are read. */
  served: Served[] | undefined;
  actions: GoalActions;
}) {
  const serve = useServe();
  // A removed goal still shows in earlier periods, but takes no new value.
  const takesValues = goal.reads === "goal_values" && goal.ended_on === null;
  const gap = status ? goalGap(goal, status.state, status.value, units) : null;
  const linked = new Set(systems.filter((s) => s.goal_ids.includes(goal.id)).map((s) => s.id));
  return (
    <article aria-label={goal.title} className="rounded-3xl bg-card p-4 shadow-soft">
      <div className="flex items-start gap-1">
        <div className="min-w-0 flex-1">
          <p className="text-xs text-muted">{goalKindLine(goal)}</p>
          <h3 className="mt-0.5 font-display text-xl font-semibold">{goal.title}</h3>
          {goal.identity && (
            <p className="font-display text-muted italic">
              <span className="sr-only">Identity: </span>
              {goal.identity}
            </p>
          )}
          <p className="mt-1 text-xs text-muted">{goalThreshold(goal, units, exercises)}</p>
        </div>
        <IconButton
          icon="edit"
          label={`Edit goal ${goal.title}`}
          onClick={() => actions.editGoal(goal)}
          className="-mt-2 -mr-2"
        />
      </div>
      {(status || takesValues) && (
        <div className="mt-1.5 flex min-h-11 items-center gap-3">
          <div className="min-w-0 flex-1">
            <p
              className={`text-sm font-semibold tabular-nums ${status ? goalStatusTone(status) : ""}`}
            >
              {status && goalStatusLine(goal, status, units)}
            </p>
            {gap && <p className="text-xs text-muted tabular-nums">{gap} to go</p>}
          </div>
          {takesValues && (
            <button
              type="button"
              aria-label={`Add value for ${goal.title}`}
              onClick={() => actions.addValue(goal)}
              className={`${secondaryButton} shrink-0 gap-1.5 px-3`}
            >
              <Icon name="plus" /> Add value
            </button>
          )}
        </div>
      )}
      {status && status.weeks.length > 0 && (
        // A keep goal's weeks (design.md, Weekly marks): the habit record's
        // shapes, so a slipped week is a hollow ring, never a colour or a count.
        <p className="flex items-center gap-2 pb-1 text-xs text-muted">
          <RecordMarks record={weekMarks(status)} label={weeksLabel(goal, status)} />
          <span aria-hidden="true">{weeksCaption(goal, status)}</span>
        </p>
      )}
      <GoalChartPreview
        goal={goal}
        series={series}
        units={units}
        onOpen={() => actions.openChart(goal)}
      />
      <div className="mt-2 border-t border-line pt-1">
        <LinkChips
          label="Served by"
          name={goal.title}
          items={systems}
          linked={linked}
          // Every goal keeps a system; the server says so too (T71).
          guard={(systemId, on, shown) => {
            if (on) return null;
            if (shown.size === 1)
              return "Every goal needs at least one system. Link another first.";
            // Only live goals count: a system left serving only ended ones vanishes.
            const system = systems.find((s) => s.id === systemId);
            const alone = system?.goal_ids.every((g) => g === goal.id || !liveGoals.has(g));
            return alone
              ? `${system?.title} serves only this goal. Remove the system instead.`
              : null;
          }}
          save={(systemId, on) => serve(systemId, goal.id, on)}
          extra={
            <button
              type="button"
              onClick={() => actions.addSystem([goal.id])}
              className="inline-flex min-h-9 items-center gap-1 rounded-full px-2 text-xs font-semibold text-pine-strong tap-44"
            >
              <Icon name="plus" className="size-3.5" /> New system
            </button>
          }
        />
        <ServedThisWeek served={served} />
      </div>
    </article>
  );
}

// The sessions that served the goal this week, ◎ where it was the focus.
// Nothing served reads as such, never as a zero (constitution 1.1).
function ServedThisWeek({ served }: { served: Served[] | undefined }) {
  if (served === undefined) return null;
  return (
    <div className="mt-1.5 flex gap-2 text-xs">
      <span className="shrink-0 text-muted">This week</span>
      {served.length === 0 ? (
        <span className="text-faint">No sessions yet</span>
      ) : (
        <ul className="min-w-0 space-y-0.5" aria-label="Sessions this week">
          {served.map((s) => (
            <li key={s.id} className="tabular-nums">
              <span className="font-semibold">{s.day}</span> · {s.what}
              {s.focus && (
                <span className="text-pine-strong">
                  {" "}
                  <span aria-hidden="true">◎</span>
                  <span className="sr-only">(focus)</span>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

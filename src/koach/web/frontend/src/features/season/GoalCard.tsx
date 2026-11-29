import { RecordMarks } from "./RecordMarks";
import { type ProgressOf, SystemBlock } from "./SystemBlock";
import {
  type Exercise,
  type Goal,
  type GoalNode,
  type Habit,
  type SystemNode,
  type Target,
  type Units,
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
import { Icon, IconButton, ghostButton, secondaryButton } from "./ui";

export type GoalActions = {
  editGoal: (goal: Goal) => void;
  addValue: (goal: Goal) => void;
  editSystem: (goalId: string, system?: SystemNode["system"]) => void;
  addHabit: (systems: SystemNode["system"][], systemId: string) => void;
  editHabit: (habit: Habit, target: Target | null) => void;
};

/**
 * A goal (design.md, Goal card): its kind and end date, the result it states,
 * who the person is becoming, what it reads, how it stands, then its systems
 * and their habits. The status is worked out from one number, so there is
 * nothing to press but "Add value" on a goal that reads goal values.
 */
export function GoalCard({
  node,
  units,
  today,
  exercises,
  status,
  progressOf,
  actions,
}: {
  node: GoalNode;
  units: Units;
  today: string;
  exercises: Exercise[];
  status: GoalStatus | undefined;
  progressOf: ProgressOf;
  actions: GoalActions;
}) {
  const { goal } = node;
  const systems = node.systems.map((s) => s.system);
  // A removed goal still shows in earlier periods, but takes no new value.
  const takesValues = goal.reads === "goal_values" && goal.ended_on === null;
  const anyHabits = node.systems.some((s) => s.habits.length > 0);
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
          <p
            className={`min-w-0 flex-1 text-sm font-semibold tabular-nums ${status ? goalStatusTone(status) : ""}`}
          >
            {status && goalStatusLine(goal, status, units)}
          </p>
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
      <div className="mt-2 space-y-2">
        {node.systems.map((system) => (
          <SystemBlock
            key={system.system.id}
            node={system}
            today={today}
            progressOf={progressOf}
            onEdit={() => actions.editSystem(goal.id, system.system)}
            onAddHabit={() => actions.addHabit(systems, system.system.id)}
            onEditHabit={actions.editHabit}
          />
        ))}
      </div>
      <div className="mt-1.5 -mb-2 -ml-3 flex flex-wrap">
        {anyHabits && systems.length > 0 && (
          <button
            type="button"
            onClick={() => actions.addHabit(systems, systems[0].id)}
            className={ghostButton}
          >
            <Icon name="plus" /> Add habit
          </button>
        )}
        <button type="button" onClick={() => actions.editSystem(goal.id)} className={ghostButton}>
          <Icon name="plus" /> Add system
        </button>
      </div>
    </article>
  );
}

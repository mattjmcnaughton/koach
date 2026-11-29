import { todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AddGoalSheet, EditGoalSheet } from "./GoalSheets";
import { GoalValueSheet } from "./GoalValueSheet";
import { AddHabitSheet, EditHabitSheet } from "./HabitSheets";
import { RecordKey, RecordMarks } from "./RecordMarks";
import { SeasonSheet, SystemSheet } from "./SeasonSheets";
import {
  type Goal,
  type GoalNode,
  type Habit,
  type HabitNode,
  type SystemNode,
  type Target,
  type Units,
  goalKindLine,
  goalThreshold,
  habitLine,
  shortDate,
} from "./format";
import {
  type GoalStatus,
  goalStatusLine,
  goalStatusTone,
  weekMarks,
  weeksCaption,
  weeksLabel,
} from "./goalStatus";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
  recordLabel,
} from "./progress";
import { ghostButton, primaryButton, secondaryButton } from "./ui";

type ProgressOf = (habitId: string) => HabitProgress | undefined;
type StatusOf = (goalId: string) => GoalStatus | undefined;

type Open =
  | { kind: "season"; edit: boolean }
  | { kind: "add-goal" }
  | { kind: "goal"; goal: Goal }
  | { kind: "goal-value"; goal: Goal }
  | { kind: "system"; goalId: string; system?: SystemNode["system"] }
  | { kind: "add-habit"; systemId: string }
  | { kind: "habit"; habit: Habit; target: Target | null };

// Season (UI-7, SEA-1 to SEA-5): the current season's goals, each goal's
// systems and each system's habits, with what Koach knows today. Each goal
// shows its status (T18, SEA-2c, SEA-2g) and each habit its progress and
// recent record (T17, SEA-11), all worked out by the server from the log.
export function SeasonScreen() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const current = useQuery({
    queryKey: ["season", "current", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/seasons/current", { query: { on: today ?? "" } }),
  });
  const all = useQuery({ queryKey: ["season", "list"], queryFn: () => apiFetch("/api/seasons") });
  // Under "season", so a check-in or a habit change refreshes it too.
  const progress = useQuery({
    queryKey: ["season", "progress", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/progress", { query: { on: today ?? "" } }),
  });
  // Under "season", so recording a value or a weigh-in refreshes it too.
  const status = useQuery({
    queryKey: ["season", "goal-status", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/goal-status"),
  });
  const [open, setOpen] = useState<Open | null>(null);
  const close = () => setOpen(null);

  if (profile.isError || current.isError || all.isError) {
    return (
      <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
        <p>Koach couldn't load your season.</p>
        <button
          type="button"
          onClick={() => {
            profile.refetch();
            current.refetch();
            all.refetch();
          }}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </section>
    );
  }
  if (!profile.data || !today || !current.data || !all.data) {
    return <p className="text-sm text-muted">Loading your season…</p>;
  }
  const units = profile.data.units;
  const tree = current.data.current;
  const others = all.data.seasons.filter((s) => !s.current);
  // Progress fills in the habit rows; the rest of Season never waits for it.
  const byHabit = new Map(progress.data?.habits.map((h) => [h.habit_id, h]));
  const progressOf: ProgressOf = (id) => byHabit.get(id);
  const byGoal = new Map(status.data?.goals.map((g) => [g.goal_id, g]));
  const statusOf: StatusOf = (id) => byGoal.get(id);
  const anyMarks = byHabit.size > 0 || [...byGoal.values()].some((g) => g.weeks.length > 0);

  return (
    <div className="space-y-4">
      {tree ? (
        <>
          <section aria-label="Current season" className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-display text-2xl font-semibold">{tree.season.name}</h2>
              <p className="text-sm text-muted">
                {shortDate(tree.season.starts_on)}
                {tree.season.ends_on ? ` to ${shortDate(tree.season.ends_on)}` : " onwards"}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setOpen({ kind: "season", edit: true })}
              className={ghostButton}
            >
              Edit
            </button>
          </section>
          {(progress.isError || status.isError) && (
            <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
              Koach couldn't load your progress.{" "}
              <button
                type="button"
                onClick={() => {
                  progress.refetch();
                  status.refetch();
                }}
                className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
              >
                Load again
              </button>
            </p>
          )}
          {tree.goals.length === 0 && (
            <section className="rounded-3xl bg-pine-soft p-4">
              <p className="text-sm text-pine-strong">
                Add the first goal of this season: one result you want, and how you'll pursue it.
              </p>
            </section>
          )}
          {tree.goals.map((node) => (
            <GoalCard
              key={node.goal.id}
              node={node}
              units={units}
              today={today}
              progressOf={progressOf}
              status={statusOf(node.goal.id)}
              open={setOpen}
            />
          ))}
          <button
            type="button"
            onClick={() => setOpen({ kind: "add-goal" })}
            className={`${primaryButton} w-full`}
          >
            Add goal
          </button>
        </>
      ) : (
        <section className="space-y-3 rounded-3xl bg-pine-soft p-4">
          <h2 className="font-display text-lg font-semibold text-pine-strong">No current season</h2>
          <p className="text-sm text-pine-strong">
            A season is a stretch of life with a few goals that matter now. Start one to set them.
          </p>
          <button
            type="button"
            onClick={() => setOpen({ kind: "season", edit: false })}
            className={primaryButton}
          >
            Start a season
          </button>
        </section>
      )}

      {anyMarks && <RecordKey />}
      {others.length > 0 && <OtherSeasons seasons={others} />}
      {tree && (
        <button
          type="button"
          onClick={() => setOpen({ kind: "season", edit: false })}
          className={`${ghostButton} -ml-3`}
        >
          Start another season
        </button>
      )}

      {open?.kind === "season" && (
        <SeasonSheet
          season={open.edit && tree ? tree.season : undefined}
          today={today}
          onClose={close}
        />
      )}
      {open?.kind === "add-goal" && tree && (
        <AddGoalSheet seasonId={tree.season.id} units={units} onClose={close} />
      )}
      {open?.kind === "goal" && <EditGoalSheet goal={open.goal} units={units} onClose={close} />}
      {open?.kind === "goal-value" && (
        <GoalValueSheet goal={open.goal} units={units} today={today} onClose={close} />
      )}
      {open?.kind === "system" && (
        <SystemSheet goalId={open.goalId} system={open.system} onClose={close} />
      )}
      {open?.kind === "add-habit" && <AddHabitSheet systemId={open.systemId} onClose={close} />}
      {open?.kind === "habit" && (
        <EditHabitSheet habit={open.habit} target={open.target} today={today} onClose={close} />
      )}
    </div>
  );
}

function GoalCard({
  node,
  units,
  today,
  progressOf,
  status,
  open,
}: {
  node: GoalNode;
  units: Units;
  today: string;
  progressOf: ProgressOf;
  status: GoalStatus | undefined;
  open: (o: Open) => void;
}) {
  const { goal } = node;
  // A removed goal still shows in earlier periods, but takes no new value.
  const takesValues = goal.reads === "goal_values" && goal.ended_on === null;
  return (
    <article aria-label={goal.title} className="space-y-3 rounded-3xl bg-card p-4 shadow-soft">
      <button
        type="button"
        onClick={() => open({ kind: "goal", goal })}
        className="-m-2 block w-[calc(100%+1rem)] rounded-2xl p-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
      >
        <p className="text-xs text-muted">{goalKindLine(goal)}</p>
        <h3 className="font-display text-xl font-semibold">{goal.title}</h3>
        {goal.identity && <p className="font-display italic text-muted">{goal.identity}</p>}
        <p className="mt-1 text-sm text-muted tabular-nums">{goalThreshold(goal, units)}</p>
      </button>
      {(status || takesValues) && (
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          {status && (
            <p className={`text-sm font-semibold tabular-nums ${goalStatusTone(status)}`}>
              {goalStatusLine(goal, status, units)}
            </p>
          )}
          {takesValues && (
            <button
              type="button"
              onClick={() => open({ kind: "goal-value", goal })}
              className={`${ghostButton} -mr-3 ml-auto`}
            >
              Add value
            </button>
          )}
        </div>
      )}
      {status && status.weeks.length > 0 && <GoalWeeks goal={goal} status={status} />}
      {node.systems.map((system) => (
        <SystemInset
          key={system.system.id}
          node={system}
          goalId={goal.id}
          today={today}
          progressOf={progressOf}
          open={open}
        />
      ))}
      <button
        type="button"
        onClick={() => open({ kind: "system", goalId: goal.id })}
        className={`${ghostButton} -ml-3`}
      >
        Add system
      </button>
    </article>
  );
}

// A keep goal's weeks (design.md, Weekly marks): the habit record's shapes, so
// a slipped week is a hollow ring, never a colour, and there is no count.
function GoalWeeks({ goal, status }: { goal: Goal; status: GoalStatus }) {
  return (
    <p className="flex items-center gap-2 text-xs text-muted">
      <RecordMarks record={weekMarks(status)} label={weeksLabel(goal, status)} />
      <span aria-hidden="true">{weeksCaption(goal, status)}</span>
    </p>
  );
}

function SystemInset({
  node,
  goalId,
  today,
  progressOf,
  open,
}: {
  node: SystemNode;
  goalId: string;
  today: string;
  progressOf: ProgressOf;
  open: (o: Open) => void;
}) {
  const { system } = node;
  return (
    <section aria-label={system.title} className="rounded-2xl bg-cream p-3">
      <button
        type="button"
        onClick={() => open({ kind: "system", goalId, system })}
        className="-m-1.5 block w-[calc(100%+0.75rem)] rounded-xl p-1.5 text-left transition-colors [@media(hover:hover)]:hover:bg-cream-deep"
      >
        <h4 className="text-sm font-semibold">{system.title}</h4>
        {system.when_where && <p className="text-xs text-muted">{system.when_where}</p>}
      </button>
      {node.habits.length > 0 && (
        <ul className="mt-2 divide-y divide-line rounded-xl bg-card">
          {node.habits.map((habit) => (
            <HabitRow
              key={habit.habit.id}
              node={habit}
              today={today}
              progress={progressOf(habit.habit.id)}
              open={open}
            />
          ))}
        </ul>
      )}
      <button
        type="button"
        onClick={() => open({ kind: "add-habit", systemId: system.id })}
        className={`${ghostButton} mt-1 -ml-3`}
      >
        Add habit
      </button>
    </section>
  );
}

// A habit on Season (design.md): title and cue on the left, the compact
// number and recent record on the right. The sentence is for screen readers.
function HabitRow({
  node,
  today,
  progress,
  open,
}: {
  node: HabitNode;
  today: string;
  progress: HabitProgress | undefined;
  open: (o: Open) => void;
}) {
  const { habit, target } = node;
  return (
    <li className="flex items-center gap-2 px-3 py-1">
      <button
        type="button"
        onClick={() => open({ kind: "habit", habit, target })}
        className="flex min-h-11 min-w-0 flex-1 flex-col justify-center rounded-xl py-1 text-left"
      >
        <span className="text-sm font-semibold">{habit.title}</span>
        <span className="text-xs text-muted">
          {habitLine(habit, target)}
          {habit.cue ? ` · ${habit.cue}` : ""}
        </span>
      </button>
      <span className="flex shrink-0 flex-col items-end gap-1 py-1">
        {habit.measure === "check_in" ? (
          <Answer node={node} today={today} />
        ) : (
          progress && (
            <span
              className={`text-sm font-semibold tabular-nums ${progressTone(progress.progress)}`}
            >
              <span aria-hidden="true">{compactProgress(habit, progress.progress, target)}</span>
              <span className="sr-only">{progressSentence(habit, progress.progress, target)}</span>
            </span>
          )
        )}
        {progress && (
          <RecordMarks record={progress.record} label={recordLabel(habit, progress.record)} />
        )}
      </span>
    </li>
  );
}

// The quiet Yes and No of a check-in (design.md, Answer button). Pressing the
// answer already given clears it: unanswered is unknown, never no (SEA-5).
function Answer({ node, today }: { node: HabitNode; today: string }) {
  const queryClient = useQueryClient();
  const answer = node.check_in?.answer;
  const set = useMutation({
    mutationFn: (value: boolean | null) =>
      value === null
        ? apiFetch("/api/habits/{habit_id}/check-ins/{day}", {
            method: "delete",
            params: { habit_id: node.habit.id, day: today },
          })
        : apiFetch("/api/habits/{habit_id}/check-ins/{day}", {
            method: "put",
            params: { habit_id: node.habit.id, day: today },
            body: { id: crypto.randomUUID(), answer: value },
          }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["season"] }),
  });
  const which = node.habit.period === "day" ? "today" : "this week";
  return (
    <fieldset
      className="flex shrink-0 items-center gap-1.5"
      aria-label={`${node.habit.title}, ${which}`}
    >
      {set.isError && (
        <span role="alert" className="text-xs text-danger">
          Not saved
        </span>
      )}
      {([true, false] as const).map((value) => (
        <button
          key={String(value)}
          type="button"
          aria-pressed={answer === value}
          disabled={set.isPending}
          onClick={() => set.mutate(answer === value ? null : value)}
          className={`inline-flex min-h-11 min-w-12 items-center justify-center rounded-xl border px-3 text-sm font-semibold transition-colors disabled:opacity-60 ${
            answer === value
              ? value
                ? "border-pine bg-pine text-white"
                : "border-ink bg-ink text-white"
              : "border-edge bg-card text-ink [@media(hover:hover)]:hover:bg-cream"
          }`}
        >
          {value ? "Yes" : "No"}
        </button>
      ))}
    </fieldset>
  );
}

function OtherSeasons({
  seasons,
}: {
  seasons: { id: string; name: string; starts_on: string; ends_on: string | null }[];
}) {
  const queryClient = useQueryClient();
  const make = useMutation({
    mutationFn: (id: string) =>
      apiFetch("/api/seasons/{season_id}/make-current", {
        method: "post",
        params: { season_id: id },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["season"] }),
  });
  return (
    <section aria-labelledby="other-seasons" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="other-seasons" className="font-display text-lg font-semibold">
        Other seasons
      </h2>
      {make.isError && (
        <p role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          That didn't reach Koach. Try again.
        </p>
      )}
      <ul className="mt-1 divide-y divide-line">
        {seasons.map((season) => (
          <li key={season.id} className="flex min-h-11 items-center justify-between gap-2 py-2">
            <span className="min-w-0">
              <span className="block font-display font-semibold">{season.name}</span>
              <span className="block text-xs text-muted">
                {shortDate(season.starts_on)}
                {season.ends_on ? ` to ${shortDate(season.ends_on)}` : ""}
              </span>
            </span>
            <button
              type="button"
              disabled={make.isPending}
              onClick={() => make.mutate(season.id)}
              className={secondaryButton}
            >
              Make current
            </button>
          </li>
        ))}
      </ul>
      <p className="mt-1 text-xs text-muted">Making one current ends nothing and moves no entry.</p>
    </section>
  );
}

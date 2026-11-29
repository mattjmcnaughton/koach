import { todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type GoalActions, GoalCard } from "./GoalCard";
import { AddGoalSheet, EditGoalSheet } from "./GoalSheets";
import { GoalValueSheet } from "./GoalValueSheet";
import { AddHabitSheet, EditHabitSheet } from "./HabitSheets";
import { OtherSeasons } from "./OtherSeasons";
import { RecordKey } from "./RecordMarks";
import { SeasonSheet, SystemSheet } from "./SeasonSheets";
import type { ProgressOf } from "./SystemBlock";
import {
  type Goal,
  type Habit,
  type SystemNode,
  type Target,
  seasonSpan,
  seasonWeek,
} from "./format";
import { Icon, IconButton, primaryButton, secondaryButton } from "./ui";

type Open =
  | { kind: "season"; edit: boolean }
  | { kind: "add-goal" }
  | { kind: "goal"; goal: Goal }
  | { kind: "goal-value"; goal: Goal }
  | { kind: "system"; goalId: string; system?: SystemNode["system"] }
  | { kind: "add-habit"; systems: SystemNode["system"][]; systemId: string }
  | { kind: "habit"; habit: Habit; target: Target | null };

// Season (UI-7, SEA-1 to SEA-2g, SEA-11): the current season, then each goal
// with how it stands, its systems and their habits, then other seasons. Every
// status, number and mark is worked out by the server from the log (T17,
// T18). The screen reads a fixed set of endpoints however many goals, systems
// and habits it shows; nothing loads per goal or per habit.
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
  const tree = current.data?.current;
  // A personal-record goal names its exercise; the library is read once, and
  // only when such a goal is on the screen.
  const exercises = useQuery({
    queryKey: ["exercises"],
    enabled: tree?.goals.some((g) => g.goal.reads === "personal_record") ?? false,
    queryFn: () => apiFetch("/api/exercises"),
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
  const others = all.data.seasons.filter((s) => !s.current);
  const library = exercises.data?.exercises ?? [];
  // Progress and status fill in the rows; the rest of Season never waits for them.
  const byHabit = new Map(progress.data?.habits.map((h) => [h.habit_id, h]));
  const progressOf: ProgressOf = (id) => byHabit.get(id);
  const byGoal = new Map(status.data?.goals.map((g) => [g.goal_id, g]));
  const weeksShown = [...byGoal.values()].some((g) => g.weeks.length > 0);
  const actions: GoalActions = {
    editGoal: (goal) => setOpen({ kind: "goal", goal }),
    addValue: (goal) => setOpen({ kind: "goal-value", goal }),
    editSystem: (goalId, system) => setOpen({ kind: "system", goalId, system }),
    addHabit: (systems, systemId) => setOpen({ kind: "add-habit", systems, systemId }),
    editHabit: (habit, target) => setOpen({ kind: "habit", habit, target }),
  };
  const startSeason = () => setOpen({ kind: "season", edit: false });

  return (
    <div className="space-y-4">
      {tree ? (
        <>
          <section aria-label="Current season" className="rounded-3xl bg-card p-4 shadow-soft">
            <div className="flex items-start gap-1">
              <div className="min-w-0 flex-1">
                <h2 className="font-display text-2xl font-semibold">{tree.season.name}</h2>
                <p className="mt-0.5 text-sm text-muted">
                  {[seasonWeek(tree.season, today), seasonSpan(tree.season)]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              <IconButton
                icon="edit"
                label="Edit season"
                onClick={() => setOpen({ kind: "season", edit: true })}
                className="-mt-2 -mr-2"
              />
            </div>
          </section>
          {(progress.isError || status.isError || exercises.isError) && (
            <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
              Koach couldn't load your progress.{" "}
              <button
                type="button"
                onClick={() => {
                  progress.refetch();
                  status.refetch();
                  if (exercises.isError) exercises.refetch();
                }}
                className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
              >
                Load again
              </button>
            </p>
          )}
          {tree.goals.map((node) => (
            <GoalCard
              key={node.goal.id}
              node={node}
              units={units}
              today={today}
              exercises={library}
              status={byGoal.get(node.goal.id)}
              progressOf={progressOf}
              actions={actions}
            />
          ))}
          {tree.goals.length === 0 && (
            <section className="rounded-3xl bg-pine-soft p-4">
              <p className="font-display text-xl font-semibold text-pine-strong">No goals yet</p>
              <p className="text-sm text-pine-strong">
                A goal is a number to reach or keep, with a system for getting there.
              </p>
            </section>
          )}
          {(byHabit.size > 0 || weeksShown) && <RecordKey weeks={weeksShown} />}
          <button
            type="button"
            onClick={() => setOpen({ kind: "add-goal" })}
            className={`${secondaryButton} w-full gap-1.5`}
          >
            <Icon name="plus" /> Add goal
          </button>
        </>
      ) : (
        <section className="space-y-3 rounded-3xl bg-pine-soft p-4">
          <h2 className="font-display text-xl font-semibold text-pine-strong">No current season</h2>
          <p className="text-sm text-pine-strong">
            A season is a stretch of life with a few goals that matter now. Start one to set them.
          </p>
          <button type="button" onClick={startSeason} className={primaryButton}>
            Start a season
          </button>
        </section>
      )}

      {/* With no current season, the card above already starts one. */}
      {(tree || others.length > 0) && (
        <OtherSeasons
          seasons={others}
          units={units}
          today={today}
          onStart={tree ? startSeason : undefined}
        />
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
      {open?.kind === "goal" && (
        <EditGoalSheet goal={open.goal} units={units} exercises={library} onClose={close} />
      )}
      {open?.kind === "goal-value" && (
        <GoalValueSheet goal={open.goal} units={units} today={today} onClose={close} />
      )}
      {open?.kind === "system" && (
        <SystemSheet goalId={open.goalId} system={open.system} onClose={close} />
      )}
      {open?.kind === "add-habit" && (
        <AddHabitSheet systems={open.systems} systemId={open.systemId} onClose={close} />
      )}
      {open?.kind === "habit" && (
        <EditHabitSheet habit={open.habit} target={open.target} today={today} onClose={close} />
      )}
    </div>
  );
}

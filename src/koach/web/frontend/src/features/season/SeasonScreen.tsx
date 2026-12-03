import { todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { Icon, IconButton, primaryButton, secondaryButton, sectionTitle } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type GoalActions, GoalCard } from "./GoalCard";
import { GoalChartSheet } from "./GoalChart";
import { AddGoalSheet, EditGoalSheet } from "./GoalSheets";
import { GoalValueSheet } from "./GoalValueSheet";
import { AddHabitSheet, EditHabitSheet } from "./HabitSheets";
import { OtherSeasons } from "./OtherSeasons";
import { RecordKey } from "./RecordMarks";
import { SeasonSheet, SystemSheet } from "./SeasonSheets";
import { type ProgressOf, SystemCard } from "./SystemCard";
import {
  type Goal,
  type Habit,
  type SystemNode,
  type Target,
  seasonSpan,
  seasonWeek,
  treeSystems,
  weekStart,
} from "./format";
import { servedByGoal } from "./served";

type Open =
  | { kind: "season"; edit: boolean }
  | { kind: "add-goal" }
  | { kind: "goal"; goal: Goal }
  | { kind: "goal-value"; goal: Goal }
  | { kind: "goal-chart"; goal: Goal }
  | { kind: "system"; system?: SystemNode["system"]; goalIds: string[] }
  | { kind: "add-habit"; system: SystemNode["system"] }
  | { kind: "habit"; habit: Habit; target: Target | null };

// Season (UI-7, SEA-1 to SEA-2g, SEA-11, T75): the current season, then its
// goals and its systems as peers, each system with its habits, then other
// seasons. A system serving several goals shows once, and the links between
// goals and systems are edited in place on either card. Every status, number
// and mark is worked out by the server from the log (T17, T18). The screen
// reads a fixed set of endpoints however many goals, systems and habits it
// shows, every goal's chart series included in one read (T87); nothing loads
// per goal or per habit.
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
  // Every goal's chart in one read (T87). Under "season", so any change refreshes it.
  const charts = useQuery({
    queryKey: ["season", "goal-series", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/goal-series"),
  });
  const tree = current.data?.current;
  // This week's sessions, for what served each goal (T72, T75). Under
  // "season", so a link changed anywhere refreshes it too.
  const week = useQuery({
    queryKey: ["season", "sessions", today],
    enabled: today !== null && (tree?.goals.length ?? 0) > 0,
    queryFn: () =>
      apiFetch("/api/training-sessions", {
        query: { from: weekStart(today ?? ""), to: today ?? "" },
      }),
  });
  // A personal-record goal and a session's sets name exercises; the library is
  // read once, and only when one is on the screen.
  const exercises = useQuery({
    queryKey: ["exercises"],
    enabled:
      (tree?.goals.some((g) => g.goal.reads === "personal_record") ?? false) ||
      (week.data?.training_sessions.some((s) => s.goal_links === "linked" && s.sets.length > 0) ??
        false),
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
  const seriesOf = new Map(charts.data?.series.map((s) => [s.goal_id, s]));
  const openSeries = open?.kind === "goal-chart" ? seriesOf.get(open.goal.id) : undefined;
  const weeksShown = [...byGoal.values()].some((g) => g.weeks.length > 0);
  const served = week.data ? servedByGoal(week.data.training_sessions, library, units) : undefined;
  const goals = tree?.goals.map((g) => g.goal) ?? [];
  const systems = tree ? treeSystems(tree.goals) : [];
  // A goal or system removed today still shows this period, but links to nothing new.
  const liveGoals = goals.filter((g) => g.ended_on === null);
  const liveSystems = systems.map((s) => s.system).filter((s) => s.ended_on === null);
  const liveGoalIds = new Set(liveGoals.map((g) => g.id));
  const actions: GoalActions = {
    editGoal: (goal) => setOpen({ kind: "goal", goal }),
    addValue: (goal) => setOpen({ kind: "goal-value", goal }),
    addSystem: (goalIds) => setOpen({ kind: "system", goalIds }),
    openChart: (goal) => setOpen({ kind: "goal-chart", goal }),
  };
  const startSeason = () => setOpen({ kind: "season", edit: false });

  return (
    <div className="space-y-4">
      {tree ? (
        <>
          <section aria-label="Current season" className="rounded-3xl bg-card p-4 shadow-soft">
            <div className="flex items-start gap-1">
              <div className="min-w-0 flex-1">
                <h2 className="font-display text-2xl font-medium">{tree.season.name}</h2>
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
          {(progress.isError ||
            status.isError ||
            charts.isError ||
            exercises.isError ||
            week.isError) && (
            <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
              Koach couldn't load your progress.{" "}
              <button
                type="button"
                onClick={() => {
                  progress.refetch();
                  status.refetch();
                  if (charts.isError) charts.refetch();
                  if (exercises.isError) exercises.refetch();
                  if (week.isError) week.refetch();
                }}
                className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
              >
                Load again
              </button>
            </p>
          )}
          {/* Goals in two columns from lg (mock 7); the heading and Add goal span both. */}
          <section
            aria-labelledby="season-goals"
            className="grid gap-3 lg:grid-cols-2 lg:items-start [&>:first-child]:lg:col-span-2 [&>:last-child]:lg:col-span-2"
          >
            <SectionHeading id="season-goals" title="Goals" />
            {goals.map((goal) => (
              <GoalCard
                key={goal.id}
                goal={goal}
                systems={liveSystems}
                liveGoals={liveGoalIds}
                units={units}
                exercises={library}
                status={byGoal.get(goal.id)}
                series={seriesOf.get(goal.id)}
                served={served ? (served.get(goal.id) ?? []) : undefined}
                actions={actions}
              />
            ))}
            {goals.length === 0 && (
              <div className="rounded-3xl bg-pine-soft p-4">
                <p className="font-display text-xl font-semibold text-pine-strong">No goals yet</p>
                <p className="text-sm text-pine-strong">
                  A goal is a number to reach or keep, with a system for getting there.
                </p>
              </div>
            )}
            <button
              type="button"
              onClick={() => setOpen({ kind: "add-goal" })}
              className={`${secondaryButton} w-full gap-1.5`}
            >
              <Icon name="plus" /> Add goal
            </button>
          </section>
          {systems.length > 0 && (
            <section aria-labelledby="season-systems" className="space-y-3">
              <SectionHeading
                id="season-systems"
                title="Systems"
                hint="How you pursue your goals. Each habit lives in one."
              />
              {systems.map((node) => (
                <SystemCard
                  key={node.system.id}
                  node={node}
                  goals={liveGoals}
                  today={today}
                  progressOf={progressOf}
                  onEdit={() =>
                    setOpen({ kind: "system", system: node.system, goalIds: node.system.goal_ids })
                  }
                  onAddHabit={() => setOpen({ kind: "add-habit", system: node.system })}
                  onEditHabit={(habit, target) => setOpen({ kind: "habit", habit, target })}
                />
              ))}
              <button
                type="button"
                onClick={() =>
                  setOpen({
                    kind: "system",
                    goalIds: liveGoals.length === 1 ? [liveGoals[0].id] : [],
                  })
                }
                className={`${secondaryButton} w-full gap-1.5`}
              >
                <Icon name="plus" /> Add system
              </button>
            </section>
          )}
          {(byHabit.size > 0 || weeksShown) && <RecordKey weeks={weeksShown} />}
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
        <AddGoalSheet
          seasonId={tree.season.id}
          systems={liveSystems}
          units={units}
          onClose={close}
        />
      )}
      {open?.kind === "goal" && (
        <EditGoalSheet goal={open.goal} units={units} exercises={library} onClose={close} />
      )}
      {open?.kind === "goal-chart" && openSeries && (
        <GoalChartSheet goal={open.goal} series={openSeries} units={units} onClose={close} />
      )}
      {open?.kind === "goal-value" && (
        <GoalValueSheet goal={open.goal} units={units} today={today} onClose={close} />
      )}
      {open?.kind === "system" && (
        <SystemSheet
          goals={liveGoals}
          goalIds={open.goalIds}
          system={open.system}
          onClose={close}
        />
      )}
      {open?.kind === "add-habit" && <AddHabitSheet system={open.system} onClose={close} />}
      {open?.kind === "habit" && (
        <EditHabitSheet
          habit={open.habit}
          target={open.target}
          today={today}
          units={units}
          onClose={close}
        />
      )}
    </div>
  );
}

function SectionHeading({ id, title, hint }: { id: string; title: string; hint?: string }) {
  return (
    <div className="pt-2">
      <h2 id={id} className={sectionTitle}>
        {title}
      </h2>
      {hint && <p className="text-xs text-muted">{hint}</p>}
    </div>
  );
}

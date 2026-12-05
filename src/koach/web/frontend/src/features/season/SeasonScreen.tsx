import { todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { Icon, IconButton, ghostButton, primaryButton, screenTitle, sectionTitle } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useLayoutEffect, useState } from "react";
import {
  type GoalActions,
  GoalCard,
  GoalDetail,
  GoalRow,
  GoalSheet,
  type GoalView,
} from "./GoalCard";
import { AddGoalSheet, EditGoalSheet } from "./GoalSheets";
import { GoalValueSheet } from "./GoalValueSheet";
import { AddHabitSheet, EditHabitSheet } from "./HabitSheets";
import { OtherSeasons } from "./OtherSeasons";
import { SeasonSheet, SystemSheet } from "./SeasonSheets";
import { type ProgressOf, SystemRow } from "./SystemCard";
import {
  type Goal,
  type Habit,
  type Season,
  type SystemNode,
  type Target,
  seasonProgress,
  seasonSpan,
  seasonWeek,
  shortDate,
  treeSystems,
  weekStart,
} from "./format";
import { servedByGoal } from "./served";

type Open =
  | { kind: "season"; edit: boolean }
  | { kind: "add-goal" }
  | { kind: "goal"; id: string }
  | { kind: "edit-goal"; goal: Goal }
  | { kind: "goal-value"; goal: Goal }
  | { kind: "system"; system?: SystemNode["system"]; goalIds: string[] }
  | { kind: "add-habit"; system: SystemNode["system"] }
  | { kind: "habit"; habit: Habit; target: Target | null };

// Season (UI-7, SEA-1 to SEA-2g, SEA-11, T75; mocks 4 and 7): the current
// season led by its name and how far through it today is, then its goals,
// each led by its result and its chart, and its systems as peers, each opening
// to its habits, then other seasons. On a phone a goal opens in a sheet; where
// Season is wide enough, the goals are a list beside the chosen goal's
// detail. A system serving several goals shows once, and the links between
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
  const [frame, setFrame] = useState<HTMLElement | null>(null);
  const wide = useWide(frame);
  const [chosen, setChosen] = useState<string | null>(null);

  if (profile.isError || current.isError || all.isError) {
    return (
      <div className="space-y-4 pt-2">
        <h1 className={screenTitle}>Season</h1>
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
      </div>
    );
  }
  if (!profile.data || !today || !current.data || !all.data) {
    return (
      <div className="space-y-4 pt-2">
        <h1 className={screenTitle}>Season</h1>
        <p className="text-sm text-muted">Loading your season…</p>
      </div>
    );
  }
  const units = profile.data.units;
  const others = all.data.seasons.filter((s) => !s.current);
  const library = exercises.data?.exercises ?? [];
  // Progress and status fill in the rows; the rest of Season never waits for them.
  const byHabit = new Map(progress.data?.habits.map((h) => [h.habit_id, h]));
  const progressOf: ProgressOf = (id) => byHabit.get(id);
  const byGoal = new Map(status.data?.goals.map((g) => [g.goal_id, g]));
  const seriesOf = new Map(charts.data?.series.map((s) => [s.goal_id, s]));
  const served = week.data ? servedByGoal(week.data.training_sessions, library, units) : undefined;
  const goals = tree?.goals.map((g) => g.goal) ?? [];
  const systems = tree ? treeSystems(tree.goals) : [];
  // A goal or system removed today still shows this period, but links to nothing new.
  const liveGoals = goals.filter((g) => g.ended_on === null);
  const liveSystems = systems.map((s) => s.system).filter((s) => s.ended_on === null);
  const liveGoalIds = new Set(liveGoals.map((g) => g.id));
  const actions: GoalActions = {
    open: (goal) => (wide ? setChosen(goal.id) : setOpen({ kind: "goal", id: goal.id })),
    editGoal: (goal) => setOpen({ kind: "edit-goal", goal }),
    addValue: (goal) => setOpen({ kind: "goal-value", goal }),
    addSystem: (goalIds) => setOpen({ kind: "system", goalIds }),
  };
  const view = (goal: Goal): GoalView => ({
    goal,
    systems: liveSystems,
    liveGoals: liveGoalIds,
    units,
    exercises: library,
    status: byGoal.get(goal.id),
    series: seriesOf.get(goal.id),
    served: served ? (served.get(goal.id) ?? []) : undefined,
    until: tree?.season.ends_on ?? undefined,
    actions,
  });
  // The panel shows the goal chosen, or the first while none is.
  const selected = goals.find((g) => g.id === chosen) ?? goals[0];
  const sheetGoal = open?.kind === "goal" ? goals.find((g) => g.id === open.id) : undefined;
  const startSeason = () => setOpen({ kind: "season", edit: false });
  const panel = wide && selected != null;

  return (
    <div ref={setFrame} className="space-y-6">
      {tree ? (
        // The chosen goal's panel grows with a wide Season, to 32rem (redesign 24).
        <div className={panel ? "grid grid-cols-[minmax(0,1fr)_minmax(23rem,32rem)] gap-x-10" : ""}>
          <SeasonHeader
            season={tree.season}
            today={today}
            onEdit={() => setOpen({ kind: "season", edit: true })}
          />
          <div className="col-start-1 row-start-2 space-y-6 pt-2">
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
            <section aria-labelledby="season-goals" className="space-y-3">
              <SectionHeading id="season-goals" title="Goals">
                <button
                  type="button"
                  onClick={() => setOpen({ kind: "add-goal" })}
                  className={`${ghostButton} -mr-2.5`}
                >
                  <Icon name="plus" /> Add goal
                </button>
              </SectionHeading>
              {goals.length === 0 && (
                <div className="rounded-3xl bg-pine-soft p-4">
                  <p className="font-display text-xl font-semibold text-pine-strong">
                    No goals yet
                  </p>
                  <p className="text-sm text-pine-strong">
                    A goal is a number to reach or keep, with a system for getting there.
                  </p>
                </div>
              )}
              {panel ? (
                <div className="-mx-3 space-y-1">
                  {goals.map((goal) => (
                    <GoalRow key={goal.id} view={view(goal)} selected={goal.id === selected.id} />
                  ))}
                </div>
              ) : (
                goals.map((goal) => <GoalCard key={goal.id} view={view(goal)} />)
              )}
            </section>
            {systems.length > 0 && (
              <section aria-labelledby="season-systems" className="space-y-1">
                <SectionHeading id="season-systems" title="Systems">
                  <button
                    type="button"
                    onClick={() =>
                      setOpen({
                        kind: "system",
                        goalIds: liveGoals.length === 1 ? [liveGoals[0].id] : [],
                      })
                    }
                    className={`${ghostButton} -mr-2.5`}
                  >
                    <Icon name="plus" /> Add system
                  </button>
                </SectionHeading>
                <ul className="divide-y divide-line border-y border-line">
                  {systems.map((node) => (
                    <SystemRow
                      key={node.system.id}
                      node={node}
                      goals={liveGoals}
                      today={today}
                      progressOf={progressOf}
                      onEdit={() =>
                        setOpen({
                          kind: "system",
                          system: node.system,
                          goalIds: node.system.goal_ids,
                        })
                      }
                      onAddHabit={() => setOpen({ kind: "add-habit", system: node.system })}
                      onEditHabit={(habit, target) => setOpen({ kind: "habit", habit, target })}
                    />
                  ))}
                </ul>
              </section>
            )}
            <OtherSeasons seasons={others} units={units} today={today} onStart={startSeason} />
          </div>
          {panel && (
            <aside
              aria-label="Chosen goal"
              className="sticky top-20 col-start-2 row-start-2 self-start pt-2"
            >
              <div className="rounded-3xl bg-card p-5 shadow-soft">
                {/* Keyed, so choosing another goal starts it fresh, links unchanged. */}
                <GoalDetail
                  key={selected.id}
                  view={view(selected)}
                  heading={
                    <h2 className="mt-0.5 font-display text-2xl font-semibold">{selected.title}</h2>
                  }
                />
              </div>
            </aside>
          )}
        </div>
      ) : (
        <>
          <header className="pt-2">
            <h1 className={screenTitle}>Season</h1>
          </header>
          <section className="space-y-3 rounded-3xl bg-pine-soft p-4">
            <h2 className="font-display text-xl font-semibold text-pine-strong">
              No current season
            </h2>
            <p className="text-sm text-pine-strong">
              A season is a stretch of life with a few goals that matter now. Start one to set them.
            </p>
            <button type="button" onClick={startSeason} className={primaryButton}>
              Start a season
            </button>
          </section>
          {/* With no current season, the card above already starts one. */}
          {others.length > 0 && <OtherSeasons seasons={others} units={units} today={today} />}
        </>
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
      {sheetGoal && <GoalSheet view={view(sheetGoal)} onClose={close} />}
      {open?.kind === "edit-goal" && (
        <EditGoalSheet goal={open.goal} units={units} exercises={library} onClose={close} />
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

/** Season's width, from 860 px up, fits the goal list beside the chosen goal (mock 7). */
const WIDE = 860;

/**
 * Whether an element is at least this wide, following it as the window or
 * the chat panel beside it resizes. Season's own width decides, not the
 * window's, so opening the chat panel brings back the cards.
 */
function useWide(element: HTMLElement | null): boolean {
  const [wide, setWide] = useState(false);
  useLayoutEffect(() => {
    if (!element) return;
    // Measured before the first paint, so a wide screen never flashes the cards.
    setWide(element.getBoundingClientRect().width >= WIDE);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWide(entry.contentRect.width >= WIDE));
    observer.observe(element);
    return () => observer.disconnect();
  }, [element]);
  return wide;
}

/**
 * The season's name in the serif, and where today falls in it: a bar with a
 * marker at today and "Week 7 of 13" between its first and last days.
 */
function SeasonHeader({
  season,
  today,
  onEdit,
}: { season: Season; today: string; onEdit: () => void }) {
  const at = seasonProgress(season, today);
  const span = season.ends_on
    ? `${shortDate(season.starts_on)} – ${shortDate(season.ends_on)}`
    : `Since ${shortDate(season.starts_on)}`;
  return (
    <header aria-label="Current season" className="col-start-1 row-start-1 pt-2">
      <p className="text-xs text-muted">Season · {span}</p>
      <div className="flex items-start gap-1">
        <h1 className={`${screenTitle} min-w-0 flex-1`}>{season.name}</h1>
        <IconButton icon="edit" label="Edit season" onClick={onEdit} className="-mt-1.5 -mr-2" />
      </div>
      {at ? (
        <div className="mt-3">
          {/* The words below say the same, so the bar is for the eye only. */}
          <div aria-hidden="true" className="relative h-1.5 rounded-full bg-cream-deep">
            <div
              className="h-full rounded-full bg-pine"
              style={{ width: `${at.fraction * 100}%` }}
            />
            <div
              className="absolute -top-1 h-3.5 w-0.5 -translate-x-1/2 rounded-full bg-ink"
              style={{ left: `${at.fraction * 100}%` }}
            />
          </div>
          <p className="mt-1.5 flex justify-between text-xs text-muted tabular-nums">
            <span>{shortDate(season.starts_on)}</span>
            <span className="font-semibold text-ink">
              Week {at.week} of {at.weeks}
            </span>
            <span>{season.ends_on && shortDate(season.ends_on)}</span>
          </p>
        </div>
      ) : (
        <p className="mt-1 text-xs text-muted">
          {[seasonWeek(season, today), seasonSpan(season)].filter(Boolean).join(" · ")}
        </p>
      )}
    </header>
  );
}

function SectionHeading({
  id,
  title,
  children,
}: { id: string; title: string; children?: ReactNode }) {
  return (
    <div className="flex min-h-11 items-center justify-between gap-2">
      <h2 id={id} className={sectionTitle}>
        {title}
      </h2>
      {children}
    </div>
  );
}

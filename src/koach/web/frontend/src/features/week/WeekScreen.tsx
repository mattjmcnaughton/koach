import { EntryRows, EntrySheet, type Open, type Sessions } from "@/features/log/EntryRows";
import { type Entry, type Units, todayIn } from "@/features/log/measurements";
import { useOffDay, useOffDays } from "@/features/off-days/offDays";
import { ProgramsSheet } from "@/features/programs/ProgramsSheet";
import { RecordMarks } from "@/features/season/RecordMarks";
import type { HabitNode } from "@/features/season/format";
import { habitLine, treeHabits } from "@/features/season/format";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
  recordLabel,
} from "@/features/season/progress";
import { ExerciseLibrarySheet } from "@/features/training/ExerciseLibrarySheet";
import { WorkoutsSheet } from "@/features/training/WorkoutsSheet";
import { Credit, DayForecast, useForecast } from "@/features/weather/Weather";
import type { Day } from "@/features/weather/forecast";
import { apiFetch } from "@/lib/api";
import { card, screenTitle, secondaryButton, sectionTitle } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { PlanList } from "./PlanRows";
import { addDays, longDate, weekDays, weekLabel, weekStart, weekdayShort } from "./dates";
import { byDate, readWeek } from "./log";
import {
  type DayMark,
  type DayPlans,
  dayMark,
  linkedEntries,
  planOffers,
  plansByDate,
  weekSummary,
} from "./plans";

// Week (UI-5, mock 3): a seven-day strip and the week in one line, one card
// of seven day rows with a single "+" each, the week's habits, then the Log
// (UI-6, its own screen) and training setup. The screen makes a fixed set of reads
// for the week shown, whatever it holds: the profile, the season tree and
// habit progress for the week, and its entries and training sessions in one
// range read each.
export function WeekScreen() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const [shown, setShown] = useState<string | null>(null);
  const start = shown ?? (today ? weekStart(today) : null);

  if (profile.isError) {
    return (
      <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
        <p>Koach couldn't load your week.</p>
        <button
          type="button"
          onClick={() => profile.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </section>
    );
  }
  if (!profile.data || !today || !start) {
    return <p className="text-sm text-muted">Loading your week…</p>;
  }
  const thisWeek = weekStart(today);
  const step = (days: number) => setShown(addDays(start, days));
  const stepClass =
    "grid size-11 place-items-center rounded-full text-ink transition-colors [@media(hover:hover)]:hover:bg-cream-deep";

  return (
    <div className="space-y-4 [container-type:inline-size]">
      <header className="flex items-end justify-between gap-2 pt-2">
        <div>
          <p className="text-xs font-medium text-muted">
            {start === thisWeek ? `This week · ${weekLabel(start)}` : weekLabel(start)}
          </p>
          <h1 className={screenTitle}>Week</h1>
        </div>
        <div className="flex items-center gap-1">
          {start !== thisWeek && (
            <button type="button" onClick={() => setShown(thisWeek)} className={secondaryButton}>
              This week
            </button>
          )}
          <button
            type="button"
            aria-label="Previous week"
            onClick={() => step(-7)}
            className={stepClass}
          >
            <Chevron left />
          </button>
          <button
            type="button"
            aria-label="Next week"
            onClick={() => step(7)}
            className={stepClass}
          >
            <Chevron />
          </button>
        </div>
      </header>
      <WeekBody key={start} start={start} today={today} units={profile.data.units} />
    </div>
  );
}

function WeekBody({ start, today, units }: { start: string; today: string; units: Units }) {
  const end = addDays(start, 6);
  const log = useQuery({ queryKey: ["entries", start, end], queryFn: () => readWeek(start) });
  const sessions: Sessions = log.data?.sessions ?? new Map();
  const items = log.data?.plans ?? [];
  const plans = plansByDate(items);
  const linked = linkedEntries(items);
  const [open, setOpen] = useState<Open>(null);
  const days = byDate(log.data?.entries ?? []);
  // The week's off days in one range read beside its log (UI-5).
  const offDays = useOffDays(start, end);
  // Each day the forecast holds shows its icon, high and low (T78).
  const forecast = useForecast();
  const weatherOn = (date: string) => (forecast.kind === "ready" ? forecast.day(date) : undefined);
  // Sessions recorded, and workouts marked done without one, so the line
  // agrees with the strip's dots.
  const recordedOn = (date: string) =>
    (days.get(date) ?? []).filter((e) => e.kind === "training_session").length +
    plans(date).workouts.filter(
      (p) =>
        !p.outcome?.entry_id &&
        (p.outcome?.outcome === "done" || p.outcome?.outcome === "partly_done"),
    ).length;
  const recorded = weekDays(start).reduce((n, date) => n + recordedOn(date), 0);
  const toCome = items.filter(
    (p) => p.kind !== "rest" && !p.outcome && p.local_date >= today,
  ).length;

  return (
    <>
      {log.data && (
        <>
          {/* From 56rem of Week's own width the days are seven columns (A7), so the strip would repeat them. */}
          <div className="[@container(min-width:56rem)]:hidden">
            <WeekStrip
              start={start}
              today={today}
              markOf={(date) => dayMark(plans(date), recordedOn(date))}
            />
          </div>
          <section aria-label="The week so far" className={`${card} flex items-center gap-3 py-3`}>
            <p className="min-w-0 flex-1 text-sm font-semibold">{weekSummary(recorded, toCome)}</p>
            <Link
              to="/week/review"
              search={{ week: start }}
              aria-label="Review this week"
              className={secondaryButton}
            >
              Review
            </Link>
          </section>
        </>
      )}
      <section
        aria-label={`Days, ${weekLabel(start)}`}
        className="overflow-hidden rounded-3xl bg-card shadow-soft"
      >
        {log.isError || offDays.isError ? (
          <div role="alert" className="space-y-1 bg-danger-soft p-4 text-sm text-danger">
            <p>Koach couldn't load this week's log.</p>
            <button
              type="button"
              onClick={() => {
                log.refetch();
                offDays.refetch();
              }}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Load again
            </button>
          </div>
        ) : (
          <ul className="divide-y divide-line [@container(min-width:56rem)]:grid [@container(min-width:56rem)]:grid-cols-7 [@container(min-width:56rem)]:divide-x [@container(min-width:56rem)]:divide-y-0">
            {weekDays(start).map((date) => (
              <DayRow
                key={date}
                date={date}
                today={today}
                plans={plans(date)}
                off={offDays.data?.has(date)}
                weekly={offDays.data?.get(date) === true}
                linked={linked}
                entries={log.data ? (days.get(date) ?? []) : null}
                sessions={sessions}
                units={units}
                weather={weatherOn(date)}
                onOpen={setOpen}
              />
            ))}
          </ul>
        )}
      </section>
      {forecast.kind === "ready" &&
        weekDays(start).some((date) => date >= today && weatherOn(date)) && (
          <Credit forecast={forecast.forecast} className="-mt-2 px-4" />
        )}
      <WeekHabits start={start} current={start === weekStart(today)} />
      <TrainingSetup />
      <EntrySheet open={open} units={units} onClose={() => setOpen(null)} />
    </>
  );
}

// One day: its date, whether it is open, its planned rest and workouts, the
// training no outcome links, how much else is in its log (tap to see it), and
// one "+" for what can be added: planning and rest on any day, and the log on
// days that have come.
function DayRow({
  date,
  today,
  plans,
  off,
  weekly,
  linked,
  entries,
  sessions,
  units,
  weather,
  onOpen,
}: {
  date: string;
  today: string;
  plans: DayPlans;
  /** Undefined until the week's off days read, so nothing is offered that might be refused. */
  off: boolean | undefined;
  /** Off by the weekly off days, so clearing it trains on this one date only. */
  weekly: boolean;
  linked: Set<string>;
  entries: Entry[] | null;
  sessions: Sessions;
  units: Units;
  weather: Day | undefined;
  onOpen: (open: Open) => void;
}) {
  const [adding, setAdding] = useState(false);
  const isToday = date === today;
  // Training shows on the day itself; the rest of the day is in the Log.
  // A workout an outcome links shows through its plan item instead.
  const workouts = entries?.filter((e) => e.kind === "training_session" && !linked.has(e.id)) ?? [];
  const rest = entries?.filter((e) => e.kind !== "training_session") ?? [];
  const steps = rest.find((e) => e.measurement?.kind === "steps");
  const offers = planOffers(
    plans,
    workouts.map((w) => ({ id: w.id, activity_type: sessions.get(w.id)?.activity_type })),
  );
  const items = [...(plans.rest ? [plans.rest] : []), ...plans.workouts];
  const queryClient = useQueryClient();
  const offDay = useOffDay(date);
  const toggleRest = useMutation({
    mutationFn: async () => {
      if (plans.rest) {
        await apiFetch("/api/plan-items/{plan_item_id}", {
          method: "delete",
          params: { plan_item_id: plans.rest.id },
        });
      } else {
        await apiFetch("/api/planned-rest", {
          method: "post",
          body: { id: crypto.randomUUID(), local_date: date },
        });
      }
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
      setAdding(false);
    },
  });
  return (
    <li
      className={`min-w-0 px-4 py-1.5 [@container(min-width:56rem)]:min-h-64 [@container(min-width:56rem)]:px-2 [@container(min-width:56rem)]:py-2 ${isToday ? "bg-pine-soft/45" : ""}`}
    >
      <div className="flex min-h-11 items-center gap-2 [@container(min-width:56rem)]:flex-wrap [@container(min-width:56rem)]:gap-x-1 [@container(min-width:56rem)]:gap-y-0.5">
        <h3 className="flex w-16 shrink-0 items-baseline gap-1.5" aria-label={longDate(date)}>
          <span className={`text-xs font-semibold ${isToday ? "text-pine-strong" : "text-muted"}`}>
            {weekdayShort(date)}
          </span>
          <span className={sectionTitle}>{Number(date.slice(8))}</span>
        </h3>
        {/* In a column (56rem wide and up) the pills take their own line under the date. */}
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2 [@container(min-width:56rem)]:order-last [@container(min-width:56rem)]:basis-full [@container(min-width:56rem)]:empty:hidden">
          {isToday && (
            <span className="rounded-full bg-pine px-2.5 py-0.5 text-2xs font-semibold text-on-pine">
              Today
            </span>
          )}
          {off && (
            <span className="rounded-full bg-stone-soft px-2.5 py-0.5 text-2xs font-semibold text-muted">
              Off day
            </span>
          )}
        </div>
        <div className="contents [@container(min-width:56rem)]:order-last [@container(min-width:56rem)]:block [@container(min-width:56rem)]:basis-full [@container(min-width:56rem)]:empty:hidden">
          <DayForecast day={weather} />
        </div>
        <button
          type="button"
          aria-label={`Add to ${longDate(date)}`}
          aria-expanded={adding}
          disabled={off === undefined}
          onClick={() => setAdding(!adding)}
          className={`-mr-2 inline-flex size-11 [@container(min-width:56rem)]:ml-auto items-center justify-center rounded-full transition-colors disabled:opacity-40 ${
            adding
              ? "bg-pine text-on-pine"
              : "text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
          }`}
        >
          <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className={`size-5 transition-transform ${adding ? "rotate-45" : ""}`}
            fill="none"
          >
            <path
              d="M12 5v14M5 12h14"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
      </div>
      {items.length > 0 && (
        <PlanList
          date={date}
          items={items}
          today={today}
          sessions={sessions}
          offers={offers}
          onOpen={onOpen}
          className="-mx-2 pb-1.5"
        />
      )}
      {workouts.length > 0 && (
        <div className="-mx-2 pb-1.5">
          <EntryRows done entries={workouts} sessions={sessions} units={units} onOpen={onOpen} />
        </div>
      )}
      {adding && (
        <div className="mb-2 flex flex-wrap gap-2 border-t border-line pt-2 [@container(min-width:56rem)]:flex-col">
          {/* Nothing is planned on an off day (PLAN-1): clear it first. */}
          {!off && (
            <button
              type="button"
              onClick={() => {
                setAdding(false);
                onOpen({ planning: date });
              }}
              className={addClass}
            >
              Plan a workout
            </button>
          )}
          {!off && !plans.rest?.outcome && (
            <button
              type="button"
              aria-pressed={plans.rest !== null}
              disabled={toggleRest.isPending}
              onClick={() => toggleRest.mutate()}
              className={addClass}
            >
              {plans.rest ? "Remove rest day" : "Plan a rest day"}
            </button>
          )}
          <button
            type="button"
            disabled={offDay.set.isPending || offDay.clear.isPending}
            onClick={() =>
              (off ? offDay.clear : offDay.set).mutate(undefined, {
                onSuccess: () => setAdding(false),
              })
            }
            className={addClass}
          >
            {off ? (weekly ? "Train this day anyway" : "Cancel day off") : "Take the day off"}
          </button>
          {(date <= today
            ? ([
                ["Log a workout", { kind: "workout", date }],
                ["Log a meal", { kind: "meal", date }],
                ["Log a drink", { kind: "drink", date }],
                // Steps as on Today: the day's steps to change, once recorded.
                [
                  "Steps",
                  steps ? { entry: steps } : { kind: "measurement", date, kinds: ["steps"] },
                ],
                ["Sleep or weight", { kind: "measurement", date, kinds: ["sleep", "body_weight"] }],
                ["How was the day?", { kind: "reflection", date }],
              ] satisfies [string, Open][])
            : []
          ).map(([label, open]) => (
            <button
              key={label}
              type="button"
              onClick={() => {
                setAdding(false);
                onOpen(open);
              }}
              className={addClass}
            >
              {label}
            </button>
          ))}
          {toggleRest.isError && (
            <p role="alert" className="w-full text-sm text-danger">
              Koach couldn't change the rest day. Try again.
            </p>
          )}
          {(offDay.set.isError || offDay.clear.isError) && (
            <p role="alert" className="w-full text-sm text-danger">
              Koach couldn't change the off day. Try again.
            </p>
          )}
        </div>
      )}
      {offDay.sheet}
    </li>
  );
}

const MARKS: Record<NonNullable<DayMark>, { dot: string; label: string }> = {
  done: { dot: "bg-pine", label: "a workout recorded" },
  planned: { dot: "border-[1.5px] border-pine-strong", label: "a workout planned" },
  rest: { dot: "bg-sky", label: "rest planned" },
};

// The week at a glance (mock 3, A11): seven days with a dot each, filled for
// a workout done, hollow for one planned, sky for rest; today is tinted.
export function WeekStrip({
  start,
  today,
  markOf,
}: {
  start: string;
  today: string;
  markOf: (date: string) => DayMark;
}) {
  return (
    <ol aria-label="The week at a glance" className="grid grid-cols-7 gap-1">
      {weekDays(start).map((date) => {
        const mark = markOf(date);
        const isToday = date === today;
        return (
          <li
            key={date}
            aria-current={isToday ? "date" : undefined}
            className={`flex flex-col items-center gap-1 rounded-2xl py-2 ${isToday ? "bg-pine-soft" : ""}`}
          >
            <span className="sr-only">
              {longDate(date)}
              {isToday ? ", today" : ""}
              {mark ? `, ${MARKS[mark].label}` : ""}
            </span>
            <span
              className={`text-2xs font-semibold ${isToday ? "text-pine-strong" : "text-muted"}`}
              aria-hidden="true"
            >
              {weekdayShort(date)}
            </span>
            <span aria-hidden="true" className="text-base font-semibold tabular-nums">
              {Number(date.slice(8))}
            </span>
            <span
              aria-hidden="true"
              className={`size-2 rounded-full ${mark ? MARKS[mark].dot : ""}`}
            />
          </li>
        );
      })}
    </ol>
  );
}

const addClass =
  "inline-flex min-h-11 items-center rounded-2xl bg-cream-deep px-3 text-sm font-semibold transition-colors disabled:opacity-50 [@media(hover:hover)]:hover:bg-line";

// The Log, then training setup: the workouts that plans copy their
// targets from (TRN-3), the programs that plan them by week (PROP-1), and the
// exercise library with each exercise's records and training max (TRN-8).
function TrainingSetup() {
  const [open, setOpen] = useState<"workouts" | "programs" | "library" | null>(null);
  const row =
    "flex min-h-12 w-full items-center gap-3 px-4 text-left text-sm font-semibold transition-colors [@media(hover:hover)]:hover:bg-cream";
  return (
    <section
      aria-label="Training setup"
      className="divide-y divide-line overflow-hidden rounded-3xl bg-card shadow-soft"
    >
      <Link to="/week/log" className={row}>
        <span className="flex-1">Log</span>
        <span className="text-xs font-normal text-muted">Every day, newest first</span>
        <Chevron />
      </Link>
      <button type="button" onClick={() => setOpen("workouts")} className={row}>
        <span className="flex-1">Workouts</span>
        <Chevron />
      </button>
      <button type="button" onClick={() => setOpen("programs")} className={row}>
        <span className="flex-1">Programs</span>
        <Chevron />
      </button>
      <button type="button" onClick={() => setOpen("library")} className={row}>
        <span className="flex-1">Exercise library</span>
        <Chevron />
      </button>
      {open === "workouts" && <WorkoutsSheet onClose={() => setOpen(null)} />}
      {open === "programs" && <ProgramsSheet onClose={() => setOpen(null)} />}
      {open === "library" && <ExerciseLibrarySheet onClose={() => setOpen(null)} />}
    </section>
  );
}

// The current season's week habits that show in this week (UI-5), each with
// its progress and recent record as on Season. Day habits stay on Today.
function WeekHabits({ start, current }: { start: string; current: boolean }) {
  const tree = useQuery({
    queryKey: ["season", "current", start],
    queryFn: () => apiFetch("/api/seasons/current", { query: { on: start } }),
  });
  // Under "entries", so a save from a sheet on this screen refreshes it.
  const progress = useQuery({
    queryKey: ["entries", "progress", start],
    queryFn: () => apiFetch("/api/progress", { query: { on: start } }),
  });
  const habits: HabitNode[] = treeHabits(tree.data?.current?.goals ?? []).filter(
    (h) => h.habit.period === "week",
  );
  if (tree.isError || progress.isError) {
    return (
      <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
        <p>Koach couldn't load this week's habits.</p>
        <button
          type="button"
          onClick={() => {
            tree.refetch();
            progress.refetch();
          }}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </section>
    );
  }
  if (habits.length === 0) return null;
  const byHabit = new Map(progress.data?.habits.map((h) => [h.habit_id, h]));
  return (
    <section aria-labelledby="week-habits" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="week-habits" className={sectionTitle}>
        {current ? "This week's habits" : "Week habits"}
      </h2>
      {/* Two columns of habits when Week is wide (redesign 23). */}
      <ul className="-mx-1 mt-1 divide-y divide-line wider:grid wider:grid-cols-2 wider:gap-x-10 wider:divide-y-0 wider:[&>li]:!border-b wider:[&>li]:border-line wider:[&>li:last-child]:!border-b-0 wider:[&>li:nth-last-child(2):nth-child(odd)]:!border-b-0">
        {habits.map((node) => (
          <WeekHabit key={node.habit.id} node={node} progress={byHabit.get(node.habit.id)} />
        ))}
      </ul>
    </section>
  );
}

function WeekHabit({ node, progress }: { node: HabitNode; progress: HabitProgress | undefined }) {
  const { habit } = node;
  // The target in force on the week's last day, from the progress read.
  const target = progress ? progress.target : node.target;
  return (
    <li className="flex min-h-11 items-center gap-2 px-1 py-1.5">
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold">{habit.title}</span>
        <span className="block text-xs text-muted">{habitLine(habit, target)}</span>
      </span>
      {progress && (
        <span className="flex shrink-0 flex-col items-end gap-1">
          <span className={`text-sm font-semibold tabular-nums ${progressTone(progress.progress)}`}>
            <span aria-hidden="true">{compactProgress(habit, progress.progress, target)}</span>
            <span className="sr-only">{progressSentence(habit, progress.progress, target)}</span>
          </span>
          <RecordMarks record={progress.record} label={recordLabel(habit, progress.record)} />
        </span>
      )}
    </li>
  );
}

export function Chevron({ left = false }: { left?: boolean }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none">
      <path
        d={left ? "M15 6l-6 6 6 6" : "M9 6l6 6-6 6"}
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

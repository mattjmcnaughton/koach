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
import { screenTitle, sectionTitle } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { Earlier } from "./Earlier";
import { PlanList } from "./PlanRows";
import { addDays, longDate, weekDays, weekLabel, weekStart, weekdayShort } from "./dates";
import { byDate, readWeek } from "./log";
import { type DayPlans, isOpen, linkedEntries, planOffers, plansByDate } from "./plans";

// Week (UI-5): the week's habits, then one card of seven day rows with a
// single "+" each, then Earlier (UI-6). The screen makes a fixed set of reads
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
    "inline-flex size-11 items-center justify-center rounded-2xl bg-cream-deep text-ink transition-colors [@media(hover:hover)]:hover:bg-line";

  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between gap-2 pt-2">
        <div>
          <h1 className={screenTitle}>Week</h1>
          <p className="text-sm text-muted">
            {start === thisWeek ? `This week · ${weekLabel(start)}` : weekLabel(start)}
          </p>
        </div>
        <div className="flex gap-2">
          {start !== thisWeek && (
            <button
              type="button"
              onClick={() => setShown(thisWeek)}
              className="inline-flex min-h-11 items-center rounded-2xl bg-cream-deep px-4 text-sm font-semibold transition-colors [@media(hover:hover)]:hover:bg-line"
            >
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

  return (
    <>
      <WeekHabits start={start} current={start === weekStart(today)} />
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
          <ul className="divide-y divide-line">
            {weekDays(start).map((date) => (
              <DayRow
                key={date}
                date={date}
                today={today}
                plans={plans(date)}
                off={offDays.data?.has(date)}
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
      <Link
        to="/week/review"
        search={{ week: start }}
        className="flex min-h-12 items-center gap-3 rounded-3xl bg-card px-4 text-sm font-semibold shadow-soft transition-colors [@media(hover:hover)]:hover:bg-cream"
      >
        <span className="flex-1">Review this week</span>
        <Chevron />
      </Link>
      <TrainingSetup />
      <Earlier before={start} today={today} units={units} onOpen={setOpen} />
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
  linked: Set<string>;
  entries: Entry[] | null;
  sessions: Sessions;
  units: Units;
  weather: Day | undefined;
  onOpen: (open: Open) => void;
}) {
  const [showLog, setShowLog] = useState(false);
  const [adding, setAdding] = useState(false);
  const isToday = date === today;
  // Training shows on the day itself, as in the prototype; the rest of the
  // log opens from "N in log".
  // A workout an outcome links shows through its plan item instead.
  const workouts = entries?.filter((e) => e.kind === "training_session" && !linked.has(e.id)) ?? [];
  const rest = entries?.filter((e) => e.kind !== "training_session") ?? [];
  const count = rest.length;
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
    <li className={`px-4 py-1.5 ${isToday ? "bg-pine-soft/45" : ""}`}>
      <div className="flex min-h-11 items-center gap-2">
        <h3 className="flex w-16 shrink-0 items-baseline gap-1.5" aria-label={longDate(date)}>
          <span className={`text-xs font-semibold ${isToday ? "text-pine-strong" : "text-muted"}`}>
            {weekdayShort(date)}
          </span>
          <span className={sectionTitle}>{Number(date.slice(8))}</span>
        </h3>
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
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
          {isOpen(plans) && off === false && <span className="text-xs text-faint">Open</span>}
        </div>
        <DayForecast day={weather} />
        {count > 0 && (
          <button
            type="button"
            aria-expanded={showLog}
            onClick={() => setShowLog(!showLog)}
            className="inline-flex min-h-11 items-center rounded-2xl px-2 text-xs font-semibold text-muted transition-colors [@media(hover:hover)]:hover:bg-cream"
          >
            {count} in log
          </button>
        )}
        <button
          type="button"
          aria-label={`Add to ${longDate(date)}`}
          aria-expanded={adding}
          disabled={off === undefined}
          onClick={() => setAdding(!adding)}
          className={`-mr-2 inline-flex size-11 items-center justify-center rounded-full transition-colors disabled:opacity-40 ${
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
          <EntryRows entries={workouts} sessions={sessions} units={units} onOpen={onOpen} />
        </div>
      )}
      {showLog && rest.length > 0 && (
        <div className="-mx-2 pb-1.5">
          <EntryRows entries={rest} sessions={sessions} units={units} onOpen={onOpen} />
        </div>
      )}
      {adding && (
        <div className="mb-2 flex flex-wrap gap-2 border-t border-line pt-2">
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
            {off ? "Cancel day off" : "Take the day off"}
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

const addClass =
  "inline-flex min-h-11 items-center rounded-2xl bg-cream-deep px-3 text-sm font-semibold transition-colors disabled:opacity-50 [@media(hover:hover)]:hover:bg-line";

// Training setup, as in the prototype: the workouts that plans copy their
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
      <ul className="-mx-1 mt-1 divide-y divide-line">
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

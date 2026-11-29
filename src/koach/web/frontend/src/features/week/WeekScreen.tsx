import { EntryRows, EntrySheet, type Open, type Sessions } from "@/features/log/EntryRows";
import { type Entry, type Units, todayIn } from "@/features/log/measurements";
import { RecordMarks } from "@/features/season/RecordMarks";
import type { HabitNode } from "@/features/season/format";
import { habitLine } from "@/features/season/format";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
  recordLabel,
} from "@/features/season/progress";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Earlier } from "./Earlier";
import { addDays, longDate, weekDays, weekLabel, weekStart, weekdayShort } from "./dates";
import { byDate, readWeek } from "./log";
import { type DayPlans, isOpen, usePlans } from "./plans";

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
    "inline-flex size-11 items-center justify-center rounded-2xl border border-line-strong bg-card text-ink transition-colors [@media(hover:hover)]:hover:bg-cream";

  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between gap-2 pt-2">
        <div>
          <h1 className="font-display text-3xl font-semibold">Week</h1>
          <p className="text-sm text-muted">
            {start === thisWeek ? `This week · ${weekLabel(start)}` : weekLabel(start)}
          </p>
        </div>
        <div className="flex gap-2">
          {start !== thisWeek && (
            <button
              type="button"
              onClick={() => setShown(thisWeek)}
              className="inline-flex min-h-11 items-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold transition-colors [@media(hover:hover)]:hover:bg-cream"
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
  const plans = usePlans(start, end);
  const [open, setOpen] = useState<Open>(null);
  const days = byDate(log.data?.entries ?? []);

  return (
    <>
      <WeekHabits start={start} current={start === weekStart(today)} />
      <section
        aria-label={`Days, ${weekLabel(start)}`}
        className="overflow-hidden rounded-3xl bg-card shadow-soft"
      >
        {log.isError ? (
          <div role="alert" className="space-y-1 bg-danger-soft p-4 text-sm text-danger">
            <p>Koach couldn't load this week's log.</p>
            <button
              type="button"
              onClick={() => log.refetch()}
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
                entries={log.data ? (days.get(date) ?? []) : null}
                sessions={sessions}
                units={units}
                onOpen={setOpen}
              />
            ))}
          </ul>
        )}
      </section>
      <Earlier before={start} units={units} onOpen={setOpen} />
      <EntrySheet open={open} units={units} onClose={() => setOpen(null)} />
    </>
  );
}

// One day: its date, whether it is open, its training sessions, how much else
// is in its log (tap to see it), and one "+" for what can be added. Plan items join from T15 (plans.ts);
// until then a day still to come has nothing to add, so it has no "+".
function DayRow({
  date,
  today,
  plans,
  entries,
  sessions,
  units,
  onOpen,
}: {
  date: string;
  today: string;
  plans: DayPlans;
  entries: Entry[] | null;
  sessions: Sessions;
  units: Units;
  onOpen: (open: Open) => void;
}) {
  const [showLog, setShowLog] = useState(false);
  const [adding, setAdding] = useState(false);
  const isToday = date === today;
  // Training shows on the day itself, as in the prototype; the rest of the
  // log opens from "N in log".
  const workouts = entries?.filter((e) => e.kind === "training_session") ?? [];
  const rest = entries?.filter((e) => e.kind !== "training_session") ?? [];
  const count = rest.length;
  return (
    <li className={`px-4 py-1.5 ${isToday ? "bg-pine-soft/45" : ""}`}>
      <div className="flex min-h-11 items-center gap-2">
        <h3 className="flex w-16 shrink-0 items-baseline gap-1.5" aria-label={longDate(date)}>
          <span className={`text-xs font-semibold ${isToday ? "text-pine-strong" : "text-muted"}`}>
            {weekdayShort(date)}
          </span>
          <span className="font-display text-lg font-semibold">{Number(date.slice(8))}</span>
        </h3>
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
          {isToday && (
            <span className="rounded-full bg-pine px-2.5 py-0.5 text-2xs font-semibold text-white">
              Today
            </span>
          )}
          {isOpen(plans) && <span className="text-xs text-faint">Open</span>}
        </div>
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
        {date <= today && (
          <button
            type="button"
            aria-label={`Add to ${longDate(date)}`}
            aria-expanded={adding}
            onClick={() => setAdding(!adding)}
            className={`-mr-2 inline-flex size-11 items-center justify-center rounded-full transition-colors ${
              adding
                ? "bg-pine text-white"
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
        )}
      </div>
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
          {(
            [
              ["workout", "Workout"],
              ["meal", "Meal"],
              ["drink", "Drink"],
              ["measurement", "Measurement"],
            ] as const
          ).map(([kind, label]) => (
            <button
              key={kind}
              type="button"
              onClick={() => {
                setAdding(false);
                onOpen({ kind, date });
              }}
              className="inline-flex min-h-11 items-center rounded-2xl border border-line-strong bg-card px-3 text-sm font-semibold transition-colors [@media(hover:hover)]:hover:bg-cream"
            >
              {label}
            </button>
          ))}
        </div>
      )}
    </li>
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
  const habits: HabitNode[] = (tree.data?.current?.goals ?? []).flatMap((g) =>
    g.systems.flatMap((s) => s.habits.filter((h) => h.habit.period === "week")),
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
      <h2 id="week-habits" className="font-display text-lg font-semibold">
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

function Chevron({ left = false }: { left?: boolean }) {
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

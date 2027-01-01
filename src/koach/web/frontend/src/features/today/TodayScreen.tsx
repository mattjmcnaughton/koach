import { useConversationOpener } from "@/components/TellKoach";
import { EntrySheet, type Open } from "@/features/log/EntryRows";
import { type Units, todayIn } from "@/features/log/measurements";
import { useOffDay, useOffDays } from "@/features/off-days/offDays";
import { Answer } from "@/features/season/Answer";
import type { HabitNode, Target } from "@/features/season/format";
import { treeHabits } from "@/features/season/format";
import type { Goal } from "@/features/season/format";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
  targetText,
} from "@/features/season/progress";
import { activityLabel, ruckExercise } from "@/features/training/training";
import { TodayForecast } from "@/features/weather/Weather";
import { PlanItemSheet, PlanRow } from "@/features/week/PlanRows";
import { addDays, longDate, weekdayLong } from "@/features/week/dates";
import {
  type OutcomeKind,
  type PlanItem,
  isOpen,
  planTitle,
  plansByDate,
} from "@/features/week/plans";
import { IN_PROGRESS } from "@/features/workout/live";
import { ApiError, apiFetch } from "@/lib/api";
import {
  FailureNote,
  Icon,
  card,
  ghostButton,
  primaryButton,
  screenTitle,
  secondaryButton,
  sectionTitle,
  toast,
} from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { FinishSheet } from "./FinishSheet";
import { OfferLine } from "./OfferLine";
import { type CardAction, PlanCard } from "./PlanCard";
import { RecordRuckSheet } from "./RecordRuckSheet";
import { RecordRunSheet } from "./RecordRunSheet";
import { Suggestion } from "./Suggestion";
import { TodayLog } from "./TodayLog";
import { useDayLog } from "./dayLog";
import type { PlanRecording } from "./planText";
import { dayLine, dayTitle, ringFill, ringHabits, ringValue, seasonWeek, shownDay } from "./today";

// Today (UI-2, mock 1), top to bottom: the day and the season's week over the
// title, the forecast line (T78), the quick-add chips one tap from opening the
// app, today's plan items or an open day, up to four numbers, the offer line,
// today's log with its add row, the day's check-ins and a line for the week's
// habits. Meals, drinks and workouts are added from the log's row (mock 2); the
// exercise library is on Week's Training setup. The screen makes a fixed set of
// reads whatever the day holds: the profile, the season tree and habit progress
// for today, today's entries and training sessions in one range read each, the
// usual meals, and the newest open offer for its line.
//
// The arrows beside the title step back a day at a time, and forward to today
// but never past it (Matt, 8 Dec); on any earlier day, a Today link beside them
// jumps straight back. An earlier day is in the URL (?date=) and shows that
// day's plan, numbers, log and check-ins, each added to or changed through the
// same sheets, dated to that day; the forecast and the morning suggestion are
// today's alone.
export function TodayScreen({ date }: { date?: string }) {
  // Today is the profile's date, not the device's (constitution 6.1).
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  // The day shown: today, or the earlier day the URL asks for.
  const day = today ? shownDay(date, today) : null;
  const isToday = day === today;
  const tree = useQuery({
    queryKey: ["season", "current", day],
    enabled: day !== null,
    queryFn: () => apiFetch("/api/seasons/current", { query: { on: day ?? "" } }),
  });
  const season = tree.data?.current?.season;
  // Progress fills in the numbers and rows, under "entries" so a save refreshes it.
  const progress = useQuery({
    queryKey: ["entries", "progress", day],
    enabled: day !== null && !!tree.data?.current,
    queryFn: () => apiFetch("/api/progress", { query: { on: day ?? "" } }),
  });
  const byHabit = new Map(progress.data?.habits.map((h) => [h.habit_id, h]));
  const progressOf: ProgressOf = (id) => byHabit.get(id);
  const { rings, rest } = ringHabits(treeHabits(tree.data?.current?.goals ?? []));

  return (
    <div className="space-y-4 [container-type:inline-size]">
      <header className="pt-2">
        {day && (
          <p className="text-xs font-medium text-muted">
            {dayLine(day)}
            {season && (
              <>
                {" · "}Week {seasonWeek(season.starts_on, day)} of{" "}
                <span className="font-semibold text-pine-strong">{season.name}</span>
              </>
            )}
          </p>
        )}
        <div className="mt-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-1 md:justify-start md:gap-x-4">
          <h1 className={screenTitle}>{day && today ? dayTitle(day, today) : "Today"}</h1>
          {day && today && (
            <nav
              aria-label="Days"
              className="ml-auto -mr-2 flex shrink-0 items-center md:mr-0 md:ml-0"
            >
              {/* Matches Week's "This week" before the arrows, so the back arrow stays under the thumb on a phone. */}
              {!isToday && (
                <Link
                  to="/today"
                  search={{}}
                  className={`${secondaryButton} mr-1 shrink-0 whitespace-nowrap`}
                >
                  Today
                </Link>
              )}
              <Link
                to="/today"
                search={{ date: addDays(day, -1) }}
                aria-label={`Previous day, ${longDate(addDays(day, -1))}`}
                className={dayArrow}
              >
                <Icon name="left" className="size-5" />
              </Link>
              {/* No day after today: its place stays so the left arrow doesn't move. */}
              {isToday ? (
                <span aria-hidden="true" className="size-11" />
              ) : (
                <Link
                  to="/today"
                  search={addDays(day, 1) === today ? {} : { date: addDays(day, 1) }}
                  aria-label={`Next day, ${longDate(addDays(day, 1))}`}
                  className={dayArrow}
                >
                  <Icon name="right" className="size-5" />
                </Link>
              )}
            </nav>
          )}
        </div>
        {/* The day's forecast at the home city, or how to get one (T78). */}
        {isToday && day && profile.data && (
          <TodayForecast today={day} zone={profile.data.time_zone} />
        )}
      </header>
      {profile.data && day ? (
        <>
          {isToday && <Suggestion today={day} zone={profile.data.time_zone} />}
          {tree.isError && (
            <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
              <p>Koach couldn't load your habits.</p>
              <button
                type="button"
                onClick={() => tree.refetch()}
                className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
              >
                Load again
              </button>
            </section>
          )}
          {progress.isError && (
            <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
              <p>Koach couldn't load today's progress.</p>
              <button
                type="button"
                onClick={() => progress.refetch()}
                className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
              >
                Load again
              </button>
            </section>
          )}
          {tree.data && !tree.data.current && <NoSeason />}
          {/* Phones keep one column in reading order. From 48rem of Today's own
              width the plan and log take the main column and the numbers sit in an
              aside (mock 7); from 70rem the plan and the log are columns of their
              own (redesign 23). The wrappers are display:contents when narrow so
              `order` sets the phone order. */}
          <div className="flex flex-col gap-4 wide:grid wide:grid-cols-[minmax(0,1fr)_22rem] wide:items-start wide:gap-6">
            <div className="contents wide:flex wide:flex-col wide:gap-4 wider:grid wider:grid-cols-2 wider:items-start wider:gap-6">
              <div className="order-1 empty:hidden">
                <Plans
                  today={day}
                  units={profile.data.units}
                  goals={(tree.data?.current?.goals ?? []).map((g) => g.goal)}
                />
              </div>
              <div className="order-4 empty:hidden">
                <TodayLog date={day} isToday={isToday} units={profile.data.units} />
              </div>
            </div>
            <aside
              aria-label="Today's numbers"
              className="contents wide:flex wide:flex-col wide:gap-4"
            >
              <div className="order-2 empty:hidden">
                <Numbers
                  rings={rings}
                  progressOf={progressOf}
                  date={day}
                  units={profile.data.units}
                />
              </div>
              <div className="order-3 empty:hidden">
                <OfferLine />
              </div>
              <div className="order-5 space-y-4 empty:hidden">
                <HabitLines habits={rest} today={day} progressOf={progressOf} />
              </div>
            </aside>
          </div>
        </>
      ) : profile.isError ? (
        <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
          <p>Koach couldn't load today.</p>
          <button
            type="button"
            onClick={() => profile.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </section>
      ) : (
        <p className="text-sm text-muted">Loading today…</p>
      )}
    </div>
  );
}

function NoSeason() {
  return (
    <section className="rounded-3xl bg-pine-soft p-4">
      <p className="font-display text-xl font-semibold text-pine-strong">No season yet</p>
      <Link
        to="/season"
        className="mt-3 inline-flex min-h-11 items-center rounded-2xl bg-pine px-4 text-sm font-semibold text-on-pine [@media(hover:hover)]:hover:brightness-110"
      >
        Start a season
      </Link>
    </section>
  );
}

// Today's plan items (UI-2 item 3, UI-3, PLAN-4, PLAN-7), from today's log
// read, so they add no read of their own. Each item is its row, as on Week,
// with its pill; unrecorded, planned rest has Done and Something else in one
// light row beneath it, and a workout its card's actions. Each opens
// the plan item's sheet: Done records as it opens and offers Add details
// (D13), the others open with their form. With nothing planned, an open day,
// which can be made an off day; an off day is a stone card that clears it (T43).
// "Koach has an offer" (OfferLine) sits after this section, before the habits' rows.
function Plans({ today, units, goals }: { today: string; units: Units; goals: Goal[] }) {
  const log = useDayLog(today);
  const offDays = useOffDays(today, today);
  const offDay = useOffDay(today);
  const queryClient = useQueryClient();
  // The library and goal status only matter to a planned workout's card, so a
  // day without one reads neither.
  const workouts = !!log.data && plansByDate(log.data.plans)(today).workouts.length > 0;
  const library = useQuery({
    queryKey: ["exercises"],
    queryFn: () => apiFetch("/api/exercises"),
    enabled: workouts,
  });
  const byId = new Map((library.data?.exercises ?? []).map((x) => [x.id, x]));
  // Best and gap read live from the log (T71), under "entries" so a save refreshes them.
  const statuses = useQuery({
    queryKey: ["entries", "goal-status", today],
    queryFn: () => apiFetch("/api/goal-status"),
    enabled: workouts,
  });
  const [open, setOpen] = useState<{ item: PlanItem; start?: OutcomeKind } | null>(null);
  const { openNew } = useConversationOpener();
  const [running, setRunning] = useState<PlanItem | null>(null);
  const [rucking, setRucking] = useState<PlanItem | null>(null);
  const ruck = ruckExercise(byId.values());
  const [finishing, setFinishing] = useState<PlanRecording | null>(null);
  const navigate = useNavigate();
  // The workout in progress, on any device (T74): its card resumes it.
  const live = useQuery({
    queryKey: IN_PROGRESS,
    queryFn: () => apiFetch("/api/training-sessions/in-progress"),
  });
  const inProgress = live.data?.workout ?? null;
  const startIds = useRef(new Map<string, string>());
  const start = useMutation({
    mutationFn: (item: PlanItem) => {
      const id = startIds.current.get(item.id) ?? crypto.randomUUID();
      startIds.current.set(item.id, id);
      return apiFetch("/api/planned-workouts/{plan_item_id}/start", {
        method: "post",
        params: { plan_item_id: item.id },
        body: { id, local_date: today },
      });
    },
    onSuccess: (found, item) => {
      startIds.current.delete(item.id);
      queryClient.setQueryData(IN_PROGRESS, { workout: found });
      navigate({ to: "/workout" });
    },
  });
  // Done as planned: the plan's sets, recorded at once, then Finish to confirm (T73).
  // One entry ID per plan item, so a retry after a lost reply returns the session.
  const entryIds = useRef(new Map<string, string>());
  const asPlanned = useMutation({
    mutationFn: (item: PlanItem) => {
      const id = entryIds.current.get(item.id) ?? crypto.randomUUID();
      entryIds.current.set(item.id, id);
      return apiFetch("/api/planned-workouts/{plan_item_id}/record", {
        method: "post",
        params: { plan_item_id: item.id },
        body: { id },
      });
    },
    onSuccess: async (found, item) => {
      entryIds.current.delete(item.id);
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
      setFinishing(found);
    },
  });
  const act = (item: PlanItem, action: CardAction) => {
    if (action === "start") {
      if (inProgress) navigate({ to: "/workout" });
      else start.mutate(item);
    } else if (action === "as_planned") asPlanned.mutate(item);
    else if (action === "record_run") setRunning(item);
    else if (action === "record_ruck") setRucking(item);
    else if (action === "open") setOpen({ item });
    else setOpen({ item, start: action });
  };
  if (offDays.isError) {
    return (
      <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
        <p>Koach couldn't load today's plan.</p>
        <button
          type="button"
          onClick={() => offDays.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </section>
    );
  }
  if (!log.data || !offDays.data) return null;
  const plans = plansByDate(log.data.plans)(today);
  const off = offDays.data.has(today);
  // Off by the weekly off days: clearing makes just today ordinary.
  const weekly = offDays.data.get(today) === true;
  const failed = (offDay.set.isError || offDay.clear.isError) && (
    <FailureNote>
      {off ? "Koach couldn't clear the off day." : "Koach couldn't make today an off day."} Try
      again.
    </FailureNote>
  );
  // A workout in progress that today's cards don't hold: unplanned, or from
  // another day's plan (T74).
  const resume = inProgress &&
    !plans.workouts.some((item) => item.id === inProgress.plan_item?.id) && (
      <article
        aria-label="Workout in progress"
        className={`flex items-center justify-between gap-3 ${card}`}
      >
        <span>
          <span className="block text-xs text-muted">In progress</span>
          <span className="block font-display text-2xl font-medium">
            {inProgress.plan_item?.workout?.name ?? activityLabel(inProgress.session.activity_type)}
          </span>
        </span>
        <button
          type="button"
          onClick={() => navigate({ to: "/workout" })}
          className={`${primaryButton} shrink-0`}
        >
          <Icon name="play" />
          Resume
        </button>
      </article>
    );
  const sheet = (
    <>
      {open && (
        <PlanItemSheet
          key={open.item.id}
          item={open.item}
          start={open.start}
          units={units}
          onClose={() => setOpen(null)}
          onTell={
            open.item.workout
              ? () => {
                  setOpen(null);
                  openNew(`${planTitle(open.item)}: as planned, except `);
                }
              : undefined
          }
        />
      )}
      {running && (
        <RecordRunSheet
          item={running}
          units={units}
          library={byId}
          onClose={() => setRunning(null)}
          onRecorded={async (found) => {
            await queryClient.invalidateQueries({ queryKey: ["entries"] });
            setRunning(null);
            setFinishing(found);
          }}
        />
      )}
      {rucking && ruck && (
        <RecordRuckSheet
          item={rucking}
          units={units}
          ruck={ruck}
          onClose={() => setRucking(null)}
          onRecorded={async (found) => {
            await queryClient.invalidateQueries({ queryKey: ["entries"] });
            setRucking(null);
            setFinishing(found);
          }}
        />
      )}
      {finishing && (
        <FinishSheet
          found={finishing}
          library={byId}
          goals={goals}
          units={units}
          onClose={() => setFinishing(null)}
          onSaved={(message) => {
            setFinishing(null);
            toast(message);
          }}
        />
      )}
    </>
  );
  if (isOpen(plans) && !off) {
    return (
      <>
        {resume}
        <section aria-label="Today's plan" className="rounded-3xl bg-pine-soft p-4">
          <p className="font-display text-2xl font-medium text-pine-strong">An open day</p>
          <p className="mt-0.5 text-sm text-pine-strong">
            Nothing planned. Move, rest, or see what happens.
          </p>
          <button
            type="button"
            disabled={offDay.set.isPending}
            onClick={() => offDay.set.mutate()}
            className={`${ghostButton} mt-1 -mb-2 -ml-2.5`}
          >
            Take the day off
          </button>
          {failed}
          {offDay.sheet}
        </section>
        {sheet}
      </>
    );
  }
  // On an off day only plan items with outcomes are left (PLAN-8).
  const items = [...(plans.rest ? [plans.rest] : []), ...plans.workouts];
  return (
    <section aria-label="Today's plan" className="space-y-2">
      {resume}
      {off && (
        <article aria-label="Off day" className="rounded-3xl bg-stone-soft p-4">
          <p className="font-display text-2xl font-medium">Off day</p>
          <p className="text-sm text-muted">
            {weekly
              ? `Every ${weekdayLong(today)} is set aside from the season.`
              : "Set aside from the season."}
          </p>
          <button
            type="button"
            disabled={offDay.clear.isPending}
            onClick={() => offDay.clear.mutate()}
            className={`${ghostButton} mt-1 -mb-2 -ml-3`}
          >
            {weekly ? "Train today anyway" : "Clear off day"}
          </button>
          {failed}
        </article>
      )}
      {items.map((item) =>
        item.workout ? (
          <PlanCard
            key={item.id}
            item={item}
            today={today}
            units={units}
            library={byId}
            goals={goals}
            statuses={statuses.data?.goals ?? []}
            session={log.data.sessions.get(item.outcome?.entry_id ?? "")}
            pending={
              asPlanned.isPending && asPlanned.variables?.id === item.id
                ? "as_planned"
                : start.isPending && start.variables?.id === item.id
                  ? "start"
                  : null
            }
            live={inProgress?.plan_item?.id === item.id}
            onAction={(action) => act(item, action)}
          />
        ) : (
          <article
            key={item.id}
            aria-label={planTitle(item)}
            // Rest is its own tinted row, not a box inside a white card.
            className={
              item.kind === "rest"
                ? "rounded-3xl [&_li]:rounded-3xl [&_li>button]:rounded-3xl [&_li>button]:px-4 [&_li>button]:py-3"
                : "rounded-3xl bg-card p-2 shadow-soft"
            }
          >
            <ul>
              <PlanRow
                item={item}
                today={today}
                sessions={log.data.sessions}
                onOpen={(plan) => setOpen({ item: plan })}
              />
            </ul>
          </article>
        ),
      )}
      {start.isError && (
        <FailureNote>
          {start.error instanceof ApiError && start.error.code === "workout_in_progress"
            ? "Another workout is in progress. Finish it first."
            : start.error instanceof ApiError && start.error.code === "plan_item_recorded"
              ? "That workout is already recorded."
              : "Koach couldn't start it. Try again."}
        </FailureNote>
      )}
      {asPlanned.isError && (
        <FailureNote>
          {asPlanned.error instanceof ApiError && asPlanned.error.code === "plan_item_recorded"
            ? "That workout is already recorded."
            : "Koach couldn't record that. Try again."}
        </FailureNote>
      )}
      {sheet}
      {offDay.sheet}
    </section>
  );
}

// A day arrow beside the title: an icon button that is a link, so ?date= is its address.
const dayArrow =
  "grid size-11 place-items-center rounded-full text-muted transition-[background-color,color,transform] duration-150 active:scale-95 active:bg-cream-deep [@media(hover:hover)]:hover:bg-cream-deep [@media(hover:hover)]:hover:text-ink";

type ProgressOf = (habitId: string) => HabitProgress | undefined;

// Today's numbers (mock 1): each ring habit's label, its value large, "of"
// its target, and a thin bar; "—" before anything is recorded, honey when over.
// Steps not yet recorded offer Add beside the "—" (A3).
const COLUMNS = ["", "grid-cols-1", "grid-cols-2", "grid-cols-3", "grid-cols-2 sm:grid-cols-4"];

function Numbers({
  rings,
  progressOf,
  date,
  units,
}: {
  rings: (HabitNode & { label: string })[];
  progressOf: ProgressOf;
  date: string;
  units: Units;
}) {
  const [open, setOpen] = useState<Open>(null);
  if (rings.length === 0) return null;
  return (
    <>
      <ul
        aria-label="Today at a glance"
        className={`grid gap-x-5 gap-y-4 ${card} ${COLUMNS[rings.length]}`}
      >
        {rings.map((ring) => (
          <NumberItem
            key={ring.habit.id}
            node={ring}
            label={ring.label}
            progress={progressOf(ring.habit.id)}
            onAdd={() => setOpen({ kind: "measurement", date, kinds: ["steps"] })}
          />
        ))}
      </ul>
      <EntrySheet open={open} units={units} onClose={() => setOpen(null)} />
    </>
  );
}

function NumberItem({
  node,
  label,
  progress,
  onAdd,
}: {
  node: HabitNode;
  label: string;
  progress: HabitProgress | undefined;
  onAdd: () => void;
}) {
  const target: Target | null = progress ? progress.target : node.target;
  const reading = progress?.progress;
  const fill = reading && reading.state !== "off" ? ringFill(reading, target) : null;
  const goal = targetText(node.habit, target);
  const of =
    goal === null ? null : /\D$/.test(goal) ? `of ${goal}` : `of ${goal} ${label.toLowerCase()}`;
  return (
    <li className="min-w-0">
      <span className="sr-only">
        {node.habit.title}: {reading ? progressSentence(node.habit, reading, target) : "Loading"}
      </span>
      <div>
        <p aria-hidden="true" className="text-2xs font-semibold text-muted">
          {label}
        </p>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1">
          <p
            aria-hidden="true"
            className={`text-stat font-semibold tabular-nums ${
              reading ? progressTone(reading) : "text-faint"
            }`}
          >
            {reading ? ringValue(reading) : "—"}
          </p>
          {node.habit.measurement_kind === "steps" && reading?.state === "not_recorded" && (
            <button
              type="button"
              onClick={onAdd}
              aria-label="Add steps"
              className="tap-44 inline-flex min-h-8 items-center gap-1 rounded-full bg-pine-soft px-2.5 text-xs font-semibold text-pine-strong active:scale-95 [@media(hover:hover)]:hover:bg-pine-soft/70"
            >
              <Icon name="plus" className="size-3.5" />
              Add
            </button>
          )}
        </div>
        {/* Wraps rather than truncates: "of about 2,200 kcal" is wider than a third. */}
        <p aria-hidden="true" className="text-xs text-muted">
          {reading?.state === "off" ? "Off day" : (of ?? "\u00a0")}
        </p>
        <div
          aria-hidden="true"
          className="mt-2 h-1 overflow-hidden rounded-full bg-cream-deep"
          data-bar={fill === null ? "empty" : "filled"}
        >
          {fill !== null && fill > 0 && (
            <div
              className={`h-full rounded-full ${reading?.state === "over" ? "bg-honey" : "bg-pine"} transition-[width] duration-500 motion-reduce:transition-none`}
              style={{ width: `${fill * 100}%` }}
            />
          )}
        </div>
      </div>
    </li>
  );
}

// The remaining day habits, one ruled line each, with Yes and No for a
// check-in (UI-2 item 5). The week's counts are on Week, not repeated here (Matt, 4 Dec).
function HabitLines({
  habits,
  today,
  progressOf,
}: {
  habits: HabitNode[];
  today: string;
  progressOf: ProgressOf;
}) {
  // A weekly check-in is answered here too; the week's counts are on Week.
  const day = habits.filter(
    (node) => node.habit.period !== "week" || node.habit.measure === "check_in",
  );
  return (
    <>
      {day.length > 0 && (
        <section aria-labelledby="habits-title" className={card}>
          <h2 id="habits-title" className={sectionTitle}>
            Check-ins
          </h2>
          <ul className="mt-1 divide-y divide-line">
            {day.map((node) => (
              <HabitLine
                key={node.habit.id}
                node={node}
                today={today}
                progress={progressOf(node.habit.id)}
              />
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function HabitLine({
  node,
  today,
  progress,
}: {
  node: HabitNode;
  today: string;
  progress: HabitProgress | undefined;
}) {
  const { habit } = node;
  const target = progress ? progress.target : node.target;
  return (
    <li className="flex min-h-12 items-center gap-3 py-1">
      <span className="min-w-0 flex-1 text-sm">
        <span className="line-clamp-2">{habit.title}</span>
      </span>
      {/* On an off day a day habit reads Off, a check-in too (PLAN-9). */}
      {habit.measure === "check_in" && progress?.progress.state !== "off" ? (
        <Answer node={node} today={today} />
      ) : (
        progress && (
          <span
            className={`shrink-0 text-sm font-semibold tabular-nums ${progressTone(progress.progress)}`}
          >
            <span aria-hidden="true">{compactProgress(habit, progress.progress, target)}</span>
            <span className="sr-only">{progressSentence(habit, progress.progress, target)}</span>
          </span>
        )
      )}
    </li>
  );
}

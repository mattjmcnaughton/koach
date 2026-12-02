import { QUICK_ADD_SLOT } from "@/components/TellKoach";
import { FailureNote, primaryButton, secondaryButton } from "@/features/food/FoodDialog";
import { FoodQuickAdd } from "@/features/food/FoodQuickAdd";
import { type Units, todayIn } from "@/features/log/measurements";
import { useOffDay, useOffDays } from "@/features/off-days/offDays";
import { PlannedWorkoutSheet } from "@/features/programs/PlannedWorkoutSheet";
import { Answer } from "@/features/season/Answer";
import type { HabitNode, Target } from "@/features/season/format";
import { treeHabits } from "@/features/season/format";
import type { Goal } from "@/features/season/format";
import {
  type HabitProgress,
  compactProgress,
  progressSentence,
  progressTone,
} from "@/features/season/progress";
import { ghostButton } from "@/features/season/ui";
import { TrainingQuickAdd } from "@/features/training/TrainingQuickAdd";
import { activityLabel } from "@/features/training/training";
import { TodayForecast } from "@/features/weather/Weather";
import { PlanItemSheet, PlanRow, outcomeChoices } from "@/features/week/PlanRows";
import {
  type OutcomeKind,
  type PlanItem,
  isOpen,
  planTitle,
  plansByDate,
} from "@/features/week/plans";
import { finished } from "@/features/workout/LiveWorkoutScreen";
import { IN_PROGRESS } from "@/features/workout/live";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { FinishSheet } from "./FinishSheet";
import { OfferLine } from "./OfferLine";
import { type CardAction, PlanCard } from "./PlanCard";
import { QuickChips } from "./QuickChips";
import { RecordRunSheet } from "./RecordRunSheet";
import { TodayLog } from "./TodayLog";
import { useDayLog } from "./dayLog";
import type { PlanRecording } from "./planText";
import { dayLine, ringFill, ringHabits, ringValue, seasonWeek } from "./today";

// Today (UI-2), top to bottom: the day and the season's week, the forecast
// line (T78), up to four
// rings, today's plan items or an open day, the remaining habits, then today's
// log, with the Food and Training cards that record into it, and the quick-add
// chips in the dock. The screen makes a
// fixed set of reads whatever the day holds: the profile, the season tree and
// habit progress for today, today's entries and training sessions in one range
// read each, the usual meals, and the newest open offer for its line.
export function TodayScreen() {
  // Today is the profile's date, not the device's (constitution 6.1).
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const tree = useQuery({
    queryKey: ["season", "current", today],
    enabled: today !== null,
    queryFn: () => apiFetch("/api/seasons/current", { query: { on: today ?? "" } }),
  });
  const season = tree.data?.current?.season;
  // Progress fills in the rings and rows, under "entries" so a save refreshes it.
  const progress = useQuery({
    queryKey: ["entries", "progress", today],
    enabled: today !== null && !!tree.data?.current,
    queryFn: () => apiFetch("/api/progress", { query: { on: today ?? "" } }),
  });
  const byHabit = new Map(progress.data?.habits.map((h) => [h.habit_id, h]));
  const progressOf: ProgressOf = (id) => byHabit.get(id);
  const { rings, rest } = ringHabits(treeHabits(tree.data?.current?.goals ?? []));
  // The quick-add chips sit above the Tell Koach bar (UI-10): Today mounts
  // them into the dock's slot, so the shared dock knows nothing of Today.
  const [dock, setDock] = useState<Element | null>(null);
  useEffect(() => setDock(document.getElementById(QUICK_ADD_SLOT)), []);

  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-semibold">Today</h1>
        {today && (
          <p className="text-sm text-muted">
            {dayLine(today)}
            {season && (
              <>
                {" · "}
                <span className="font-semibold text-pine-strong">{season.name}</span>, week{" "}
                {seasonWeek(season.starts_on, today)}
              </>
            )}
          </p>
        )}
        {/* The day's forecast at the home city, or how to get one (T78). */}
        {today && profile.data && <TodayForecast today={today} zone={profile.data.time_zone} />}
      </header>
      {profile.data && today ? (
        <>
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
          <Rings rings={rings} progressOf={progressOf} />
          <Plans
            today={today}
            units={profile.data.units}
            goals={(tree.data?.current?.goals ?? []).map((g) => g.goal)}
          />
          <OfferLine />
          <HabitLines habits={rest} today={today} progressOf={progressOf} />
          <TodayLog date={today} units={profile.data.units} />
          <FoodQuickAdd date={today} units={profile.data.units} />
          <TrainingQuickAdd date={today} units={profile.data.units} />
          {dock &&
            createPortal(
              <QuickChips today={today} zone={profile.data.time_zone} units={profile.data.units} />,
              dock,
            )}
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
        className="mt-3 inline-flex min-h-11 items-center rounded-2xl bg-pine px-4 text-sm font-semibold text-white [@media(hover:hover)]:hover:bg-pine-strong"
      >
        Start a season
      </Link>
    </section>
  );
}

// Today's plan items (UI-2 item 3, UI-3, PLAN-4, PLAN-7), from today's log
// read, so they add no read of their own. Each item is its row, as on Week,
// with its pill; unrecorded, a full-width Done and Partly, Skipped and
// Something else beneath (planned rest: Done and Something else). Each opens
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
  const [changing, setChanging] = useState<PlanItem | null>(null);
  const [running, setRunning] = useState<PlanItem | null>(null);
  const [finishing, setFinishing] = useState<PlanRecording | null>(null);
  // A live workout just finished shows its toast here (T74).
  const [toast, setToast] = useState<string | null>(() => {
    const message = finished.message;
    finished.message = null;
    return message;
  });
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
  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 2600);
    return () => clearTimeout(t);
  }, [toast]);
  // Did it as planned: the plan's sets, recorded at once, then Finish to confirm (T73).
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
    else if (action === "change") setChanging(item);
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
        className="flex items-center justify-between gap-3 rounded-3xl bg-card p-4 shadow-soft"
      >
        <span>
          <span className="block text-xs text-muted">In progress</span>
          <span className="block font-display text-xl font-semibold">
            {inProgress.plan_item?.workout?.name ?? activityLabel(inProgress.session.activity_type)}
          </span>
        </span>
        <button
          type="button"
          onClick={() => navigate({ to: "/workout" })}
          className={`${primaryButton} shrink-0`}
        >
          ▶︎ Resume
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
        />
      )}
      {changing?.workout && (
        <PlannedWorkoutSheet
          item={changing}
          workout={changing.workout}
          onClose={() => setChanging(null)}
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
      {finishing && (
        <FinishSheet
          found={finishing}
          library={byId}
          goals={goals}
          units={units}
          onClose={() => setFinishing(null)}
          onSaved={(message) => {
            setFinishing(null);
            setToast(message);
          }}
        />
      )}
      <output
        aria-live="polite"
        className={`fixed top-3 left-1/2 z-50 -translate-x-1/2 rounded-2xl bg-ink px-4 py-2 text-sm font-semibold whitespace-nowrap text-white shadow-dock transition-[opacity,transform] duration-300 motion-reduce:transition-none ${toast ? "translate-y-0 opacity-100" : "pointer-events-none -translate-y-4 opacity-0"}`}
      >
        {toast}
      </output>
    </>
  );
  if (isOpen(plans) && !off) {
    return (
      <>
        {resume}
        <section aria-label="Today's plan" className="rounded-3xl bg-pine-soft p-4">
          <p className="font-display text-xl font-semibold text-pine-strong">An open day</p>
          <p className="text-sm text-pine-strong">
            Nothing planned. Move, rest, or see what happens.
          </p>
          <button
            type="button"
            disabled={offDay.set.isPending}
            onClick={() => offDay.set.mutate()}
            className={`${ghostButton} mt-1 -mb-2 -ml-3`}
          >
            Off day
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
          <p className="font-display text-xl font-semibold">Off day</p>
          <p className="text-sm text-muted">Set aside from the season.</p>
          <button
            type="button"
            disabled={offDay.clear.isPending}
            onClick={() => offDay.clear.mutate()}
            className={`${ghostButton} mt-1 -mb-2 -ml-3`}
          >
            Clear off day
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
            className="rounded-3xl bg-card p-2 shadow-soft"
          >
            <ul>
              <PlanRow
                item={item}
                today={today}
                sessions={log.data.sessions}
                onOpen={(plan) => setOpen({ item: plan })}
              />
            </ul>
            {!item.outcome && (
              <div className="space-y-2 px-2 pt-1 pb-2">
                <button
                  type="button"
                  onClick={() => setOpen({ item, start: "done" })}
                  className={`${primaryButton} min-h-12 w-full text-base`}
                >
                  Done
                </button>
                <div className="flex gap-2">
                  {outcomeChoices(item).map(([kind, label]) => (
                    <button
                      key={kind}
                      type="button"
                      onClick={() => setOpen({ item, start: kind })}
                      className={`${secondaryButton} min-w-0 flex-1 px-3`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            )}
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

type ProgressOf = (habitId: string) => HabitProgress | undefined;

// Up to four rings in the fixed order (UI-2 item 2).
function Rings({
  rings,
  progressOf,
}: {
  rings: (HabitNode & { label: string })[];
  progressOf: ProgressOf;
}) {
  if (rings.length === 0) return null;
  return (
    <ul
      aria-label="Today at a glance"
      className="grid grid-cols-4 rounded-3xl bg-card px-1.5 py-3 shadow-soft"
    >
      {rings.map((ring) => (
        <RingItem
          key={ring.habit.id}
          node={ring}
          label={ring.label}
          progress={progressOf(ring.habit.id)}
        />
      ))}
    </ul>
  );
}

// The remaining habits, one line each, with Yes and No for a check-in (UI-2 item 5).
function HabitLines({
  habits,
  today,
  progressOf,
}: {
  habits: HabitNode[];
  today: string;
  progressOf: ProgressOf;
}) {
  if (habits.length === 0) return null;
  return (
    <section aria-labelledby="habits-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="habits-title" className="font-display text-lg font-semibold">
        Habits
      </h2>
      <ul className="mt-1 divide-y divide-line">
        {habits.map((node) => (
          <HabitLine
            key={node.habit.id}
            node={node}
            today={today}
            progress={progressOf(node.habit.id)}
          />
        ))}
      </ul>
    </section>
  );
}

function RingItem({
  node,
  label,
  progress,
}: {
  node: HabitNode;
  label: string;
  progress: HabitProgress | undefined;
}) {
  const target: Target | null = progress ? progress.target : node.target;
  const reading = progress?.progress;
  const fill = reading ? ringFill(reading, target) : null;
  return (
    <li className="flex flex-col items-center gap-1.5">
      <span className="relative grid place-items-center" aria-hidden="true">
        <Ring fill={fill} over={reading?.state === "over"} />
        <span
          className={`absolute text-xs font-semibold tabular-nums ${
            reading ? progressTone(reading) : "text-faint"
          }`}
        >
          {reading ? ringValue(reading) : "—"}
        </span>
      </span>
      <span className="text-2xs font-semibold text-muted" aria-hidden="true">
        {label}
      </span>
      <span className="sr-only">
        {node.habit.title}: {reading ? progressSentence(node.habit, reading, target) : "Loading"}
      </span>
    </li>
  );
}

/** A 60-point ring: a dashed empty ring when nothing is recorded, honey when over. */
function Ring({ fill, over }: { fill: number | null; over: boolean }) {
  const r = 26;
  const length = 2 * Math.PI * r;
  return (
    <svg
      viewBox="0 0 60 60"
      aria-hidden="true"
      className="size-[3.75rem] -rotate-90"
      data-ring={fill === null ? "empty" : "filled"}
    >
      <circle
        cx="30"
        cy="30"
        r={r}
        fill="none"
        strokeWidth="5"
        className={fill === null ? "stroke-edge" : "stroke-cream-deep"}
        strokeDasharray={fill === null ? "3 5" : undefined}
      />
      {fill !== null && fill > 0 && (
        <circle
          cx="30"
          cy="30"
          r={r}
          fill="none"
          strokeWidth="5"
          strokeLinecap="round"
          className={`${over ? "stroke-honey" : "stroke-pine"} transition-[stroke-dashoffset] duration-500 motion-reduce:transition-none`}
          strokeDasharray={length}
          strokeDashoffset={length * (1 - fill)}
        />
      )}
    </svg>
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
        {habit.period === "week" && <span className="block text-xs text-muted">This week</span>}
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

import { useState } from "react";
import { useApp } from "./context";
import {
  type Entry,
  type EntryKind,
  type Exercise,
  AGENT_MODES,
  type Goal,
  type System,
  type Matcher,
  type OutcomeKind,
  type Work,
  MEASUREMENTS,
  type PlanItem,
  type Habit,
  RATINGS,
  type Season,
  activityLabel,
  addDays,
  appliesOn,
  dayMonth,
  daysBetween,
  entryTitle,
  fromISO,
  inOpenPause,
  isOffDay,
  openPause,
  pauseOn,
  restOn,
  shortDate,
  summarizeWork,
  uid,
  weekStart,
  weekdayName,
} from "./domain";
import {
  allHabits,
  estimateCalories,
  isIncomplete,
  latestWeight,
  locateHabit,
  recentRecord,
  recordLabel,
  periodDates,
  progress,
  TONE_TEXT,
  progressShort,
  progressText,
  progressTone,
  targetOn,
} from "./habits";
import { mealNutrition, portionsNutrition } from "./food";
import type { EntryInput } from "./state";
import { describeSets } from "./training";
import { latestOpenOffer, offDayChange, pauseChange, resumeChange } from "./offers";
import { CALORIE_AIMS, ErrorText, TargetsList, entryIcon, nutritionSummary } from "./sheets";
import { AnswerButton, Button, Card, Field, Icon, IconButton, KindBadge, OutcomePill, Pill, RecordLegend, RecordMarks, Ring, SectionTitle, SourceBadge, UnrecordedPill, WeekMarks, inputClass } from "./ui";
import { KEEP_WEEKS_SHOWN, goalKindLabel, goalStatus, goalStatusShort, goalStatusWhen, keepWeeks, keepWeeksLabel } from "./goals";

// ---- Shared pieces ----

const est = (e: Entry, field: string) => (e.estimates?.includes(field) ? "≈ " : "");

export function entryDetail(e: Entry): string {
  switch (e.kind) {
    case "training": {
      const parts = [activityLabel(e.activity)];
      if (e.durationMin !== undefined) parts.push(`${est(e, "durationMin")}${e.durationMin} min`);
      if (e.distanceMi !== undefined) parts.push(`${e.distanceMi} mi`);
      const sets = e.exercises.reduce((n, x) => n + x.sets.length, 0);
      if (sets) parts.push(`${sets} sets`);
      if (e.effort !== undefined) parts.push(`effort ${e.effort}/10`);
      return parts.join(" · ");
    }
    case "meal": {
      const n = mealNutrition(e);
      const parts = [];
      const plus = (k: "calories" | "protein") => (n.incomplete.includes(k) ? "+" : "");
      if (n.values.calories !== undefined) parts.push(`${n.estimated.includes("calories") ? "≈ " : ""}${n.values.calories}${plus("calories")} kcal`);
      if (n.values.protein !== undefined) parts.push(`${n.estimated.includes("protein") ? "≈ " : ""}${n.values.protein}${plus("protein")} g protein`);
      parts.push(e.portions.length ? `${e.portions.length} portion${e.portions.length === 1 ? "" : "s"}` : "totals only");
      return parts.join(" · ");
    }
    case "drink": {
      const parts = [];
      if (e.volumeMl !== undefined) parts.push(`${est(e, "volumeMl")}${e.volumeMl} ml`);
      if (e.calories !== undefined) parts.push(`${est(e, "calories")}${e.calories} kcal`);
      return parts.join(" · ") || "Amount not recorded";
    }
    case "measurement":
      return `${e.value.toLocaleString()} ${MEASUREMENTS[e.name].unit}`;
    case "reflection":
      return (
        RATINGS.filter((r) => e.ratings[r.id] !== undefined)
          .map((r) => `${r.label} ${e.ratings[r.id]}`)
          .join(" · ") || "Note only"
      );
  }
}

function EntryRow({ entry, showDate = false }: { entry: Entry; showDate?: boolean }) {
  const { open } = useApp();
  return (
    <li>
      <button
        type="button"
        onClick={() => open({ kind: "entry", date: entry.date, entryId: entry.id })}
        className="flex w-full items-start gap-3 rounded-2xl p-2 text-left hover:bg-cream"
      >
        <KindBadge icon={entryIcon(entry)} small />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm font-semibold">{entryTitle(entry)}</span>
            <SourceBadge source={entry.source} agent={entry.agent} />
          </span>
          <span className="block text-xs text-muted">{entryDetail(entry)}</span>
          {entry.note && <span className="mt-0.5 block text-xs text-muted italic">“{entry.note}”</span>}
        </span>
        <span className="shrink-0 text-xs text-faint tabular-nums">{showDate ? shortDate(entry.date) : (entry.time ?? "")}</span>
      </button>
    </li>
  );
}

function SeasonTag({ seasonId }: { seasonId: string }) {
  const { state } = useApp();
  if (seasonId === state.currentSeasonId) return null;
  return <Pill tone="sky">{state.seasons.find((s) => s.id === seasonId)?.name ?? "Other season"}</Pill>;
}

function planIcon(p: PlanItem) {
  return p.kind === "workout" ? (p.activity ?? "other") : p.kind;
}

/** Compact row for any plan item: tap to record, × to remove while unrecorded. */
function PlanRow({ plan }: { plan: PlanItem }) {
  const { state, today, dispatch, open } = useApp();
  const entry = state.entries.find((e) => e.id === plan.outcome?.entryId);
  const future = plan.date > today;
  // Future workouts open their plan for editing; anything else opens recording.
  const editable = future && plan.kind === "workout" && !plan.outcome;
  const program = state.programs.find((p) => p.id === plan.programId);
  const detail =
    plan.outcome?.kind === "replaced" && entry
      ? `Instead: ${entryTitle(entry)}`
      : plan.outcome?.kind === "skipped"
        ? (plan.outcome.reason ?? "No reason given")
        : plan.work
          ? summarizeWork(plan.work, state.exercises)
          : plan.kind === "rest"
            ? "Planned rest"
            : activityLabel(plan.activity ?? "other");
  return (
    <li className="flex items-center gap-1">
      <button
        type="button"
        disabled={future && !editable}
        onClick={() => open(editable ? { kind: "plannedWorkout", planId: plan.id } : { kind: "record", planId: plan.id })}
        aria-label={editable ? `Edit planned ${plan.title} on ${shortDate(plan.date)}` : future ? undefined : `Record ${plan.title}`}
        className="flex min-w-0 flex-1 items-center gap-3 rounded-2xl p-2 text-left enabled:hover:bg-cream disabled:cursor-default"
      >
        <KindBadge icon={planIcon(plan)} small />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm font-semibold">{plan.title}</span>
            <SeasonTag seasonId={plan.seasonId} />
          </span>
          {program && (
            <span className="block text-2xs font-semibold text-pine-strong">
              {program.name} · week {plan.programWeek}
            </span>
          )}
          <span className="line-clamp-2 text-xs text-muted">
            {entry && entry.date !== plan.date ? `Done ${shortDate(entry.date)} · ` : ""}
            {detail}
          </span>
        </span>
        {plan.outcome ? <OutcomePill kind={plan.outcome.kind} /> : <UnrecordedPill future={future} />}
      </button>
      {!plan.outcome && (
        <button
          type="button"
          className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-line hover:text-ink"
          aria-label={`Remove ${plan.title} from ${shortDate(plan.date)}`}
          onClick={() => dispatch({ type: "removePlan", id: plan.id })}
        >
          <Icon name="close" className="size-4" />
        </button>
      )}
    </li>
  );
}

// ---- Habits ----

function useHabitOpener() {
  const { state, open } = useApp();
  return (habitId: string) => {
    const found = locateHabit(state, habitId);
    if (found) open({ kind: "habit", systemId: found.system.id, habitId });
  };
}

/** One line per habit: its title, then its compact number, or Yes and No for a check-in. */
function HabitRow({ habit, date }: { habit: Habit; date: string }) {
  const { state, today, dispatch } = useApp();
  const openHabit = useHabitOpener();
  const pr = progress(state, habit, date);
  const { start, end } = periodDates(habit, date);
  const over = end < today;
  return (
    <li className="flex min-h-12 items-center gap-3">
      <button type="button" className="flex min-h-11 min-w-0 flex-1 items-center text-left text-sm hover:text-pine-strong" onClick={() => openHabit(habit.id)}>
        <span className="line-clamp-2">{habit.title}</span>
      </button>
      {pr.kind === "checkin" ? (
        <div className="flex shrink-0 gap-1.5" role="group" aria-label={habit.title}>
          {[true, false].map((answer) => (
            <AnswerButton
              key={String(answer)}
              pressed={pr.answer === answer}
              tone={answer ? "pine" : "ink"}
              onClick={() => dispatch({ type: "answerCheckIn", habitId: habit.id, periodStart: start, answer: pr.answer === answer ? undefined : answer, source: "you" })}
            >
              {answer ? "Yes" : "No"}
            </AnswerButton>
          ))}
        </div>
      ) : (
        <span className={`shrink-0 text-sm font-semibold ${TONE_TEXT[progressTone(pr, over)]}`}>
          <span aria-hidden="true">{progressShort(pr)}</span>
          <span className="sr-only">{progressText(pr, over)}</span>
        </span>
      )}
    </li>
  );
}

const STRIP: { label: string; test: (m: Matcher) => boolean }[] = [
  { label: "Steps", test: (m) => m.type === "measurement" && m.name === "steps" },
  { label: "Calories", test: (m) => m.type === "calories" },
  { label: "Protein", test: (m) => m.type === "protein" },
  { label: "Vegetables", test: (m) => m.type === "foodLabel" && m.label === "vegetable" },
];

/** Up to four of today's measured habits, in a fixed order: steps, calories, protein, vegetables. */
function stripHabits(habits: Habit[]): { habit: Habit; label: string }[] {
  const out: { habit: Habit; label: string }[] = [];
  for (const slot of STRIP) {
    const p = habits.find((x) => x.period === "day" && x.measure.kind !== "checkin" && slot.test(x.measure.matcher));
    if (p) out.push({ habit: p, label: slot.label });
  }
  return out;
}

function compactValue(pr: ReturnType<typeof progress>): string {
  if (pr.kind === "off") return "Off";
  if (pr.kind === "checkin" || pr.value === undefined) return "—";
  // A trailing "+" marks an incomplete total: the known sum, with a gap.
  const approx = pr.kind === "amount" && pr.estimated ? "≈" : "";
  const plus = isIncomplete(pr) ? "+" : "";
  const full = `${approx}${Math.round(pr.value).toLocaleString()}${plus}`;
  // Too long for the ring, such as "≈1,160+": thousands shorten to "≈1.2k+".
  return full.length > 6 && pr.value >= 1000 ? `${approx}${(pr.value / 1000).toFixed(1)}k${plus}` : full;
}

function StatusStrip({ habits }: { habits: { habit: Habit; label: string }[] }) {
  const { state, today } = useApp();
  const openHabit = useHabitOpener();
  if (habits.length === 0) return null;
  return (
    <ul className="grid grid-cols-4 rounded-3xl bg-card px-1.5 py-2 shadow-soft" aria-label="Today at a glance">
      {habits.map(({ habit, label }) => {
        const pr = progress(state, habit, today);
        const tone = progressTone(pr);
        const fill = pr.kind === "off" || pr.kind === "checkin" || pr.value === undefined ? null : pr.target ? pr.value / pr.target : 1;
        return (
          <li key={habit.id}>
            <button type="button" className="flex w-full flex-col items-center gap-1.5 rounded-2xl py-2 hover:bg-cream" onClick={() => openHabit(habit.id)}>
              <span className="relative grid place-items-center" aria-hidden="true">
                <Ring fill={fill} tone={tone === "honey" ? "honey" : "pine"} size={60} />
                <span className={`absolute text-xs font-semibold ${TONE_TEXT[tone]}`}>{compactValue(pr)}</span>
              </span>
              <span className="text-2xs font-medium text-muted" aria-hidden="true">
                {label}
              </span>
              <span className="sr-only">
                {habit.title}: {progressText(pr)}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

// ---- Off days ----

/** Making a day an off day: directly when nothing is planned, through a confirmation that lists the plans when some would go. */
function useOffDayToggle() {
  const { state, dispatch, open, toast } = useApp();
  return (date: string) => {
    if (state.offDays.includes(date)) return dispatch({ type: "setOffDay", date, off: false });
    const change = offDayChange(state, date);
    if (!change) {
      dispatch({ type: "setOffDay", date, off: true });
      return toast({ message: `${shortDate(date)} is an off day` });
    }
    open({ kind: "confirm", change });
  };
}

// ---- Pause ----

/** Starting a pause lists what it removes and applies on Confirm. Unpausing takes effect at once, then lists what it would put back. */
function usePause() {
  const { state, today, dispatch, open, toast } = useApp();
  return {
    start: (date: string) => open({ kind: "confirm", change: pauseChange(state, date) }),
    end: () => {
      // Worked out from the open pause, before it ends.
      const change = resumeChange(state, today);
      dispatch({ type: "endPause", date: today });
      // With plans to put back, the confirmation says it is unpaused; otherwise a toast does.
      if (change) open({ kind: "confirm", change });
      else toast({ message: `Unpaused: back from ${shortDate(today)}` });
    },
  };
}

function PauseControls() {
  const { state, today } = useApp();
  const { start, end } = usePause();
  const pause = openPause(state);
  const [picking, setPicking] = useState(false);
  const [from, setFrom] = useState(today);
  if (pause)
    return (
      <div className="mt-3 flex items-center justify-between gap-2 rounded-2xl bg-stone-soft px-3 py-2">
        <p className="text-sm font-semibold">
          {pause.start <= today ? "Paused since" : "Paused from"} {shortDate(pause.start)}
        </p>
        <Button className="min-h-11 shrink-0 px-3" onClick={end}>
          Unpause
        </Button>
      </div>
    );
  if (!picking)
    return (
      <Button variant="ghost" className="mt-1 -ml-3 min-h-11" onClick={() => setPicking(true)}>
        Pause the season
      </Button>
    );
  return (
    <div className="mt-3 space-y-2 rounded-2xl bg-cream p-3">
      <Field label="Pause from" hint="Every day from then on is an off day until you unpause.">
        <input type="date" className={inputClass} value={from} min={state.seasons.find((s) => s.id === state.currentSeasonId)?.start} onChange={(e) => setFrom(e.target.value)} />
      </Field>
      <div className="flex gap-2">
        <Button onClick={() => setPicking(false)}>Cancel</Button>
        <Button variant="primary" className="ml-auto" disabled={!from} onClick={() => start(from)}>
          Pause…
        </Button>
      </div>
    </div>
  );
}

// ---- Today ----

const OUTCOME_BUTTONS: { kind: OutcomeKind; label: string }[] = [
  { kind: "partial", label: "Partly" },
  { kind: "skipped", label: "Skipped" },
  { kind: "replaced", label: "Something else" },
];

/** Done is the one obvious action, in one tap; the quieter three open the record sheet with that outcome chosen. Planned rest offers Done or Something else. */
function OutcomeButtons({ plan, onRecorded }: { plan: PlanItem; onRecorded?: () => void }) {
  const { dispatch, open, toast } = useApp();
  const rest = plan.kind === "rest";
  const markDone = () => {
    if (rest) {
      dispatch({ type: "recordOutcome", planId: plan.id, kind: "done" });
      onRecorded?.();
      return toast({ message: "Rest day marked done" });
    }
    const entry: EntryInput = { date: plan.date, source: "you", kind: "training", name: plan.title, activity: plan.activity ?? "other", exercises: [] };
    dispatch({ type: "recordOutcome", planId: plan.id, kind: "done", entry });
    onRecorded?.();
    toast({ message: `${plan.title} marked done`, action: { label: "Add details", run: () => open({ kind: "record", planId: plan.id }) } });
  };
  const others = rest ? OUTCOME_BUTTONS.filter((o) => o.kind === "replaced") : OUTCOME_BUTTONS;
  return (
    <div className={`mt-4 flex gap-2 ${rest ? "" : "flex-col"}`} role="group" aria-label={`How did ${plan.title} go?`}>
      <Button variant="primary" className={rest ? "flex-1" : "min-h-12 text-base"} onClick={markDone}>
        <Icon name="check" className="size-4.5 shrink-0" /> Done
      </Button>
      <div className="flex gap-2">
        {others.map((o) => (
          <Button
            key={o.kind}
            className={`px-3 ${o.kind === "replaced" ? "flex-none" : "min-w-0 flex-1"} ${rest ? "bg-card/70" : ""}`}
            onClick={() => {
              onRecorded?.();
              open({ kind: "record", planId: plan.id, preset: o.kind });
            }}
          >
            {o.label}
          </Button>
        ))}
      </div>
    </div>
  );
}

/** About a minute per set plus its rest, rounded to five minutes. */
function estimateMinutes(work: Extract<Work, { kind: "strength" }>): number {
  const sec = work.exercises.flatMap((x) => x.sets).reduce((n, set) => n + 45 + (set.restSec ?? (set.type === "warmup" ? 60 : 90)), 0);
  return Math.max(5, Math.round(sec / 300) * 5);
}

function workoutSummary(plan: PlanItem, exercises: Exercise[]): string {
  const work = plan.work;
  if (!work) return activityLabel(plan.activity ?? "other");
  if (work.kind === "cardio") return summarizeWork(work, exercises);
  const first = work.exercises[0];
  const parts = [`${work.exercises.length} exercise${work.exercises.length === 1 ? "" : "s"}`, `~${estimateMinutes(work)} min`];
  if (first) {
    const ex = exercises.find((e) => e.id === first.exerciseId);
    const line = describeSets({ ...first, sets: first.sets.filter((s) => s.type === "working") }, ex, undefined)[0];
    if (line) parts.push(`${ex?.name ?? "Exercise"} ${line.split(" · ")[0].replace(" × ", "×").replace(/ lb$/, "")}`);
  }
  return parts.join(" · ");
}

/** Summary first; sets on tap, and shown once the workout has recorded sets. */
function WorkoutCard({ plan }: { plan: PlanItem }) {
  const { state, open } = useApp();
  const entry = state.entries.find((e) => e.id === plan.outcome?.entryId);
  const recordedSets = entry?.kind === "training" ? entry.exercises.reduce((n, x) => n + x.sets.length, 0) : 0;
  const [toggled, setToggled] = useState<boolean | null>(null);
  const expanded = toggled ?? recordedSets > 0;
  const program = state.programs.find((p) => p.id === plan.programId);
  const strength = plan.work?.kind === "strength" ? plan.work : undefined;
  return (
    <Card>
      <div className="flex items-start gap-3">
        <KindBadge icon={planIcon(plan)} />
        <button
          type="button"
          className="min-h-11 min-w-0 flex-1 text-left"
          aria-expanded={strength ? expanded : undefined}
          onClick={() => (strength ? setToggled(!expanded) : open({ kind: "plannedWorkout", planId: plan.id }))}
        >
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-display text-xl leading-tight font-semibold">{plan.title}</span>
            <SeasonTag seasonId={plan.seasonId} />
          </span>
          <span className="mt-0.5 block text-sm text-muted">{workoutSummary(plan, state.exercises)}</span>
          {program && (
            <span className="block text-xs text-faint">
              {program.name}, week {plan.programWeek}
            </span>
          )}
        </button>
        {strength && (
          <IconButton
            icon="down"
            label={expanded ? "Hide sets" : "Show sets"}
            className={`-mt-0.5 -mr-2 [&>svg]:transition-transform ${expanded ? "[&>svg]:rotate-180" : ""}`}
            onClick={() => setToggled(!expanded)}
          />
        )}
      </div>
      {expanded && strength && (
        <div className="mt-3 border-t border-line pt-3">
          <TargetsList work={strength} />
          {!plan.outcome && (
            <Button variant="ghost" className="mt-1 -ml-3 px-3" onClick={() => open({ kind: "plannedWorkout", planId: plan.id })}>
              <Icon name="edit" className="size-4" /> Edit plan
            </Button>
          )}
        </div>
      )}
      {plan.outcome ? <RecordedLine plan={plan} entry={entry} /> : <OutcomeButtons plan={plan} />}
    </Card>
  );
}

function RecordedLine({ plan, entry }: { plan: PlanItem; entry?: Entry }) {
  const { open } = useApp();
  if (!plan.outcome) return null;
  return (
    <button
      type="button"
      className={`mt-3 flex min-h-11 w-full items-center gap-2 rounded-2xl px-3 text-left ${plan.kind === "rest" ? "bg-card/70 hover:bg-card" : "bg-cream hover:bg-cream-deep"}`}
      onClick={() => open({ kind: "record", planId: plan.id })}
    >
      <OutcomePill kind={plan.outcome.kind} />
      <span className="min-w-0 flex-1 truncate text-xs text-muted">{entry ? (plan.outcome.kind === "replaced" ? `Instead: ${entryTitle(entry)}` : entryDetail(entry) || entryTitle(entry)) : (plan.outcome.reason ?? "")}</span>
      <Icon name="edit" className="size-4 shrink-0 text-muted" />
    </button>
  );
}

/** Planned rest: a positive state, with an outcome like any plan item. */
function RestCard({ plan }: { plan: PlanItem }) {
  const { state, dispatch } = useApp();
  const entry = state.entries.find((e) => e.id === plan.outcome?.entryId);
  return (
    <Card tone="sky">
      <div className="flex items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-2xl bg-card text-sky">
          <Icon name="rest" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-display text-xl leading-tight font-semibold text-sky">Rest day</p>
          <p className="text-sm text-sky">Recovery is part of the plan.</p>
        </div>
        {!plan.outcome && <IconButton icon="close" label="Remove the rest day" className="-mr-2 text-sky hover:bg-card" onClick={() => dispatch({ type: "removePlan", id: plan.id })} />}
      </div>
      {plan.outcome ? <RecordedLine plan={plan} entry={entry} /> : <OutcomeButtons plan={plan} />}
    </Card>
  );
}

export function TodayView() {
  const { state, today, dispatch, open, showConversation } = useApp();
  const season = state.seasons.find((s) => s.id === state.currentSeasonId);
  const habits = allHabits(state, state.currentSeasonId, today).map((p) => p.habit);
  const strip = stripHabits(habits);
  const rest = habits.filter((p) => !strip.some((s) => s.habit.id === p.id));
  const plans = state.plans.filter((p) => p.date === today);
  const workouts = plans.filter((p) => p.kind === "workout");
  const restPlan = restOn(plans, today);
  const pause = pauseOn(state, today);
  const offDay = isOffDay(state, today);
  const toggleOff = useOffDayToggle();
  const { end: unpause } = usePause();
  const waiting = latestOpenOffer(state);
  const entries = state.entries.filter((e) => e.date === today).sort((a, b) => (a.time ?? "99").localeCompare(b.time ?? "99"));
  const [showAllLog, setShowAllLog] = useState(false);

  return (
    <div className="space-y-4">
      <header className="pt-3 pb-1">
        <h1 className="font-display text-3xl font-semibold">{weekdayName(today)}</h1>
        {season ? (
          <p className="mt-1 text-sm text-muted">
            {dayMonth(today)} · <span className="font-semibold text-pine-strong">{season.name}</span>, week {Math.floor(daysBetween(season.start, today) / 7) + 1}
          </p>
        ) : (
          <>
            <p className="mt-1 text-sm text-muted">{dayMonth(today)}</p>
            <Button variant="primary" className="mt-3" onClick={() => open({ kind: "season" })}>
              Start a season
            </Button>
          </>
        )}
      </header>

      <StatusStrip habits={strip} />

      {pause && (
        <Card tone="stone">
          <p className="font-display text-xl font-semibold">Paused since {shortDate(pause.start)}</p>
          <Button className="mt-3" onClick={unpause}>
            Unpause
          </Button>
        </Card>
      )}
      {restPlan && <RestCard plan={restPlan} />}
      {offDay && !pause && (
        <Card tone="stone">
          <p className="font-display text-xl font-semibold">Off day</p>
          <p className="text-sm text-muted">Set aside from the season.</p>
          <Button variant="ghost" className="mt-1 -mb-2 -ml-3 px-3" onClick={() => toggleOff(today)}>
            Not an off day
          </Button>
        </Card>
      )}
      {workouts.map((p) => (
        <WorkoutCard key={p.id} plan={p} />
      ))}
      {plans.length === 0 && !offDay && (
        <Card tone="pine">
          <p className="font-display text-xl font-semibold text-pine-strong">An open day</p>
          <p className="text-sm text-pine-strong">Nothing planned. Move, rest, or see what happens.</p>
          <div className="mt-1 -mb-2 -ml-3 flex flex-wrap">
            <Button variant="ghost" className="px-3" onClick={() => open({ kind: "plan", date: today })}>
              <Icon name="plus" className="size-4" /> Plan something
            </Button>
            <Button variant="ghost" className="px-3" onClick={() => dispatch({ type: "toggleRest", date: today })}>
              <Icon name="rest" className="size-4" /> Rest day
            </Button>
            <Button variant="ghost" className="px-3" onClick={() => toggleOff(today)}>
              Off day
            </Button>
          </div>
        </Card>
      )}

      {waiting && (
        <button type="button" className="flex min-h-12 w-full items-center gap-2.5 rounded-2xl bg-plum-soft px-4 text-left text-sm font-semibold text-plum hover:bg-plum-soft/70" onClick={() => showConversation(waiting.turnId)}>
          <Icon name="spark" className="size-4.5" />
          <span className="flex-1">Koach has an offer</span>
          <Icon name="right" className="size-4" />
        </button>
      )}

      {rest.length > 0 && (
        <Card>
          <SectionTitle>Habits</SectionTitle>
          <ul className="divide-y divide-line">
            {rest.map((p) => (
              <HabitRow key={p.id} habit={p} date={today} />
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <SectionTitle action={<IconButton icon="plus" label="Add to today's log" className="-mr-2 text-pine-strong" onClick={() => open({ kind: "entry", date: today })} />}>Today's log</SectionTitle>
        {entries.length === 0 ? (
          <p className="pb-1 text-sm text-muted">Nothing recorded yet today.</p>
        ) : (
          <>
            <ul className="-mx-2">
              {(showAllLog ? entries : entries.slice(-5)).map((e) => (
                <EntryRow key={e.id} entry={e} />
              ))}
            </ul>
            {entries.length > 5 && (
              <Button variant="ghost" className="-mb-2 -ml-3 px-3" aria-expanded={showAllLog} onClick={() => setShowAllLog(!showAllLog)}>
                {showAllLog ? "Show the newest five" : `Show all ${entries.length}`}
              </Button>
            )}
          </>
        )}
      </Card>
    </div>
  );
}

// ---- Week ----

/** One day of the week: its date, its state, its plan items, and a single "+" for everything that can be added to it. */
function DayBlock({ date }: { date: string }) {
  const { state, today, dispatch, open } = useApp();
  const [adding, setAdding] = useState(false);
  const plans = state.plans.filter((p) => p.date === date);
  const rest = restOn(plans, date);
  const paused = pauseOn(state, date) !== undefined;
  // Nothing is planned from the start of the pause still open.
  const planBlocked = inOpenPause(state, date);
  const off = state.offDays.includes(date);
  // Rest never shares a date with a planned workout, and recorded rest stays.
  const canToggleRest = !paused && !rest?.outcome && !plans.some((p) => p.kind === "workout");
  const toggleOff = useOffDayToggle();
  const entries = state.entries.filter((e) => e.date === date);
  const unplannedTraining = entries.filter((e) => e.kind === "training" && !state.plans.some((p) => p.outcome?.entryId === e.id));
  const isToday = date === today;
  const d = fromISO(date);
  return (
    <li className={`px-4 py-1.5 ${isToday ? "bg-pine-soft/45" : ""}`}>
      <div className="flex min-h-11 items-center gap-2">
        <h3 className="flex w-14 shrink-0 items-baseline gap-1.5" aria-label={shortDate(date)}>
          <span className={`text-xs font-semibold ${isToday ? "text-pine-strong" : "text-muted"}`}>{d.toLocaleDateString(undefined, { weekday: "short" })}</span>
          <span className="font-display text-lg font-semibold">{d.getDate()}</span>
        </h3>
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
          {isToday && <span className="rounded-full bg-pine px-2.5 py-0.5 text-2xs font-semibold text-white">Today</span>}
          {paused && <Pill tone="stone">Paused</Pill>}
          {off && !paused && <Pill tone="stone">Off day</Pill>}
          {!off && !paused && plans.length === 0 && <span className="text-xs text-faint">Open</span>}
        </div>
        {date <= today && entries.length > 0 && <span className="text-xs text-muted">{entries.length} in log</span>}
        <IconButton
          icon="plus"
          label={`Add to ${shortDate(date)}`}
          aria-expanded={adding}
          className={`-mr-2 [&>svg]:transition-transform ${adding ? "bg-pine text-white hover:bg-pine-strong hover:text-white [&>svg]:rotate-45" : "text-pine-strong hover:bg-pine-soft"}`}
          onClick={() => setAdding(!adding)}
        />
      </div>
      {(plans.length > 0 || unplannedTraining.length > 0) && (
        <ul className="-mx-2 space-y-0.5 pb-1.5">
          {plans.map((p) => (
            <PlanRow key={p.id} plan={p} />
          ))}
          {unplannedTraining.map((e) => (
            <EntryRow key={e.id} entry={e} />
          ))}
        </ul>
      )}
      {adding && (
        <div className="-mx-1 mb-2 flex flex-wrap gap-2 border-t border-line pt-2">
          {planBlocked ? (
            <p className="flex min-h-11 items-center px-1 text-sm text-muted">Unpause to plan</p>
          ) : (
            !paused && (
              <Button className="px-3" onClick={() => open({ kind: "plan", date })}>
                Plan something
              </Button>
            )
          )}
          {canToggleRest && (
            <Button className="px-3" aria-pressed={rest !== undefined} onClick={() => dispatch({ type: "toggleRest", date })}>
              <Icon name="rest" className="size-4" /> {rest ? "Not a rest day" : "Rest day"}
            </Button>
          )}
          {!paused && (
            <Button className="px-3" aria-pressed={off} onClick={() => toggleOff(date)}>
              {off ? "Not an off day" : "Off day"}
            </Button>
          )}
          {date <= today && (
            <Button className="px-3" onClick={() => open({ kind: "entry", date })}>
              Log something
            </Button>
          )}
        </div>
      )}
    </li>
  );
}

const SETUP_LINKS = [
  ["workouts", "Workouts"],
  ["programs", "Programs"],
] as const;

export function WeekView({ focus }: { focus: string }) {
  const { state, today, open } = useApp();
  const [start, setStart] = useState(() => weekStart(focus));
  const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
  // Week habits that applied through this week; ended ones stay on the weeks before they ended.
  const weekly = allHabits(state, state.currentSeasonId, addDays(start, 6)).filter((p) => p.habit.period === "week");
  const isThisWeek = start === weekStart(today);
  const fmt = (iso: string) => fromISO(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const step = "border border-line-strong bg-card text-ink";
  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between gap-2 pt-3 pb-1">
        <div>
          <h1 className="font-display text-3xl font-semibold">{isThisWeek ? "This week" : "Week"}</h1>
          <p className="mt-1 text-sm text-muted">
            {fmt(start)} – {fmt(days[6])}
          </p>
        </div>
        <div className="flex gap-2">
          {!isThisWeek && <Button onClick={() => setStart(weekStart(today))}>Today</Button>}
          <IconButton icon="left" label="Previous week" className={step} onClick={() => setStart(addDays(start, -7))} />
          <IconButton icon="right" label="Next week" className={step} onClick={() => setStart(addDays(start, 7))} />
        </div>
      </header>
      {weekly.length > 0 && (
        <Card>
          <SectionTitle>{isThisWeek ? "This week's habits" : "Week habits"}</SectionTitle>
          <ul className="divide-y divide-line">
            {weekly.map(({ habit }) => (
              <HabitRow key={habit.id} habit={habit} date={start} />
            ))}
          </ul>
        </Card>
      )}
      <Card pad="none" className="overflow-hidden">
        <ul className="divide-y divide-line">
          {days.map((d) => (
            <DayBlock key={d} date={d} />
          ))}
        </ul>
      </Card>
      <Card pad="none" className="overflow-hidden">
        <ul className="divide-y divide-line" aria-label="Training setup">
          {SETUP_LINKS.map(([section, label]) => (
            <li key={section}>
              <button type="button" className="flex min-h-12 w-full items-center gap-3 px-4 text-left text-sm font-semibold hover:bg-cream" onClick={() => open({ kind: "library", section })}>
                <span className="flex-1">{label}</span>
                <Icon name="right" className="size-4 text-muted" />
              </button>
            </li>
          ))}
        </ul>
      </Card>
      <History before={start} />
    </div>
  );
}

// ---- History: the log before the week shown ----

type LogFilter = "all" | "plans" | EntryKind;

const LOG_FILTERS: { id: LogFilter; label: string }[] = [
  { id: "all", label: "Everything" },
  { id: "training", label: "Training" },
  { id: "meal", label: "Meals" },
  { id: "drink", label: "Drinks" },
  { id: "reflection", label: "Reflections" },
  { id: "measurement", label: "Measurements" },
  { id: "plans", label: "Plans" },
];

const HISTORY_PAGE = 7;

function History({ before }: { before: string }) {
  const { state, today } = useApp();
  const [filter, setFilter] = useState<LogFilter>("all");
  const [shown, setShown] = useState(HISTORY_PAGE);
  const plansShown = filter === "all" || filter === "plans";
  const entryShown = (e: Entry) => filter === "all" || filter === e.kind;
  const limit = before < today ? before : today;
  const dates = new Set<string>();
  if (plansShown) for (const p of state.plans) if (p.date < limit) dates.add(p.date);
  if (plansShown) for (const d of state.offDays) if (d < limit) dates.add(d);
  if (filter !== "plans") for (const e of state.entries) if (e.date < limit && entryShown(e)) dates.add(e.date);
  const sorted = [...dates].sort().reverse();

  return (
    <section className="space-y-3 pt-4" aria-labelledby="history-h">
      <h2 id="history-h" className="font-display text-xl font-semibold">
        Earlier
      </h2>
      <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="group" aria-label="Filter history">
        {LOG_FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            aria-pressed={filter === f.id}
            onClick={() => {
              setFilter(f.id);
              setShown(HISTORY_PAGE);
            }}
            className={`tap-44 min-h-9 shrink-0 rounded-full px-3 text-xs font-semibold ${filter === f.id ? "bg-ink text-cream" : "bg-card text-ink shadow-soft"}`}
          >
            {f.label}
          </button>
        ))}
      </div>
      {sorted.length === 0 && <p className="text-sm text-muted">Nothing earlier.</p>}
      {sorted.slice(0, shown).map((date) => {
        const plans = plansShown ? state.plans.filter((p) => p.date === date) : [];
        const entries = state.entries
          .filter((e) => e.date === date && entryShown(e) && !(plansShown && plans.some((p) => p.outcome?.entryId === e.id)))
          .sort((a, b) => (a.time ?? "99").localeCompare(b.time ?? "99"));
        return (
          <div key={date}>
            <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-muted">
              {shortDate(date)}
              {pauseOn(state, date) ? <Pill tone="stone">Paused</Pill> : state.offDays.includes(date) && <Pill tone="stone">Off day</Pill>}
            </h3>
            {(plans.length > 0 || entries.length > 0) && (
              <Card pad="sm">
                <ul>
                  {plans.map((p) => (
                    <PlanRow key={p.id} plan={p} />
                  ))}
                  {entries.map((e) => (
                    <EntryRow key={e.id} entry={e} showDate={false} />
                  ))}
                </ul>
              </Card>
            )}
          </div>
        );
      })}
      {sorted.length > shown && (
        <Button className="w-full" onClick={() => setShown(shown + HISTORY_PAGE)}>
          Show earlier
        </Button>
      )}
    </section>
  );
}

// ---- Season ----

function formatSpan(season: Season): string {
  const f = (iso: string) => fromISO(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  return season.end ? `${f(season.start)} – ${f(season.end)}` : `Since ${f(season.start)}, no end date`;
}

/**
 * A goal's status in the same compact style as a habit's progress. It is always
 * worked out, so there is nothing to press: a goal that reads goal values has
 * "Add value" beside it, which also lists the values recorded so far, and a
 * keep goal shows a mark for each week of its window.
 */
function GoalStatusRow({ goal }: { goal: Goal }) {
  const { state, today, open } = useApp();
  const status = goalStatus(state, goal, today);
  const when = goalStatusWhen(status);
  const takesValues = goal.reads.from === "goalValues";
  const weeks = keepWeeks(state, goal, today).slice(-KEEP_WEEKS_SHOWN);
  const text = (
    <span className="min-w-0 text-sm">
      <span className={`font-semibold ${TONE_TEXT[status.tone]}`}>{goalStatusShort(status)}</span>
      {when && <span className="text-xs text-muted"> {when}</span>}
    </span>
  );
  return (
    <div className="mt-1.5 mb-1">
      <div className="flex min-h-11 items-center gap-3">
        <p className="flex min-w-0 flex-1">{text}</p>
        {takesValues && (
          <Button className="shrink-0 px-3" aria-label={`Add value for ${goal.title}`} onClick={() => open({ kind: "goalValue", goalId: goal.id })}>
            <Icon name="plus" className="size-4" /> Add value
          </Button>
        )}
      </div>
      {weeks.length > 0 && (
        <p className="flex items-center gap-2 pb-1 text-xs text-muted">
          <WeekMarks marks={weeks} label={keepWeeksLabel(weeks)} />
          <span aria-hidden="true">{weeks.length === 1 ? "This week" : `${goal.endDate !== undefined && goal.endDate < today ? "Its last" : "Last"} ${weeks.length} weeks`}</span>
        </p>
      )}
    </div>
  );
}

/** A habit on Season: its title and cue, its compact progress, and its recent record, one quiet mark per period. */
function HabitLine({ system, habit }: { system: System; habit: Habit }) {
  const { state, today, open } = useApp();
  const pr = progress(state, habit, today);
  return (
    <li>
      <button
        type="button"
        className="grid min-h-11 w-full grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-1 px-3 py-2.5 text-left hover:bg-cream-deep/60"
        onClick={() => open({ kind: "habit", systemId: system.id, habitId: habit.id })}
      >
        <span className="text-sm">{habit.title}</span>
        <span className={`justify-self-end text-sm font-semibold ${TONE_TEXT[progressTone(pr)]}`}>
          <span aria-hidden="true">{progressShort(pr)}</span>
          <span className="sr-only">{progressText(pr)}</span>
        </span>
        <span className="text-xs text-muted">{habit.cue}</span>
        <span className="flex h-4.5 items-center justify-self-end">
          <RecordMarks marks={recentRecord(state, habit, today)} label={recordLabel(state, habit, today)} />
        </span>
      </button>
    </li>
  );
}

/** A system inside its goal: what it's called, when and where it runs, and the habits that run it. Tap the heading to edit. */
function SystemBlock({ goal, system }: { goal: Goal; system: System }) {
  const { today, open } = useApp();
  const habits = system.habits.filter((h) => appliesOn(h, today));
  const rule = "border-t border-line-strong/50";
  return (
    <li className="overflow-hidden rounded-2xl bg-cream">
      <button type="button" className="flex min-h-11 w-full items-start gap-2 px-3 pt-2.5 pb-2 text-left hover:bg-cream-deep/60" onClick={() => open({ kind: "system", goalId: goal.id, systemId: system.id })}>
        <span className="min-w-0 flex-1">
          <span className="sr-only">Edit system: </span>
          <span className="block text-sm font-semibold">{system.title}</span>
          {system.whenWhere && <span className="block text-xs text-muted">{system.whenWhere}</span>}
          {system.progression && <span className="mt-1 block text-xs text-muted">Progression: {system.progression}</span>}
        </span>
        <Icon name="edit" className="mt-1 size-4 shrink-0 text-faint" />
      </button>
      {habits.length > 0 ? (
        <ul className={`divide-y divide-line-strong/50 ${rule}`}>
          {habits.map((h) => (
            <HabitLine key={h.id} system={system} habit={h} />
          ))}
        </ul>
      ) : (
        <button type="button" className={`flex min-h-11 w-full items-center gap-1.5 px-3 text-left text-sm font-semibold text-pine-strong hover:bg-cream-deep/60 ${rule}`} onClick={() => open({ kind: "habit", systemId: system.id })}>
          <Icon name="plus" className="size-4" /> Add its first habit
        </button>
      )}
    </li>
  );
}

/** A goal: its kind and end date, the result it states, who the person is becoming, how it stands, then its systems and their habits. */
function GoalCard({ seasonId, goal }: { seasonId: string; goal: Goal }) {
  const { today, open } = useApp();
  const systems = goal.systems.filter((s) => appliesOn(s, today));
  return (
    <Card>
      <div className="flex items-start gap-1">
        <div className="min-w-0 flex-1">
          <p className="text-xs text-muted">{goalKindLabel(goal)}</p>
          <h3 className="mt-0.5 font-display text-xl font-semibold">{goal.title}</h3>
          {goal.identity && (
            <p className="font-display text-base font-normal text-muted italic">
              <span className="sr-only">Identity: </span>
              {goal.identity}
            </p>
          )}
        </div>
        <IconButton icon="edit" label={`Edit goal ${goal.title}`} className="-mt-2 -mr-2" onClick={() => open({ kind: "goal", seasonId, goalId: goal.id })} />
      </div>
      <GoalStatusRow goal={goal} />
      <ul className="mt-1 space-y-2">
        {systems.map((sys) => (
          <SystemBlock key={sys.id} goal={goal} system={sys} />
        ))}
      </ul>
      <div className="mt-1.5 -mb-2 -ml-3 flex flex-wrap">
        {systems.some((sys) => sys.habits.some((h) => appliesOn(h, today))) && (
          <Button variant="ghost" className="px-3" onClick={() => open({ kind: "habit", systemId: systems[0].id })}>
            <Icon name="plus" className="size-4" /> Add habit
          </Button>
        )}
        <Button variant="ghost" className="px-3" onClick={() => open({ kind: "system", goalId: goal.id })}>
          <Icon name="plus" className="size-4" /> Add system
        </Button>
      </div>
    </Card>
  );
}

export function SeasonView() {
  const { state, today, dispatch, open } = useApp();
  const current = state.seasons.find((s) => s.id === state.currentSeasonId);
  const others = state.seasons.filter((s) => s.id !== state.currentSeasonId).reverse();
  const goals = current?.goals.filter((g) => appliesOn(g, today)) ?? [];
  const hasHabits = goals.some((g) => g.systems.some((sys) => sys.habits.some((h) => appliesOn(h, today))));
  return (
    <div className="space-y-4">
      <header className="pt-3 pb-1">
        <h1 className="font-display text-3xl font-semibold">Season</h1>
      </header>
      {current ? (
        <>
          <Card>
            <div className="flex items-start gap-1">
              <div className="min-w-0 flex-1">
                <h2 className="font-display text-2xl font-semibold">{current.name}</h2>
                <p className="mt-0.5 text-sm text-muted">
                  Week {Math.floor(daysBetween(current.start, today) / 7) + 1} · {formatSpan(current)}
                </p>
              </div>
              <IconButton icon="edit" label="Edit season" className="-mt-2 -mr-2" onClick={() => open({ kind: "season", seasonId: current.id })} />
            </div>
            <PauseControls />
          </Card>
          {goals.map((g) => (
            <GoalCard key={g.id} seasonId={current.id} goal={g} />
          ))}
          {goals.length === 0 && (
            <Card tone="pine">
              <p className="font-display text-xl font-semibold text-pine-strong">No goals yet</p>
              <p className="text-sm text-pine-strong">A goal is a number to reach or keep, with a system for getting there.</p>
            </Card>
          )}
          {hasHabits && <RecordLegend weeks={goals.some((g) => g.kind === "keep")} />}
          <Button className="w-full" onClick={() => open({ kind: "goal", seasonId: current.id })}>
            <Icon name="plus" className="size-4" /> Add goal
          </Button>
        </>
      ) : (
        <Card tone="pine">
          <p className="font-display text-xl font-semibold text-pine-strong">No current season</p>
          <p className="text-sm text-pine-strong">A season is a phase of life with a few goals of its own.</p>
        </Card>
      )}
      <section className="space-y-2 pt-3">
        <SectionTitle
          action={
            <Button variant={current ? "ghost" : "primary"} className={current ? "-mr-3 px-3" : ""} onClick={() => open({ kind: "season" })}>
              Start a new season
            </Button>
          }
        >
          Other seasons
        </SectionTitle>
        {others.length === 0 && <p className="px-1 text-sm text-muted">None yet.</p>}
        {others.map((s) => (
          <Card key={s.id}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="font-semibold">{s.name}</p>
                <p className="text-xs text-muted">{formatSpan(s)}</p>
                <p className="mt-1 text-sm text-muted">{s.goals.map((g) => g.title).join(", ") || "No goals"}</p>
              </div>
              <Button className="shrink-0 px-3" onClick={() => dispatch({ type: "setCurrentSeason", id: s.id })}>
                Make current
              </Button>
            </div>
          </Card>
        ))}
      </section>
    </div>
  );
}

// ---- You: profile, weight and calorie math ----

export function YouView() {
  const { state, today, dispatch, open, toast, failNext, setFailNext } = useApp();
  const [confirmReset, setConfirmReset] = useState(false);
  const p = state.profile;
  const calc = estimateCalories(p, state, today);
  const weight = latestWeight(state);
  const weights = state.entries
    .filter((e): e is Extract<Entry, { kind: "measurement" }> => e.kind === "measurement" && e.name === "weight")
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 5);
  const calorieHabit = allHabits(state, state.currentSeasonId, today).find(
    (x) => x.habit.measure.kind === "amount" && x.habit.measure.matcher.type === "calories",
  )?.habit;
  const currentTarget = calorieHabit ? targetOn(calorieHabit, today) : undefined;
  const aim = CALORIE_AIMS.find((a) => a.value === p.calorieAdjustment)?.label ?? `${p.calorieAdjustment} kcal`;
  const level = calc?.factorLabel ?? p.activityLevel;

  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-semibold">You</h1>
      </header>
      <Card>
        <SectionTitle action={<Button variant="ghost" className="-mr-3 px-3" onClick={() => open({ kind: "profile" })}>
            <Icon name="edit" className="size-4" /> Edit
          </Button>}>Profile</SectionTitle>
        <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
          <dt className="text-muted">Age</dt>
          <dd>{calc?.age ?? Math.floor(daysBetween(p.birthDate, today) / 365.25)}</dd>
          <dt className="text-muted">Sex</dt>
          <dd className="capitalize">{p.sex}</dd>
          <dt className="text-muted">Height</dt>
          <dd>
            {Math.floor(p.heightIn / 12)}′ {p.heightIn % 12}″
          </dd>
          <dt className="text-muted">Activity level</dt>
          <dd>{level}</dd>
          <dt className="text-muted">Calorie aim</dt>
          <dd>{aim}</dd>
        </dl>
      </Card>

      <Card>
        <SectionTitle action={<Button variant="ghost" className="-mr-3 px-3" onClick={() => open({ kind: "entry", date: today, entryKind: "measurement" })}>
            <Icon name="plus" className="size-4" /> Weigh in
          </Button>}>Body weight</SectionTitle>
        {weight ? (
          <>
            <p className="mt-2 font-display text-3xl font-semibold tabular-nums">
              {weight.value} <span className="text-base font-normal text-muted">lb</span>
            </p>
            <ul className="mt-2 space-y-1 text-sm">
              {weights.map((w) => (
                <li key={w.id} className="flex justify-between text-muted">
                  <span>{shortDate(w.date)}</span>
                  <span className="tabular-nums">{w.value} lb</span>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="mt-2 text-sm text-muted">No weight recorded yet.</p>
        )}
      </Card>

      <Card>
        <SectionTitle>Suggested calorie target</SectionTitle>
        {calc ? (
          <>
            <p className="mt-1 font-display text-3xl font-semibold tabular-nums">
              {calc.suggested.toLocaleString()} <span className="text-base font-normal text-muted">kcal a day</span>
            </p>
            <ol className="mt-3 space-y-1.5 rounded-2xl bg-cream p-3 text-sm">
              <li className="flex justify-between gap-2">
                <span className="text-muted">
                  Resting energy (Mifflin–St Jeor; {calc.weightLb} lb on {shortDate(calc.weightDate)}, age {calc.age})
                </span>
                <span className="tabular-nums">{calc.bmr.toLocaleString()}</span>
              </li>
              <li className="flex justify-between gap-2">
                <span className="text-muted">
                  × {calc.factor} for “{calc.factorLabel.toLowerCase()}”
                </span>
                <span className="tabular-nums">{calc.maintenance.toLocaleString()}</span>
              </li>
              <li className="flex justify-between gap-2">
                <span className="text-muted">Calorie aim</span>
                <span className="tabular-nums">
                  {calc.adjustment > 0 ? "+" : calc.adjustment < 0 ? "−" : ""}
                  {Math.abs(calc.adjustment)}
                </span>
              </li>
              <li className="flex justify-between gap-2 border-t border-line pt-1.5 font-semibold">
                <span>Rounded to the nearest 50</span>
                <span className="tabular-nums">{calc.suggested.toLocaleString()}</span>
              </li>
            </ol>
            {calorieHabit ? (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm">
                  “{calorieHabit.title}” target: <span className="font-semibold tabular-nums">{currentTarget?.toLocaleString() ?? "none"}</span>
                </p>
                {currentTarget !== calc.suggested && (
                  <Button
                    variant="primary"
                    onClick={() => {
                      dispatch({ type: "setHabitTarget", habitId: calorieHabit.id, value: calc.suggested, from: today });
                      toast({ message: `Target set to ${calc.suggested.toLocaleString()} kcal from today` });
                    }}
                  >
                    Use {calc.suggested.toLocaleString()} from today
                  </Button>
                )}
              </div>
            ) : (
              <p className="mt-3 text-sm text-muted">Add a calorie habit to a goal to use this.</p>
            )}
            <p className="mt-2 text-xs text-muted">Your target changes only when you choose.</p>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted">Record your body weight to get a suggestion.</p>
        )}
      </Card>

      <Card>
        <SectionTitle action={<Button variant="ghost" className="-mr-2 min-h-11 px-3" aria-label="Add a progression rule" onClick={() => open({ kind: "progressionRule" })}>
            <Icon name="plus" className="size-4" />
          </Button>}>Progression rules</SectionTitle>
        {state.progressionRules.length === 0 ? (
          <p className="mt-1 text-sm text-muted">None yet.</p>
        ) : (
          <ul className="mt-1 space-y-1">
            {state.progressionRules.map((r) => (
              <li key={r.activity}>
                <button type="button" className="flex w-full items-start gap-3 rounded-2xl p-2 text-left hover:bg-cream" onClick={() => open({ kind: "progressionRule", activity: r.activity })}>
                  <KindBadge icon={r.activity} small />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold">{activityLabel(r.activity)}</span>
                    <span className="block text-xs text-muted">{r.text}</span>
                  </span>
                  <Icon name="edit" className="size-4 shrink-0 text-muted" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <SectionTitle>Usual meals</SectionTitle>
        {state.usualMeals.length === 0 ? (
          <p className="mt-2 text-sm text-muted">None yet. Tick “Remember as a usual meal” when you log one.</p>
        ) : (
          <ul className="mt-2 space-y-1">
            {state.usualMeals.map((m) => {
              const n = portionsNutrition(m.portions);
              return (
                <li key={m.id}>
                  <button type="button" className="flex w-full items-center gap-3 rounded-2xl p-2 text-left hover:bg-cream" onClick={() => open({ kind: "usualMeal", usualMealId: m.id })}>
                    <KindBadge icon="meal" small />
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-semibold">{m.name}</span>
                      <span className="block truncate text-xs text-muted">
                        {m.portions.map((p) => p.food).join(", ")} · {nutritionSummary({ calories: n.values.calories }, n.estimated)}
                      </span>
                      <span className="block truncate text-xs text-faint">Recognized from “{m.aliases.join("”, “")}”</span>
                    </span>
                    <Icon name="edit" className="size-4 text-muted" />
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      <Card>
        <SectionTitle>Agent mode</SectionTitle>
        <fieldset>
          <legend className="sr-only">How far agents may write</legend>
          <ul className="-mx-2">
            {AGENT_MODES.map((m) => (
              <li key={m.id}>
                <label className="flex min-h-11 cursor-pointer items-start gap-3 rounded-2xl p-2 hover:bg-cream">
                  <input type="radio" name="agent-mode" className="mt-1 size-4.5 shrink-0 accent-pine" checked={state.agentMode === m.id} onChange={() => dispatch({ type: "setAgentMode", mode: m.id })} />
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold">{m.label}</span>
                    <span className="block text-xs text-muted">{m.line}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
        <p className="mt-1 text-xs text-muted">Applies to Koach and to external agents. No agent can change it.</p>
      </Card>

      <ExternalAgents />

      <section className="rounded-3xl border border-dashed border-line-strong p-4 text-sm text-muted">
        <p className="font-semibold text-ink">About this prototype</p>
        <p className="mt-1">
          Sample data only. The built-in agent, external agents, API keys, the weather and meal photos are simulated, and everything lives in this page's memory: reloading starts fresh and nothing is sent anywhere.
        </p>
        <Button
          variant="danger"
          className="mt-2 -ml-3"
          onClick={() => {
            if (!confirmReset) return setConfirmReset(true);
            dispatch({ type: "reset" });
            setConfirmReset(false);
          }}
        >
          {confirmReset ? "Yes, reset sample data" : "Reset sample data"}
        </Button>
        <Button className="mt-2 w-full whitespace-normal!" aria-pressed={failNext} onClick={() => setFailNext(!failNext)}>
          {failNext ? "The next request to Koach will fail" : "Make the next request to Koach fail"}
        </Button>
      </section>
    </div>
  );
}

// ---- External agents: API keys ----

/** A made-up secret for the prototype. A real one comes from the server and is stored only as a hash. */
function newSecret(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(24));
  return `koach_sk_${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

/** An external agent, such as Claude, reaches Koach's API and MCP server with an API key. The key is shown once. */
function ExternalAgents() {
  const { state, today, dispatch, toast } = useApp();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ name: string; secret: string } | null>(null);
  const [revoking, setRevoking] = useState<string | null>(null);
  const create = () => {
    if (!name.trim()) return setError("Name the key after the agent that will use it, like “Claude”.");
    const secret = newSecret();
    dispatch({ type: "createApiKey", id: uid("key"), name: name.trim(), created: today });
    setCreated({ name: name.trim(), secret });
    setNaming(false);
    setName("");
    setError(null);
  };
  return (
    <Card>
      <SectionTitle>External agents</SectionTitle>
      <p className="mt-1 text-sm text-muted">An agent in another app, such as Claude, connects to Koach with an API key.</p>
      <p className="mt-2 rounded-xl bg-honey-soft px-3 py-2 text-xs text-honey">Everything an external agent reads goes to that agent's provider.</p>
      <h3 className="mt-3 text-sm font-semibold">API keys</h3>
      {state.apiKeys.length === 0 ? (
        <p className="mt-1 text-sm text-muted">No API keys. No external agent can reach Koach.</p>
      ) : (
        <ul className="mt-1 divide-y divide-line">
          {state.apiKeys.map((k) => (
            <li key={k.id} className="flex min-h-11 items-center gap-3 py-1.5">
              <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-ink text-xs font-semibold text-cream" aria-hidden="true">
                {k.name.charAt(0).toUpperCase()}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold">{k.name}</span>
                <span className="block text-xs text-muted">Created {shortDate(k.created)}</span>
              </span>
              <Button
                variant="danger"
                className="min-h-11 shrink-0 px-3"
                onClick={() => {
                  if (revoking !== k.id) return setRevoking(k.id);
                  dispatch({ type: "revokeApiKey", id: k.id });
                  setRevoking(null);
                  toast({ message: `Revoked “${k.name}”. That agent can no longer reach Koach.` });
                }}
              >
                {revoking === k.id ? "Yes, revoke" : "Revoke"}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {created && (
        <div className="mt-3 space-y-2 rounded-2xl bg-cream p-3" role="status">
          <p className="text-sm font-semibold">API key for {created.name}</p>
          <p className="rounded-xl border border-line-strong bg-card px-3 py-2 font-mono text-xs break-all select-all">{created.secret}</p>
          <p className="text-xs text-muted">Copy it now: it won't be shown again.</p>
          <div className="flex gap-2">
            <Button
              onClick={() => {
                navigator.clipboard?.writeText(created.secret).catch(() => undefined);
                toast({ message: "API key copied" });
              }}
            >
              Copy
            </Button>
            <Button variant="primary" className="ml-auto" onClick={() => setCreated(null)}>
              Done
            </Button>
          </div>
        </div>
      )}
      {naming ? (
        <div className="mt-3 space-y-2 rounded-2xl bg-cream p-3">
          <Field label="Name" hint="Which agent will use it. You'll see this name on everything it records.">
            <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="Claude" />
          </Field>
          <ErrorText error={error} />
          <div className="flex gap-2">
            <Button onClick={() => setNaming(false)}>Cancel</Button>
            <Button variant="primary" className="ml-auto" onClick={create}>
              Create key
            </Button>
          </div>
        </div>
      ) : (
        !created && (
          <Button className="mt-2 w-full" onClick={() => setNaming(true)}>
            <Icon name="plus" className="size-4" /> Create API key
          </Button>
        )
      )}
    </Card>
  );
}

import { useState } from "react";
import { useApp } from "./context";
import {
  type Entry,
  type EntryKind,
  type Exercise,
  type Matcher,
  type OutcomeKind,
  type Work,
  MEASUREMENTS,
  type PlanItem,
  type Practice,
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
  weekStart,
  weekdayName,
} from "./domain";
import {
  allPractices,
  estimateCalories,
  latestWeight,
  matcherLabel,
  periodDates,
  progress,
  TONE_TEXT,
  progressShort,
  progressText,
  progressTone,
  targetChangeOn,
  targetOn,
  targetPhrase,
  unitFor,
} from "./practices";
import { mealNutrition, portionsNutrition } from "./food";
import { GhostRow, ProposalCard } from "./plans";
import type { EntryInput } from "./state";
import { describeSets } from "./training";
import { draftOffDay, draftPause, draftResume, ghostsOn } from "./proposals";
import { CALORIE_AIMS, TargetsList, entryIcon, nutritionSummary } from "./sheets";
import { Button, Card, Field, Icon, KindBadge, OutcomePill, Pill, Ring, SourceBadge, UnrecordedPill, inputClass } from "./ui";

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
      if (n.values.calories !== undefined) parts.push(`${n.estimated.includes("calories") ? "≈ " : ""}${n.values.calories} kcal`);
      if (n.values.protein !== undefined) parts.push(`${n.estimated.includes("protein") ? "≈ " : ""}${n.values.protein} g protein`);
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
    case "moment":
      return [e.tags.map((t) => `#${t}`).join(" "), e.durationMin !== undefined ? `${e.durationMin} min` : ""].filter(Boolean).join(" · ") || "Moment";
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
          : plan.kind === "meal"
            ? "Planned meal"
            : plan.kind === "rest"
              ? "Planned rest"
              : plan.tags?.length
              ? plan.tags.map((t) => `#${t}`).join(" ")
              : "Planned moment";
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
            <span className="block text-[11px] font-semibold text-pine-strong">
              {program.name} · week {plan.programWeek}
            </span>
          )}
          <span className="block truncate text-xs text-muted">
            {entry && entry.date !== plan.date ? `Done ${shortDate(entry.date)} · ` : ""}
            {detail}
          </span>
        </span>
        {plan.outcome ? <OutcomePill kind={plan.outcome.kind} /> : <UnrecordedPill future={future} />}
      </button>
      {!plan.outcome && (
        <button
          type="button"
          className="grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-line hover:text-ink"
          aria-label={`Remove ${plan.title} from ${shortDate(plan.date)}`}
          onClick={() => dispatch({ type: "removePlan", id: plan.id })}
        >
          <Icon name="close" className="size-4" />
        </button>
      )}
    </li>
  );
}

// ---- Practices ----

function usePracticeOpener() {
  const { state, open } = useApp();
  return (practiceId: string) => {
    for (const season of state.seasons)
      for (const goal of season.goals)
        if (goal.practices.some((p) => p.id === practiceId)) return open({ kind: "practice", seasonId: season.id, goalId: goal.id, practiceId });
  };
}

/** One line per practice; a note only when it matters (going over a limit). */
function PracticeRow({ practice, date }: { practice: Practice; date: string }) {
  const { state, today, dispatch } = useApp();
  const openPractice = usePracticeOpener();
  const pr = progress(state, practice, date);
  const { start, end } = periodDates(practice, date);
  const over = end < today;
  return (
    <li className="flex min-h-11 items-center gap-3 py-1">
      <button type="button" className="min-w-0 flex-1 truncate text-left text-sm font-medium hover:text-pine-strong" onClick={() => openPractice(practice.id)}>
        {practice.title}
      </button>
      {pr.kind === "checkin" ? (
        <div className="flex shrink-0 gap-1" role="group" aria-label={practice.title}>
          {[true, false].map((answer) => (
            <button
              key={String(answer)}
              type="button"
              aria-pressed={pr.answer === answer}
              onClick={() =>
                dispatch({ type: "answerCheckIn", practiceId: practice.id, periodStart: start, answer: pr.answer === answer ? undefined : answer, source: "you" })
              }
              className={`min-h-8 rounded-lg px-2.5 text-xs font-semibold ${
                pr.answer === answer ? (answer ? "bg-pine text-white" : "bg-ink text-cream") : "border border-line-strong bg-card text-muted hover:bg-cream"
              }`}
            >
              {answer ? "Yes" : "No"}
            </button>
          ))}
        </div>
      ) : (
        <span className={`shrink-0 text-sm font-semibold tabular-nums ${TONE_TEXT[progressTone(pr, over)]}`} aria-label={progressText(pr, over)}>
          {progressShort(pr)}
        </span>
      )}
    </li>
  );
}

const STRIP: { label: string; test: (m: Matcher) => boolean }[] = [
  { label: "Steps", test: (m) => m.type === "measurement" && m.name === "steps" },
  { label: "Calories", test: (m) => m.type === "calories" },
  { label: "Vegetables", test: (m) => m.type === "foodLabel" && m.label === "vegetable" },
  { label: "Water", test: (m) => m.type === "water" },
];

/** Up to four of today's measured practices, chosen in a fixed order. */
function stripPractices(practices: Practice[]): { practice: Practice; label: string }[] {
  const out: { practice: Practice; label: string }[] = [];
  for (const slot of STRIP) {
    const p = practices.find((x) => x.period === "day" && x.measure.kind !== "checkin" && slot.test(x.measure.matcher));
    if (p) out.push({ practice: p, label: slot.label });
  }
  return out;
}

function compactValue(pr: ReturnType<typeof progress>): string {
  if (pr.kind === "off") return "Off";
  if (pr.kind === "checkin" || pr.value === undefined) return "—";
  const v = pr.unit === "L" ? Math.round(pr.value * 10) / 10 : Math.round(pr.value);
  return `${pr.kind === "amount" && pr.estimated ? "≈" : ""}${v.toLocaleString()}${pr.unit === "L" ? " L" : ""}`;
}

function StatusStrip({ practices }: { practices: { practice: Practice; label: string }[] }) {
  const { state, today } = useApp();
  const openPractice = usePracticeOpener();
  if (practices.length === 0) return null;
  return (
    <ul className="grid grid-cols-4 gap-1 rounded-3xl bg-card px-2 py-3 shadow-soft" aria-label="Today at a glance">
      {practices.map(({ practice, label }) => {
        const pr = progress(state, practice, today);
        const tone = progressTone(pr);
        const fill = pr.kind === "off" || pr.kind === "checkin" || pr.value === undefined ? null : pr.target ? pr.value / pr.target : 1;
        return (
          <li key={practice.id}>
            <button
              type="button"
              className="flex w-full flex-col items-center gap-1 rounded-2xl py-1 hover:bg-cream"
              aria-label={`${practice.title}: ${progressText(pr)}`}
              onClick={() => openPractice(practice.id)}
            >
              <span className="relative grid place-items-center">
                <Ring fill={fill} tone={tone === "honey" ? "honey" : "pine"} size={48} />
                <span className={`absolute text-[11px] font-semibold tabular-nums ${TONE_TEXT[tone]}`}>{compactValue(pr)}</span>
              </span>
              <span className="text-[11px] font-medium text-muted">{label}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

// ---- Off days ----

/** Making a day an off day: directly when nothing is planned, through a proposal when plans would go. */
function useOffDayToggle() {
  const { state, dispatch, open, toast } = useApp();
  return (date: string) => {
    if (state.offDays.includes(date)) return dispatch({ type: "setOffDay", date, off: false });
    const proposal = draftOffDay(state, date);
    if (!proposal) {
      dispatch({ type: "setOffDay", date, off: true });
      return toast({ message: `${shortDate(date)} is an off day`, action: { label: "Undo", run: () => dispatch({ type: "setOffDay", date, off: false }) } });
    }
    dispatch({ type: "addProposal", proposal });
    open({ kind: "proposal", proposalId: proposal.id });
  };
}

// ---- Pause ----

/** Pausing goes through a proposal the person applies. Unpausing takes effect at once, then offers the removed plans back. */
function usePause() {
  const { state, today, dispatch, open, toast } = useApp();
  return {
    start: (date: string) => {
      // A new start date replaces an earlier preview.
      const earlier = state.proposals.find((p) => p.status === "open" && p.edits.some((e) => e.op === "pause"));
      if (earlier) dispatch({ type: "dismissProposal", id: earlier.id });
      const proposal = draftPause(state, date);
      dispatch({ type: "addProposal", proposal });
      open({ kind: "proposal", proposalId: proposal.id });
    },
    end: () => {
      // Drafted from the open pause, before it ends.
      const proposal = draftResume(state, today);
      dispatch({ type: "endPause", date: today });
      toast({ message: `Unpaused: back from ${shortDate(today)}` });
      if (!proposal) return;
      dispatch({ type: "addProposal", proposal });
      open({ kind: "proposal", proposalId: proposal.id });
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
        <Button className="min-h-9 shrink-0 px-3" onClick={end}>
          Unpause
        </Button>
      </div>
    );
  if (!picking)
    return (
      <Button variant="ghost" className="mt-1 -ml-3 min-h-9" onClick={() => setPicking(true)}>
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
          Preview the pause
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

/** Planned rest: done, or something else (such as training) happened instead. */
const REST_BUTTONS: { kind: OutcomeKind; label: string }[] = [{ kind: "replaced", label: "Something else" }];

/** Done in one tap; the others open the record sheet with that outcome chosen. */
function OutcomeButtons({ plan, onRecorded }: { plan: PlanItem; onRecorded?: () => void }) {
  const { dispatch, open, toast } = useApp();
  const rest = plan.kind === "rest";
  const markDone = () => {
    if (rest) {
      dispatch({ type: "recordOutcome", planId: plan.id, kind: "done" });
      onRecorded?.();
      return toast({ message: "Rest day marked done" });
    }
    const base = { date: plan.date, source: "you" as const };
    const entry: EntryInput =
      plan.kind === "workout"
        ? { ...base, kind: "training", name: plan.title, activity: plan.activity ?? "other", exercises: [] }
        : plan.kind === "meal"
          ? { ...base, kind: "meal", description: plan.title, portions: [] }
          : { ...base, kind: "moment", name: plan.title, tags: plan.tags ?? [] };
    dispatch({ type: "recordOutcome", planId: plan.id, kind: "done", entry });
    onRecorded?.();
    toast({ message: `${plan.title} marked done`, action: { label: "Add details", run: () => open({ kind: "record", planId: plan.id }) } });
  };
  return (
    <div className={`mt-3 grid gap-1.5 ${rest ? "grid-cols-2" : "grid-cols-4"}`} role="group" aria-label={`How did ${plan.title} go?`}>
      <Button variant="primary" className="min-h-11 px-2" onClick={markDone}>
        <Icon name="check" className="size-4 shrink-0" /> Done
      </Button>
      {(rest ? REST_BUTTONS : OUTCOME_BUTTONS).map((o) => (
        <Button
          key={o.kind}
          className="min-h-11 min-w-0 px-1 text-[13px] leading-tight whitespace-normal!"
          onClick={() => {
            onRecorded?.();
            open({ kind: "record", planId: plan.id, preset: o.kind });
          }}
        >
          {o.label}
        </Button>
      ))}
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
          className="min-w-0 flex-1 text-left"
          aria-expanded={strength ? expanded : undefined}
          onClick={() => (strength ? setToggled(!expanded) : open({ kind: "plannedWorkout", planId: plan.id }))}
        >
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-display text-lg leading-tight font-semibold">{plan.title}</span>
            <SeasonTag seasonId={plan.seasonId} />
          </span>
          <span className="mt-0.5 block text-sm text-muted">{workoutSummary(plan, state.exercises)}</span>
          {program && (
            <span className="block text-xs text-faint">
              {program.name} · week {plan.programWeek}
            </span>
          )}
        </button>
        {strength && (
          <button
            type="button"
            className="grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-cream"
            aria-label={expanded ? "Hide sets" : "Show sets"}
            onClick={() => setToggled(!expanded)}
          >
            <Icon name="down" className={`size-4 transition-transform ${expanded ? "rotate-180" : ""}`} />
          </button>
        )}
      </div>
      {expanded && strength && (
        <div className="mt-3">
          <TargetsList work={strength} />
          {!plan.outcome && (
            <Button variant="ghost" className="mt-1 -ml-3 min-h-9" onClick={() => open({ kind: "plannedWorkout", planId: plan.id })}>
              <Icon name="edit" className="size-4" /> Edit plan
            </Button>
          )}
        </div>
      )}
      {plan.outcome ? (
        <RecordedLine plan={plan} entry={entry} />
      ) : (
        <OutcomeButtons plan={plan} />
      )}
    </Card>
  );
}

function RecordedLine({ plan, entry }: { plan: PlanItem; entry?: Entry }) {
  const { open } = useApp();
  if (!plan.outcome) return null;
  return (
    <button type="button" className="mt-3 flex w-full items-center gap-2 rounded-2xl bg-cream px-3 py-2 text-left hover:bg-cream-deep" onClick={() => open({ kind: "record", planId: plan.id })}>
      <OutcomePill kind={plan.outcome.kind} />
      <span className="min-w-0 flex-1 truncate text-xs text-muted">{entry ? (plan.outcome.kind === "replaced" ? `Instead: ${entryTitle(entry)}` : entryDetail(entry) || entryTitle(entry)) : (plan.outcome.reason ?? "")}</span>
      <Icon name="edit" className="size-4 shrink-0 text-muted" />
    </button>
  );
}

/** A meal or moment planned for today, with the same one-tap outcomes. */
function PlanCard({ plan }: { plan: PlanItem }) {
  const { state, dispatch } = useApp();
  const entry = state.entries.find((e) => e.id === plan.outcome?.entryId);
  return (
    <Card>
      <div className="flex items-center gap-3">
        <KindBadge icon={planIcon(plan)} small />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{plan.title}</p>
          {plan.tags?.length ? <p className="text-xs text-muted">{plan.tags.map((t) => `#${t}`).join(" ")}</p> : null}
        </div>
        {!plan.outcome && (
          <button
            type="button"
            className="grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-cream hover:text-ink"
            aria-label={`Remove ${plan.title}`}
            onClick={() => dispatch({ type: "removePlan", id: plan.id })}
          >
            <Icon name="close" className="size-4" />
          </button>
        )}
      </div>
      {plan.outcome ? <RecordedLine plan={plan} entry={entry} /> : <OutcomeButtons plan={plan} />}
    </Card>
  );
}

/** Planned rest: a positive state, with an outcome like any plan item. */
function RestCard({ plan }: { plan: PlanItem }) {
  const { state, dispatch } = useApp();
  const entry = state.entries.find((e) => e.id === plan.outcome?.entryId);
  return (
    <Card className="bg-sky-soft">
      <div className="flex items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-2xl bg-card text-sky">
          <Icon name="rest" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-display text-lg font-semibold text-sky">Rest day</p>
          <p className="text-sm text-sky">Recovery is part of the plan.</p>
        </div>
        {!plan.outcome && (
          <button
            type="button"
            className="grid size-9 shrink-0 place-items-center rounded-full text-sky hover:bg-card"
            aria-label="Remove the rest day"
            onClick={() => dispatch({ type: "removePlan", id: plan.id })}
          >
            <Icon name="close" className="size-4" />
          </button>
        )}
      </div>
      {plan.outcome ? <RecordedLine plan={plan} entry={entry} /> : <OutcomeButtons plan={plan} />}
    </Card>
  );
}

export function TodayView() {
  const { state, today, dispatch, open } = useApp();
  const season = state.seasons.find((s) => s.id === state.currentSeasonId);
  const practices = allPractices(state, state.currentSeasonId, today).map((p) => p.practice);
  const strip = stripPractices(practices);
  const rest = practices.filter((p) => !strip.some((s) => s.practice.id === p.id));
  const plans = state.plans.filter((p) => p.date === today);
  const workouts = plans.filter((p) => p.kind === "workout");
  const otherPlans = plans.filter((p) => p.kind !== "workout" && p.kind !== "rest");
  const restPlan = restOn(plans, today);
  const pause = pauseOn(state, today);
  const offDay = isOffDay(state, today);
  const toggleOff = useOffDayToggle();
  const { end: unpause } = usePause();
  const suggestions = state.proposals.filter((p) => p.status === "open" && p.origin === "suggestion");
  const entries = state.entries.filter((e) => e.date === today).sort((a, b) => (a.time ?? "99").localeCompare(b.time ?? "99"));
  const [showAllLog, setShowAllLog] = useState(false);

  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-bold">{weekdayName(today)}</h1>
        {season ? (
          <p className="mt-0.5 text-sm text-muted">
            {dayMonth(today)} · <span className="font-semibold text-pine-strong">{season.name}</span> · week {Math.floor(daysBetween(season.start, today) / 7) + 1}
          </p>
        ) : (
          <>
            <p className="mt-0.5 text-sm text-muted">{dayMonth(today)}</p>
            <Button variant="primary" className="mt-2" onClick={() => open({ kind: "season" })}>
              Start a season
            </Button>
          </>
        )}
      </header>

      <StatusStrip practices={strip} />

      {pause && (
        <Card className="bg-stone-soft">
          <p className="font-display text-lg font-semibold">Paused since {shortDate(pause.start)}</p>
          <Button variant="ghost" className="mt-1 -ml-3 min-h-9" onClick={unpause}>
            Unpause
          </Button>
        </Card>
      )}
      {restPlan && <RestCard plan={restPlan} />}
      {offDay && !pause && (
        <Card className="bg-stone-soft">
          <p className="font-display text-lg font-semibold">Off day</p>
          <p className="text-sm text-muted">Set aside from the season.</p>
          <Button variant="ghost" className="mt-1 -ml-3 min-h-9" onClick={() => toggleOff(today)}>
            Not an off day
          </Button>
        </Card>
      )}
      {workouts.map((p) => (
        <WorkoutCard key={p.id} plan={p} />
      ))}
      {otherPlans.map((p) => (
        <PlanCard key={p.id} plan={p} />
      ))}
      {plans.length === 0 && !offDay && (
        <Card className="bg-pine-soft/60">
          <p className="font-display text-lg font-semibold text-pine-strong">An open day</p>
          <p className="text-sm text-pine-strong">Nothing planned. Move, rest, or just see what happens.</p>
          <div className="mt-2 flex flex-wrap gap-1">
            <Button variant="ghost" className="-ml-3 min-h-9" onClick={() => open({ kind: "plan", date: today })}>
              <Icon name="plus" className="size-4" /> Plan something
            </Button>
            <Button variant="ghost" className="min-h-9" onClick={() => dispatch({ type: "toggleRest", date: today })}>
              <Icon name="rest" className="size-4" /> Make it a rest day
            </Button>
            <Button variant="ghost" className="min-h-9" onClick={() => toggleOff(today)}>
              Off day
            </Button>
          </div>
        </Card>
      )}

      {suggestions.length > 0 && (
        <button
          type="button"
          className="flex w-full items-center gap-2 rounded-2xl px-3 py-2.5 text-left text-sm font-semibold text-plum hover:bg-plum-soft"
          onClick={() => open({ kind: "suggestions" })}
        >
          <Icon name="spark" className="size-4" />
          <span className="flex-1">
            {suggestions.length} suggestion{suggestions.length === 1 ? "" : "s"}
          </span>
          <Icon name="right" className="size-4" />
        </button>
      )}

      {rest.length > 0 && (
        <Card>
          <h2 className="font-display text-lg font-semibold">Practices</h2>
          <ul className="divide-y divide-line">
            {rest.map((p) => (
              <PracticeRow key={p.id} practice={p} date={today} />
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <div className="flex items-center justify-between">
          <h2 className="font-display text-lg font-semibold">Today's log</h2>
          <Button variant="ghost" className="-mr-2 min-h-9 px-3" aria-label="Add to today's log" onClick={() => open({ kind: "entry", date: today })}>
            <Icon name="plus" className="size-4" />
          </Button>
        </div>
        {entries.length === 0 ? (
          <p className="mt-1 text-sm text-muted">Nothing recorded yet today.</p>
        ) : (
          <>
            <ul className="mt-1">
              {(showAllLog ? entries : entries.slice(-5)).map((e) => (
                <EntryRow key={e.id} entry={e} />
              ))}
            </ul>
            {entries.length > 5 && (
              <Button variant="ghost" className="-ml-3 min-h-9" aria-expanded={showAllLog} onClick={() => setShowAllLog(!showAllLog)}>
                {showAllLog ? "Show fewer" : `Show all ${entries.length}`}
              </Button>
            )}
          </>
        )}
      </Card>
    </div>
  );
}

// ---- Week ----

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
  const ghosts = ghostsOn(state, date);
  const isToday = date === today;
  const d = fromISO(date);
  return (
    <Card className={`py-3 ${isToday ? "ring-2 ring-pine" : ""}`}>
      <div className="flex items-center gap-3">
        <div className="w-11 text-center">
          <p className="text-xs font-semibold text-muted uppercase">{d.toLocaleDateString(undefined, { weekday: "short" })}</p>
          <p className="font-display text-xl font-bold tabular-nums">{d.getDate()}</p>
        </div>
        <div className="flex flex-1 flex-wrap items-center gap-2">
          {isToday && <span className="rounded-full bg-pine px-2 py-0.5 text-xs font-semibold text-white">Today</span>}
          {paused && <Pill tone="stone">Paused</Pill>}
          {off && !paused && <Pill tone="stone">Off day</Pill>}
          {!off && !paused && plans.length === 0 && ghosts.length === 0 && <span className="text-sm text-faint">Open</span>}
        </div>
        {date <= today && entries.length > 0 && <span className="text-xs text-muted">{entries.length} in log</span>}
        <button
          type="button"
          aria-expanded={adding}
          aria-label={`Add to ${shortDate(date)}`}
          className={`grid size-9 shrink-0 place-items-center rounded-full ${adding ? "bg-pine text-white" : "text-pine-strong hover:bg-pine-soft"}`}
          onClick={() => setAdding(!adding)}
        >
          <Icon name="plus" className={`size-4 transition-transform ${adding ? "rotate-45" : ""}`} />
        </button>
      </div>
      {(plans.length > 0 || unplannedTraining.length > 0 || ghosts.length > 0) && (
        <ul className="mt-2 space-y-0.5">
          {plans.map((p) => (
            <PlanRow key={p.id} plan={p} />
          ))}
          {ghosts.map((g, i) => (
            <GhostRow key={`${g.proposal.id}-${i}`} ghost={g} />
          ))}
          {unplannedTraining.map((e) => (
            <EntryRow key={e.id} entry={e} />
          ))}
        </ul>
      )}
      {adding && (
        <div className="mt-2 flex flex-wrap gap-1 border-t border-line pt-2">
          {planBlocked ? (
            <p className="flex min-h-9 items-center px-3 text-sm text-muted">Unpause to plan</p>
          ) : (
            !paused && (
              <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "plan", date })}>
                Plan something
              </Button>
            )
          )}
          {canToggleRest && (
            <Button variant="ghost" className="min-h-9 px-3" aria-pressed={rest !== undefined} onClick={() => dispatch({ type: "toggleRest", date })}>
              <Icon name="rest" className="size-4" /> {rest ? "Not a rest day" : "Rest day"}
            </Button>
          )}
          {!paused && (
            <Button variant="ghost" className="min-h-9 px-3" aria-pressed={off} onClick={() => toggleOff(date)}>
              {off ? "Not an off day" : "Off day"}
            </Button>
          )}
          {date <= today && (
            <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "entry", date })}>
              Log something
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}

export function WeekView({ focus }: { focus: string }) {
  const { state, today, open } = useApp();
  const [start, setStart] = useState(() => weekStart(focus));
  const proposals = state.proposals.filter((p) => p.status === "open" && p.edits.some((e) => e.op === "add" || e.op === "revise" || e.op === "remove"));
  const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
  // Week practices that applied through this week; ended ones stay on the weeks before they ended.
  const weekly = allPractices(state, state.currentSeasonId, addDays(start, 6)).filter((p) => p.practice.period === "week");
  const isThisWeek = start === weekStart(today);
  const fmt = (iso: string) => fromISO(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between gap-2 pt-2">
        <div>
          <p className="text-sm font-medium text-muted">
            {fmt(start)} – {fmt(days[6])}
          </p>
          <h1 className="font-display text-3xl font-bold">{isThisWeek ? "This week" : "Week"}</h1>
        </div>
        <div className="flex gap-1">
          <button type="button" className="grid size-11 place-items-center rounded-full bg-card shadow-soft" aria-label="Previous week" onClick={() => setStart(addDays(start, -7))}>
            <Icon name="left" />
          </button>
          {!isThisWeek && (
            <Button className="bg-card shadow-soft" onClick={() => setStart(weekStart(today))}>
              Today
            </Button>
          )}
          <button type="button" className="grid size-11 place-items-center rounded-full bg-card shadow-soft" aria-label="Next week" onClick={() => setStart(addDays(start, 7))}>
            <Icon name="right" />
          </button>
        </div>
      </header>
      {proposals.length > 0 && (
        <section aria-labelledby="proposals-h">
          <h2 id="proposals-h" className="mb-2 flex items-center gap-2 text-sm font-semibold text-plum">
            <Icon name="spark" className="size-4" /> Proposed changes
          </h2>
          <ul className="space-y-2">
            {proposals.map((p) => (
              <ProposalCard key={p.id} proposal={p} compact />
            ))}
          </ul>
        </section>
      )}
      {weekly.length > 0 && (
        <Card>
          <h2 className="font-display text-lg font-semibold">This week's practices</h2>
          <ul className="divide-y divide-line">
            {weekly.map(({ practice }) => (
              <PracticeRow key={practice.id} practice={practice} date={start} />
            ))}
          </ul>
        </Card>
      )}
      <div className="space-y-2">
        {days.map((d) => (
          <DayBlock key={d} date={d} />
        ))}
      </div>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Training setup">
        {(
          [
            ["workouts", "Workouts"],
            ["programs", "Programs"],
            ["changes", "Change history"],
          ] as const
        ).map(([section, label]) => (
          <Button key={section} variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "library", section })}>
            {label}
          </Button>
        ))}
      </div>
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
  { id: "moment", label: "Moments" },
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
            className={`min-h-8 shrink-0 rounded-full px-3 text-xs font-semibold ${filter === f.id ? "bg-ink text-cream" : "bg-card text-ink shadow-soft"}`}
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
              <Card className="p-2">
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
  return season.end ? `${f(season.start)} – ${f(season.end)}` : `Since ${f(season.start)} · no end date`;
}

function measureLabel(p: Practice, today: string): string {
  const per = p.period === "day" ? "each day" : "each week";
  if (p.measure.kind === "checkin") return `Check-in ${per}`;
  const change = targetChangeOn(p, today);
  const target = change?.value !== undefined ? ` · ${targetPhrase(change, unitFor(p.measure.matcher))}` : "";
  return `${p.measure.kind === "count" ? "Count" : "Amount"} of ${matcherLabel(p.measure.matcher).toLowerCase()}, ${per}${target}`;
}

export function SeasonView() {
  const { state, today, dispatch, open } = useApp();
  const current = state.seasons.find((s) => s.id === state.currentSeasonId);
  const others = state.seasons.filter((s) => s.id !== state.currentSeasonId).reverse();
  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-bold">Season</h1>
      </header>
      {current ? (
        <>
          <Card>
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs font-semibold tracking-wide text-pine-strong uppercase">Current season</p>
                <h2 className="font-display text-2xl font-bold">{current.name}</h2>
                <p className="text-sm text-muted">{formatSpan(current)}</p>
              </div>
              <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "season", seasonId: current.id })}>
                <Icon name="edit" className="size-4" /> Edit
              </Button>
            </div>
            <PauseControls />
          </Card>
          {current.goals.filter((g) => appliesOn(g, today)).map((g) => (
            <Card key={g.id}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold tracking-wide text-muted uppercase">Goal</p>
                  <h3 className="font-display text-xl font-semibold">{g.title}</h3>
                  {g.progression && <p className="mt-0.5 text-xs text-faint">Progression: {g.progression}</p>}
                </div>
                <Button variant="ghost" className="min-h-9 px-3" aria-label={`Edit goal ${g.title}`} onClick={() => open({ kind: "goal", seasonId: current.id, goalId: g.id })}>
                  <Icon name="edit" className="size-4" />
                </Button>
              </div>
              {!g.practices.some((p) => appliesOn(p, today)) && <p className="mt-2 text-sm text-muted">No practices. That's fine; this goal is intent.</p>}
              <ul className="mt-2 space-y-2">
                {g.practices.filter((p) => appliesOn(p, today)).map((p) => {
                  const pr = progress(state, p, today);
                  return (
                    <li key={p.id}>
                      <button
                        type="button"
                        className="w-full rounded-2xl bg-cream p-3 text-left hover:bg-cream-deep"
                        onClick={() => open({ kind: "practice", seasonId: current.id, goalId: g.id, practiceId: p.id })}
                      >
                        <span className="flex items-start justify-between gap-2">
                          <span className="font-semibold">{p.title}</span>
                          <span className={`shrink-0 text-sm font-semibold tabular-nums ${TONE_TEXT[progressTone(pr)]}`}>{progressShort(pr)}</span>
                        </span>
                        <span className="mt-0.5 block text-xs text-muted">{measureLabel(p, today)}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
              <Button variant="ghost" className="mt-1 -ml-3" onClick={() => open({ kind: "practice", seasonId: current.id, goalId: g.id })}>
                <Icon name="plus" className="size-4" /> Add practice
              </Button>
            </Card>
          ))}
          <Button className="w-full" onClick={() => open({ kind: "goal", seasonId: current.id })}>
            <Icon name="plus" className="size-4" /> Add goal
          </Button>
        </>
      ) : (
        <Card className="text-center text-sm text-muted">No current season.</Card>
      )}
      <Button variant="primary" className="w-full" onClick={() => open({ kind: "season" })}>
        Start a new season
      </Button>
      {others.length > 0 && (
        <section className="space-y-2 pt-2">
          <h2 className="font-display text-xl font-semibold">Other seasons</h2>
          {others.map((s) => (
            <Card key={s.id}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold">{s.name}</p>
                  <p className="text-sm text-muted">{formatSpan(s)}</p>
                  <p className="text-sm text-muted">{s.goals.map((g) => g.title).join(" · ") || "No goals"}</p>
                </div>
                <Button className="shrink-0" onClick={() => dispatch({ type: "setCurrentSeason", id: s.id })}>
                  Make current
                </Button>
              </div>
            </Card>
          ))}
        </section>
      )}
    </div>
  );
}

// ---- You: profile, weight and calorie math ----

export function YouView() {
  const { state, today, dispatch, open, toast } = useApp();
  const [confirmReset, setConfirmReset] = useState(false);
  const p = state.profile;
  const calc = estimateCalories(p, state, today);
  const weight = latestWeight(state);
  const weights = state.entries
    .filter((e): e is Extract<Entry, { kind: "measurement" }> => e.kind === "measurement" && e.name === "weight")
    .sort((a, b) => b.date.localeCompare(a.date))
    .slice(0, 5);
  const caloriePractice = allPractices(state, state.currentSeasonId, today).find(
    (x) => x.practice.measure.kind === "amount" && x.practice.measure.matcher.type === "calories",
  )?.practice;
  const currentTarget = caloriePractice ? targetOn(caloriePractice, today) : undefined;
  const aim = CALORIE_AIMS.find((a) => a.value === p.calorieAdjustment)?.label ?? `${p.calorieAdjustment} kcal`;
  const level = calc?.factorLabel ?? p.activityLevel;

  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-bold">You</h1>
      </header>
      <Card>
        <div className="flex items-start justify-between gap-2">
          <h2 className="font-display text-lg font-semibold">Profile</h2>
          <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "profile" })}>
            <Icon name="edit" className="size-4" /> Edit
          </Button>
        </div>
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
        <div className="flex items-start justify-between gap-2">
          <h2 className="font-display text-lg font-semibold">Body weight</h2>
          <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "entry", date: today, entryKind: "measurement" })}>
            <Icon name="plus" className="size-4" /> Weigh in
          </Button>
        </div>
        {weight ? (
          <>
            <p className="mt-2 font-display text-3xl font-bold tabular-nums">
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
        <h2 className="font-display text-lg font-semibold">Suggested calorie target</h2>
        {calc ? (
          <>
            <p className="mt-1 font-display text-3xl font-bold tabular-nums">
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
            {caloriePractice ? (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm">
                  “{caloriePractice.title}” target: <span className="font-semibold tabular-nums">{currentTarget?.toLocaleString() ?? "none"}</span>
                </p>
                {currentTarget !== calc.suggested && (
                  <Button
                    variant="primary"
                    onClick={() => {
                      dispatch({ type: "setPracticeTarget", practiceId: caloriePractice.id, value: calc.suggested, from: today });
                      toast({ message: `Target set to ${calc.suggested.toLocaleString()} kcal from today` });
                    }}
                  >
                    Use {calc.suggested.toLocaleString()} from today
                  </Button>
                )}
              </div>
            ) : (
              <p className="mt-3 text-sm text-muted">Add a calorie practice to a goal to use this.</p>
            )}
            <p className="mt-2 text-xs text-muted">Your target changes only when you choose.</p>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted">Record your body weight to get a suggestion.</p>
        )}
      </Card>

      <Card>
        <div className="flex items-center justify-between">
          <h2 className="font-display text-lg font-semibold">Progression rules</h2>
          <Button variant="ghost" className="-mr-2 min-h-9 px-3" aria-label="Add a progression rule" onClick={() => open({ kind: "progressionRule" })}>
            <Icon name="plus" className="size-4" />
          </Button>
        </div>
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
        <h2 className="font-display text-lg font-semibold">Usual meals</h2>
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

      <section className="rounded-3xl border border-dashed border-line-strong p-4 text-sm text-muted">
        <p className="font-semibold text-ink">About this prototype</p>
        <p className="mt-1">
          Sample data only. Koach's agent, the weather and meal photos are simulated, and everything lives in this page's memory: reloading starts fresh and nothing is sent anywhere.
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
      </section>
    </div>
  );
}

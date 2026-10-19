import { useState } from "react";
import { useApp } from "./context";
import {
  type Entry,
  type EntryKind,
  MEASUREMENTS,
  type PlanItem,
  type Practice,
  RATINGS,
  type Season,
  type Suggestion,
  activityLabel,
  addDays,
  dayMonth,
  daysBetween,
  entryTitle,
  fromISO,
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
  meter,
  periodDates,
  progress,
  progressNote,
  progressText,
  targetChangeOn,
  targetOn,
  targetPhrase,
  unitFor,
} from "./practices";
import { mealNutrition, portionsNutrition } from "./food";
import { CALORIE_AIMS, KIND_ICONS, entryIcon, nutritionSummary } from "./sheets";
import { Button, Card, Icon, KindBadge, OutcomePill, Pill, ProgressBar, SourceBadge, UnrecordedPill } from "./ui";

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
            <SourceBadge source={entry.source} />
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
  const detail =
    plan.outcome?.kind === "replaced" && entry
      ? `Instead: ${entryTitle(entry)}`
      : plan.outcome?.kind === "skipped"
        ? (plan.outcome.reason ?? "No reason given")
        : plan.work
          ? summarizeWork(plan.work)
          : plan.kind === "meal"
            ? "Planned meal"
            : plan.tags?.length
              ? plan.tags.map((t) => `#${t}`).join(" ")
              : "Planned moment";
  return (
    <li className="flex items-center gap-1">
      <button
        type="button"
        disabled={future}
        onClick={() => open({ kind: "record", planId: plan.id })}
        aria-label={future ? undefined : `Record ${plan.title}`}
        className="flex min-w-0 flex-1 items-center gap-3 rounded-2xl p-2 text-left enabled:hover:bg-cream disabled:cursor-default"
      >
        <KindBadge icon={planIcon(plan)} small />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-1.5">
            <span className="text-sm font-semibold">{plan.title}</span>
            <SeasonTag seasonId={plan.seasonId} />
          </span>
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

function PracticeRow({ practice, goalTitle, date }: { practice: Practice; goalTitle?: string; date: string }) {
  const { state, today, dispatch } = useApp();
  const pr = progress(state, practice, date);
  const { start, end } = periodDates(practice, date);
  const periodOver = end < today;
  const note = progressNote(pr, periodOver);
  const periodLabel = practice.period === "day" ? (date === today ? "today" : shortDate(date)) : "this week";
  return (
    <li className="py-2.5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-semibold">{practice.title}</p>
          {goalTitle && <p className="text-xs text-muted">{goalTitle}</p>}
        </div>
        {pr.kind === "checkin" ? (
          <div className="flex shrink-0 gap-1" role="group" aria-label={`${practice.title} ${periodLabel}`}>
            {[true, false].map((answer) => (
              <button
                key={String(answer)}
                type="button"
                aria-pressed={pr.answer === answer}
                onClick={() =>
                  dispatch({ type: "answerCheckIn", practiceId: practice.id, periodStart: start, answer: pr.answer === answer ? undefined : answer, source: "you" })
                }
                className={`min-h-9 rounded-xl px-3 text-sm font-semibold ${
                  pr.answer === answer ? (answer ? "bg-pine text-white" : "bg-ink text-cream") : "border border-line-strong bg-card text-ink hover:bg-cream"
                }`}
              >
                {answer ? "Yes" : "No"}
              </button>
            ))}
          </div>
        ) : (
          <p className={`shrink-0 text-sm tabular-nums ${progressText(pr) === "Not recorded" ? "text-faint italic" : "font-semibold"}`}>{progressText(pr)}</p>
        )}
      </div>
      {pr.kind !== "checkin" && (
        <div className="mt-1.5">
          <ProgressBar meter={meter(pr, periodOver)} />
          {note && <p className={`mt-1 text-xs ${note.tone === "honey" ? "text-honey" : note.tone === "pine" ? "text-pine-strong" : "text-muted"}`}>{note.text}</p>}
        </div>
      )}
      {pr.kind === "checkin" && pr.answer === undefined && <p className="mt-0.5 text-xs text-faint">Not answered {periodLabel}</p>}
    </li>
  );
}

// ---- Suggestions from the agent ----

function SuggestionCard({ s }: { s: Suggestion }) {
  const { state, today, dispatch, toast } = useApp();
  const [adjusting, setAdjusting] = useState(false);
  const [value, setValue] = useState(s.change.type === "setTarget" ? String(s.change.value) : "");
  const practice = s.change.type === "setTarget" ? allPractices(state, state.currentSeasonId).find((p) => p.practice.id === (s.change as { practiceId: string }).practiceId)?.practice : undefined;
  const accept = (v?: number) => {
    dispatch({ type: "acceptSuggestion", id: s.id, today, value: v });
    toast({ message: "Suggestion accepted" });
  };
  return (
    <li className="rounded-2xl border border-plum-soft bg-card p-3">
      <div className="flex items-start gap-3">
        <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-plum-soft text-plum">
          <Icon name="spark" className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold">{s.title}</p>
          <p className="mt-0.5 text-sm text-muted">{s.rationale}</p>
          {practice && (
            <p className="mt-1 text-xs text-muted">
              {practice.title}: now {targetOn(practice, today)?.toLocaleString() ?? "no target"}
            </p>
          )}
        </div>
      </div>
      {adjusting && (
        <div className="mt-2 flex items-center gap-2">
          <label className="text-sm" htmlFor={`adj-${s.id}`}>
            New target
          </label>
          <input
            id={`adj-${s.id}`}
            className="min-h-10 w-28 rounded-xl border border-line-strong bg-card px-3"
            inputMode="numeric"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-1.5">
        <Button
          variant="primary"
          className="min-h-9"
          onClick={() => {
            if (!adjusting) return accept();
            const n = Number(value);
            if (Number.isFinite(n) && n > 0) accept(n);
          }}
        >
          {adjusting ? "Accept adjusted" : "Accept"}
        </Button>
        {s.change.type === "setTarget" && !adjusting && (
          <Button className="min-h-9" onClick={() => setAdjusting(true)}>
            Adjust
          </Button>
        )}
        <Button
          variant="ghost"
          className="min-h-9"
          onClick={() => {
            dispatch({ type: "dismissSuggestion", id: s.id });
            toast({ message: "Dismissed. Nothing changed." });
          }}
        >
          Dismiss
        </Button>
      </div>
    </li>
  );
}

// ---- Today ----

function WorkoutCard({ plan }: { plan: PlanItem }) {
  const { state, dispatch, open, toast } = useApp();
  const entry = state.entries.find((e) => e.id === plan.outcome?.entryId);
  const markDone = () => {
    dispatch({
      type: "recordOutcome",
      planId: plan.id,
      kind: "done",
      entry: { kind: "training", date: plan.date, source: "you", name: plan.title, activity: plan.activity ?? "other", exercises: [] },
    });
    toast({ message: `${plan.title} marked done`, action: { label: "Add details", run: () => open({ kind: "record", planId: plan.id }) } });
  };
  return (
    <Card>
      <div className="flex items-start gap-3">
        <KindBadge icon={planIcon(plan)} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-display text-lg font-semibold">{plan.title}</h3>
            <SeasonTag seasonId={plan.seasonId} />
          </div>
          <p className="text-sm text-muted">Planned workout · {activityLabel(plan.activity ?? "other")}</p>
        </div>
      </div>
      {plan.work?.kind === "strength" ? (
        <ul className="mt-3 divide-y divide-line rounded-2xl border border-dashed border-line-strong">
          {plan.work.exercises.map((e) => (
            <li key={e.name} className="flex items-baseline justify-between gap-3 px-3 py-2 text-sm">
              <span className="font-medium">{e.name}</span>
              <span className="text-muted tabular-nums">
                {e.sets} × {e.reps}
                {e.load !== undefined && ` · ${e.load} ${e.unit ?? "lb"}`}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        plan.work && <p className="mt-3 rounded-2xl border border-dashed border-line-strong px-3 py-2 text-sm text-muted">{summarizeWork(plan.work)}</p>
      )}
      {plan.outcome ? (
        <div className="mt-3 flex items-center justify-between gap-2 rounded-2xl bg-cream p-3">
          <div className="min-w-0">
            <OutcomePill kind={plan.outcome.kind} />
            <p className="mt-1 text-sm text-muted">{entry ? `${entryTitle(entry)} · ${entryDetail(entry)}` : (plan.outcome.reason ?? "No reason given")}</p>
          </div>
          <Button variant="ghost" className="min-h-9 shrink-0 px-3" onClick={() => open({ kind: "record", planId: plan.id })}>
            <Icon name="edit" className="size-4" /> Edit
          </Button>
        </div>
      ) : (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <Button variant="primary" onClick={markDone}>
            <Icon name="check" className="size-4" /> Done
          </Button>
          <Button onClick={() => open({ kind: "record", planId: plan.id, preset: "partial" })}>Partly</Button>
          <Button onClick={() => open({ kind: "record", planId: plan.id, preset: "skipped" })}>Skipped</Button>
          <Button onClick={() => open({ kind: "record", planId: plan.id, preset: "replaced" })}>Something else</Button>
        </div>
      )}
    </Card>
  );
}

const QUICK_ADD: { label: string; kind: EntryKind }[] = [
  { label: "Meal", kind: "meal" },
  { label: "Moment", kind: "moment" },
  { label: "Reflect", kind: "reflection" },
  { label: "Training", kind: "training" },
  { label: "Measure", kind: "measurement" },
];

function QuickAdd({ date }: { date: string }) {
  const { dispatch, open, toast } = useApp();
  const water = (ml: number) => {
    dispatch({ type: "saveEntry", entry: { kind: "drink", date, time: new Date().toTimeString().slice(0, 5), source: "you", what: "Water", volumeMl: ml } });
    toast({ message: `${ml} ml water logged` });
  };
  return (
    <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="group" aria-label="Quick add to the log">
      <Button className="shrink-0 bg-card shadow-soft" onClick={() => water(250)}>
        <Icon name="drink" className="size-4" /> +250 ml
      </Button>
      <Button className="shrink-0 bg-card shadow-soft" onClick={() => water(500)}>
        <Icon name="drink" className="size-4" /> +500 ml
      </Button>
      {QUICK_ADD.map((q) => (
        <Button key={q.kind} className="shrink-0 bg-card shadow-soft" onClick={() => open({ kind: "entry", date, entryKind: q.kind })}>
          <Icon name={KIND_ICONS[q.kind]} className="size-4" /> {q.label}
        </Button>
      ))}
    </div>
  );
}

export function TodayView() {
  const { state, today, dispatch, open } = useApp();
  const season = state.seasons.find((s) => s.id === state.currentSeasonId);
  const practices = allPractices(state, state.currentSeasonId);
  const plans = state.plans.filter((p) => p.date === today);
  const workouts = plans.filter((p) => p.kind === "workout");
  const otherPlans = plans.filter((p) => p.kind !== "workout");
  const rest = state.restDays.includes(today);
  const open_ = state.suggestions.filter((s) => s.status === "open");
  const entries = state.entries.filter((e) => e.date === today).sort((a, b) => (a.time ?? "99").localeCompare(b.time ?? "99"));
  const daily = practices.filter((p) => p.practice.period === "day");
  const weekly = practices.filter((p) => p.practice.period === "week");
  const [showAll, setShowAll] = useState(false);

  return (
    <div className="space-y-4">
      <header className="pt-2">
        <p className="text-sm font-medium text-muted">{dayMonth(today)}</p>
        <h1 className="font-display text-3xl font-bold">{weekdayName(today)}</h1>
        {season ? (
          <p className="mt-1 text-sm text-muted">
            <span className="font-semibold text-pine-strong">{season.name}</span> · week {Math.floor(daysBetween(season.start, today) / 7) + 1}
          </p>
        ) : (
          <Button variant="primary" className="mt-2" onClick={() => open({ kind: "season" })}>
            Start a season
          </Button>
        )}
      </header>

      <QuickAdd date={today} />

      {open_.length > 0 && (
        <section aria-labelledby="sugg-h">
          <h2 id="sugg-h" className="mb-2 flex items-center gap-2 text-sm font-semibold text-plum">
            <Icon name="spark" className="size-4" /> Suggestions from the agent <span className="font-normal text-muted">(simulated)</span>
          </h2>
          <ul className="space-y-2">
            {open_.map((s) => (
              <SuggestionCard key={s.id} s={s} />
            ))}
          </ul>
        </section>
      )}

      {rest && (
        <Card className="bg-sky-soft">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-2xl bg-card text-sky">
              <Icon name="rest" />
            </span>
            <div>
              <p className="font-display text-lg font-semibold text-sky">Rest day</p>
              <p className="text-sm text-sky">Recovery is part of the plan. Moving anyway is fine too.</p>
            </div>
          </div>
        </Card>
      )}
      {workouts.map((p) => (
        <WorkoutCard key={p.id} plan={p} />
      ))}
      {otherPlans.length > 0 && (
        <Card>
          <h2 className="mb-1 font-display text-lg font-semibold">Also planned</h2>
          <ul>
            {otherPlans.map((p) => (
              <PlanRow key={p.id} plan={p} />
            ))}
          </ul>
        </Card>
      )}
      {plans.length === 0 && !rest && (
        <Card className="text-center">
          <p className="font-display text-lg font-semibold">Nothing planned today</p>
          <p className="mt-1 text-sm text-muted">An open day. Plan something, rest, or just log what happens.</p>
          <div className="mt-3 flex flex-wrap justify-center gap-2">
            <Button onClick={() => open({ kind: "plan", date: today })}>
              <Icon name="plus" className="size-4" /> Plan something
            </Button>
            <Button onClick={() => dispatch({ type: "toggleRest", date: today })}>
              <Icon name="rest" className="size-4" /> Make it a rest day
            </Button>
          </div>
        </Card>
      )}

      {practices.length > 0 && (
        <Card>
          <h2 className="font-display text-lg font-semibold">Practices</h2>
          <p className="text-xs text-muted">Today, and this week so far</p>
          <ul className="mt-1 divide-y divide-line">
            {(showAll ? daily : daily.slice(0, 4)).map(({ practice, goalTitle }) => (
              <PracticeRow key={practice.id} practice={practice} goalTitle={goalTitle} date={today} />
            ))}
            {(showAll ? weekly : weekly.slice(0, 2)).map(({ practice, goalTitle }) => (
              <PracticeRow key={practice.id} practice={practice} goalTitle={goalTitle} date={today} />
            ))}
          </ul>
          {daily.length + weekly.length > 6 && (
            <Button variant="ghost" className="mt-1 -ml-3" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
              {showAll ? "Show fewer" : `Show all ${daily.length + weekly.length}`}
            </Button>
          )}
        </Card>
      )}

      <Card>
        <h2 className="font-display text-lg font-semibold">Today's log</h2>
        {entries.length === 0 ? (
          <p className="mt-1 text-sm text-muted">Nothing recorded yet today.</p>
        ) : (
          <ul className="mt-1">
            {entries.map((e) => (
              <EntryRow key={e.id} entry={e} />
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

// ---- Week ----

function DayBlock({ date }: { date: string }) {
  const { state, today, dispatch, open } = useApp();
  const plans = state.plans.filter((p) => p.date === date);
  const rest = state.restDays.includes(date);
  const entries = state.entries.filter((e) => e.date === date);
  const unplannedTraining = entries.filter((e) => e.kind === "training" && !state.plans.some((p) => p.outcome?.entryId === e.id));
  const isToday = date === today;
  const d = fromISO(date);
  return (
    <Card className={isToday ? "ring-2 ring-pine" : ""}>
      <div className="flex items-center gap-3">
        <div className="w-11 text-center">
          <p className="text-xs font-semibold text-muted uppercase">{d.toLocaleDateString(undefined, { weekday: "short" })}</p>
          <p className="font-display text-xl font-bold tabular-nums">{d.getDate()}</p>
        </div>
        <div className="flex flex-1 flex-wrap items-center gap-2">
          {isToday && <span className="rounded-full bg-pine px-2 py-0.5 text-xs font-semibold text-white">Today</span>}
          {rest && (
            <Pill tone="sky">
              <Icon name="rest" className="size-3.5" /> Rest
            </Pill>
          )}
          {!rest && plans.length === 0 && <span className="text-sm text-faint">Nothing planned</span>}
        </div>
        {date <= today && entries.length > 0 && <span className="text-xs text-muted">{entries.length} in log</span>}
      </div>
      {(plans.length > 0 || unplannedTraining.length > 0) && (
        <ul className="mt-2 space-y-0.5">
          {plans.map((p) => (
            <PlanRow key={p.id} plan={p} />
          ))}
          {unplannedTraining.map((e) => (
            <EntryRow key={e.id} entry={e} />
          ))}
        </ul>
      )}
      <div className="mt-2 flex flex-wrap gap-1 border-t border-line pt-2">
        <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "plan", date })}>
          <Icon name="plus" className="size-4" /> Plan
        </Button>
        <Button variant="ghost" className="min-h-9 px-3" aria-pressed={rest} onClick={() => dispatch({ type: "toggleRest", date })}>
          <Icon name="rest" className="size-4" /> {rest ? "Not a rest day" : "Rest day"}
        </Button>
        {date <= today && (
          <Button variant="ghost" className="min-h-9 px-3" onClick={() => open({ kind: "entry", date })}>
            <Icon name="plus" className="size-4" /> Log
          </Button>
        )}
      </div>
    </Card>
  );
}

export function WeekView() {
  const { state, today, open } = useApp();
  const [start, setStart] = useState(() => weekStart(today));
  const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
  const weekly = allPractices(state, state.currentSeasonId).filter((p) => p.practice.period === "week");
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
      {weekly.length > 0 && (
        <Card>
          <h2 className="font-display text-lg font-semibold">Weekly practices</h2>
          <ul className="divide-y divide-line">
            {weekly.map(({ practice, goalTitle }) => (
              <PracticeRow key={practice.id} practice={practice} goalTitle={goalTitle} date={start} />
            ))}
          </ul>
        </Card>
      )}
      {days.map((d) => (
        <DayBlock key={d} date={d} />
      ))}
      <section className="space-y-2 pt-4">
        <div className="flex items-center justify-between">
          <h2 className="font-display text-xl font-semibold">Your workouts</h2>
          <Button variant="ghost" onClick={() => open({ kind: "template" })}>
            <Icon name="plus" className="size-4" /> New
          </Button>
        </div>
        <ul className="space-y-2">
          {state.templates.map((tpl) => (
            <li key={tpl.id}>
              <button
                type="button"
                className="flex w-full items-center gap-3 rounded-3xl bg-card p-3 text-left shadow-soft hover:bg-cream"
                onClick={() => open({ kind: "template", templateId: tpl.id })}
              >
                <KindBadge icon={tpl.activity} />
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{tpl.name}</span>
                  <span className="block truncate text-sm text-muted">{summarizeWork(tpl.work)}</span>
                </span>
                <Icon name="edit" className="size-4 text-muted" />
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

// ---- Log ----

type LogFilter = "all" | "plans" | EntryKind;

const LOG_FILTERS: { id: LogFilter; label: string }[] = [
  { id: "all", label: "Everything" },
  { id: "plans", label: "Plans" },
  { id: "training", label: "Training" },
  { id: "meal", label: "Meals" },
  { id: "drink", label: "Drinks" },
  { id: "moment", label: "Moments" },
  { id: "reflection", label: "Reflections" },
  { id: "measurement", label: "Measurements" },
];

export function LogView() {
  const { state, today, open } = useApp();
  const [filter, setFilter] = useState<LogFilter>("all");
  const plansShown = filter === "all" || filter === "plans";
  const entryShown = (e: Entry) => filter === "all" || filter === e.kind;
  const dates = new Set<string>();
  if (plansShown) for (const p of state.plans) if (p.date <= today) dates.add(p.date);
  if (filter !== "plans") for (const e of state.entries) if (entryShown(e)) dates.add(e.date);
  const sorted = [...dates].sort().reverse();

  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between gap-2 pt-2">
        <div>
          <h1 className="font-display text-3xl font-bold">Log</h1>
          <p className="text-sm text-muted">Everything that happened, next to what was planned.</p>
        </div>
        <Button variant="primary" onClick={() => open({ kind: "entry", date: today })}>
          <Icon name="plus" className="size-4" /> Add
        </Button>
      </header>
      <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" role="group" aria-label="Filter the log">
        {LOG_FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            aria-pressed={filter === f.id}
            onClick={() => setFilter(f.id)}
            className={`min-h-9 shrink-0 rounded-full px-4 text-sm font-semibold ${filter === f.id ? "bg-ink text-cream" : "bg-card text-ink shadow-soft"}`}
          >
            {f.label}
          </button>
        ))}
      </div>
      {sorted.length === 0 && <Card className="text-center text-sm text-muted">Nothing here yet.</Card>}
      {sorted.map((date) => {
        const plans = plansShown ? state.plans.filter((p) => p.date === date) : [];
        const linked = new Set(state.plans.map((p) => p.outcome?.entryId).filter(Boolean));
        const entries = state.entries
          .filter((e) => e.date === date && entryShown(e) && !(plansShown && linked.has(e.id) && plans.some((p) => p.outcome?.entryId === e.id)))
          .sort((a, b) => (a.time ?? "99").localeCompare(b.time ?? "99"));
        return (
          <section key={date}>
            <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-muted">
              {date === today ? "Today" : shortDate(date)}
              {state.restDays.includes(date) && (
                <Pill tone="sky">
                  <Icon name="rest" className="size-3" /> Rest day
                </Pill>
              )}
            </h2>
            <Card className="p-2">
              <ul>
                {plans.map((p) => (
                  <PlanRow key={p.id} plan={p} />
                ))}
                {entries.map((e) => (
                  <EntryRow key={e.id} entry={e} />
                ))}
              </ul>
            </Card>
          </section>
        );
      })}
    </div>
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
        <p className="text-sm text-muted">What this phase of life is about, and how you're practising it.</p>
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
          </Card>
          {current.goals.map((g) => (
            <Card key={g.id}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold tracking-wide text-muted uppercase">Goal</p>
                  <h3 className="font-display text-xl font-semibold">{g.title}</h3>
                </div>
                <Button variant="ghost" className="min-h-9 px-3" aria-label={`Edit goal ${g.title}`} onClick={() => open({ kind: "goal", seasonId: current.id, goalId: g.id })}>
                  <Icon name="edit" className="size-4" />
                </Button>
              </div>
              {g.practices.length === 0 && <p className="mt-2 text-sm text-muted">No practices. That's fine; this goal is intent.</p>}
              <ul className="mt-2 space-y-2">
                {g.practices.map((p) => {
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
                          <span className="shrink-0 text-sm text-muted tabular-nums">{progressText(pr)}</span>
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
  const caloriePractice = allPractices(state, state.currentSeasonId).find(
    (x) => x.practice.measure.kind === "amount" && x.practice.measure.matcher.type === "calories",
  )?.practice;
  const currentTarget = caloriePractice ? targetOn(caloriePractice, today) : undefined;
  const aim = CALORIE_AIMS.find((a) => a.value === p.calorieAdjustment)?.label ?? `${p.calorieAdjustment} kcal`;
  const level = calc?.factorLabel ?? p.activityLevel;

  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-bold">You</h1>
        <p className="text-sm text-muted">Your profile, and the calorie math built on it.</p>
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
          <div>
            <h2 className="font-display text-lg font-semibold">Body weight</h2>
            <p className="text-xs text-muted">A measurement in your log, not part of your profile.</p>
          </div>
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
            <p className="mt-2 text-xs text-muted">Training is covered by your activity level, so exercise calories aren't added back.</p>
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
            <p className="mt-2 text-xs text-muted">A suggestion only. Your target changes when you choose, and past days keep the target they had.</p>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted">Record your body weight to get a suggestion.</p>
        )}
      </Card>

      <Card>
        <h2 className="font-display text-lg font-semibold">Usual meals</h2>
        <p className="text-xs text-muted">Meals you eat often, with your corrected portions. The agent recognizes and reuses them; nothing hidden.</p>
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
        <h2 className="font-display text-lg font-semibold">Where entries come from</h2>
        <ul className="mt-2 space-y-2 text-sm">
          <li className="flex items-center gap-2">
            <span className="w-16">
              <Pill>You</Pill>
            </span>
            Entered by you. No badge in the log.
          </li>
          <li className="flex items-center gap-2">
            <span className="w-16">
              <SourceBadge source="agent" />
            </span>
            Recorded by the agent when you asked. ≈ marks its estimates.
          </li>
          <li className="flex items-center gap-2">
            <span className="w-16">
              <SourceBadge source="device" />
            </span>
            Sent by a device, such as step counts.
          </li>
        </ul>
        <p className="mt-2 text-xs text-muted">Anything the agent starts on its own arrives as a suggestion on Today and changes nothing until you accept it.</p>
      </Card>

      <section className="rounded-3xl border border-dashed border-line-strong p-4 text-sm text-muted">
        <p className="font-semibold text-ink">About this prototype</p>
        <p className="mt-1">
          Sample data only. The agent and phone are simulated. Everything lives in this page's memory; reloading starts fresh. Nothing is sent anywhere.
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

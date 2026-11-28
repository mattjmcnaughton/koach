import { type ReactNode, useState } from "react";
import { useApp } from "./context";
import {
  ACTIVITIES,
  ACTIVITY_LEVELS,
  type Activity,
  ENTRY_KINDS,
  type Entry,
  type EntryKind,
  type ExerciseTarget,
  FOOD_LABELS,
  type FoodLabel,
  NUTRIENTS,
  type Nutrient,
  type Portion,
  type UsualMeal,
  type Exercise,
  LOAD_CONVENTIONS,
  type LoadConvention,
  type LoadUnit,
  type RecordedSet,
  type SetTarget,
  type SetType,
  MEASURED_BY,
  type MeasuredBy,
  agentLabel,
  exerciseName,
  targetAmount,
  type Matcher,
  type MeasurementName,
  MEASUREMENTS,
  OUTCOME_LABELS,
  type OutcomeKind,
  type Period,
  type PlanItem,
  type Habit,
  type GoalKind,
  type GoalReading,
  type ThresholdDirection,
  dayMonthShort,
  type Profile,
  DIRECTIONS,
  RATINGS,
  type RatingName,
  type RecordedExercise,
  type TargetDirection,
  type Work,
  type WorkoutTemplate,
  entryTitle,
  inOpenPause,
  restOn,
  shortDate,
  summarizeWork,
  uid,
} from "./domain";
import { RECENT_WEEKS, amountText, describeSets, formatRest, loadText, parseLoad, parseReps, parseWhole, personalRecords, recentOneRepMax, recordedSetCount } from "./training";
import { type AgentReply, portionsNutrition } from "./food";
import { estimateMeal, suggestAfterSession, turnForEntry } from "./agent";
import { latestWeight, matcherLabel, progress, progressText, recentRecord, recordLabel, targetChangeOn, targetPhrase, unitFor } from "./habits";
import { goalKindLabel, goalStatus, goalStatusText, readingText } from "./goals";
import { type Action, type EntryInput, reducer } from "./state";
import { Button, ClarifyingQuestion, Field, Icon, type IconName, KindBadge, Pill, RecordMarks, Sheet, SourceBadge, inputClass } from "./ui";

// ---- Small helpers ----

/**
 * After training is recorded on a date with unrecorded planned rest, offer to
 * mark the rest replaced in one tap. Nothing is assumed. Returns whether it offered.
 */
export function useRestOffer() {
  const { state, dispatch, toast } = useApp();
  return (entryId: string, date: string): boolean => {
    const rest = restOn(state.plans, date);
    if (!rest || rest.outcome) return false;
    toast({
      message: "Planned rest: mark as replaced?",
      action: { label: "Mark replaced", run: () => dispatch({ type: "recordOutcome", planId: rest.id, kind: "replaced", entryId }) },
    });
    return true;
  };
}

const str = (n: number | undefined) => (n === undefined ? "" : String(n));

export function parseAmount(value: string): number | undefined | "invalid" {
  const v = value.trim().replace(/,/g, "");
  if (v === "") return undefined;
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? n : "invalid";
}

export function ErrorText({ error }: { error: string | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
      {error}
    </p>
  );
}

export function Notice({ tone = "sky", children }: { tone?: "sky" | "honey" | "danger" | "plum"; children: ReactNode }) {
  const tones = { sky: "bg-sky-soft text-sky", honey: "bg-honey-soft text-honey", danger: "bg-danger-soft text-danger", plum: "bg-plum-soft text-plum" };
  return <p className={`rounded-xl px-3 py-2 text-sm ${tones[tone]}`}>{children}</p>;
}

function ActivitySelect({ value, onChange }: { value: Activity; onChange: (a: Activity) => void }) {
  return (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value as Activity)}>
      {ACTIVITIES.map((a) => (
        <option key={a.id} value={a.id}>
          {a.label}
        </option>
      ))}
    </select>
  );
}

function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { id: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium">{label}</legend>
      <div className="flex flex-wrap gap-1.5">
        {options.map((o) => (
          <button
            key={o.id}
            type="button"
            aria-pressed={value === o.id}
            onClick={() => onChange(o.id)}
            className={`min-h-11 rounded-xl border px-3 text-sm font-semibold ${value === o.id ? "border-pine bg-pine-soft text-pine-strong" : "border-line-strong bg-card hover:bg-cream"}`}
          >
            {o.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export const KIND_ICONS: Record<EntryKind, IconName> = {
  training: "strength",
  meal: "meal",
  drink: "drink",
  measurement: "measurement",
  reflection: "reflection",
};

export function entryIcon(e: Entry): IconName | Activity {
  return e.kind === "training" ? e.activity : KIND_ICONS[e.kind];
}

// ---- Training details (sets, duration, distance, effort) ----

interface SetDraft {
  key: string;
  type: SetType;
  /** Reps, seconds or metres, by the exercise's measuredBy. */
  reps: string;
  load: string;
  effort: string;
  /** Bodyweight-plus-added exercises: zero added load, recorded explicitly. A blank load stays unknown. */
  bodyweight: boolean;
  target?: SetTarget;
}

interface ExerciseDraft {
  key: string;
  exerciseId: string;
  sets: SetDraft[];
  target?: ExerciseTarget;
}

interface TrainingDraft {
  duration: string;
  distance: string;
  effort: string;
  exercises: ExerciseDraft[];
}

// Bodyweight is chosen by default unless the set target adds load.
const emptySet = (type: SetType = "working", target?: SetTarget): SetDraft => ({ key: uid("set"), type, reps: "", load: "", effort: "", bodyweight: !target?.load, target });

/** Prefill exercises and set rows from the plan, never actual values. */
function trainingDraft(entry: Extract<Entry, { kind: "training" }> | undefined, work: Work | undefined): TrainingDraft {
  const targets = work?.kind === "strength" ? work.exercises : [];
  if (entry) {
    const exercises: ExerciseDraft[] = entry.exercises.map((e) => {
      const target = targets.find((t) => t.exerciseId === e.exerciseId);
      return {
        key: uid("ex"),
        exerciseId: e.exerciseId,
        target,
        sets: e.sets.map((s, i) => ({ key: uid("set"), type: s.type, reps: str(s.reps ?? s.durationSec ?? s.distanceM), load: str(s.load), effort: str(s.effort), bodyweight: s.load === 0, target: target?.sets[i] })),
      };
    });
    for (const t of targets) {
      if (!exercises.some((e) => e.exerciseId === t.exerciseId)) exercises.push({ key: uid("ex"), exerciseId: t.exerciseId, sets: [], target: t });
    }
    return { duration: str(entry.durationMin), distance: str(entry.distanceMi), effort: str(entry.effort), exercises };
  }
  return {
    duration: "",
    distance: "",
    effort: "",
    exercises: targets.map((t) => ({ key: uid("ex"), exerciseId: t.exerciseId, target: t, sets: t.sets.map((s) => emptySet(s.type, s)) })),
  };
}

type TrainingDetails = { durationMin?: number; distanceMi?: number; effort?: number; exercises: RecordedExercise[] };

const validEffort = (n: number | undefined | "invalid") => n !== "invalid" && (n === undefined || (n >= 1 && n <= 10));

function parseTraining(d: TrainingDraft, library: Exercise[]): TrainingDetails | string {
  const durationMin = parseAmount(d.duration);
  const distanceMi = parseAmount(d.distance);
  const effort = parseAmount(d.effort);
  if (durationMin === "invalid" || distanceMi === "invalid") return "Duration and distance must be zero or more.";
  if (effort === "invalid" || !validEffort(effort)) return "Effort is from 1 to 10.";
  const exercises: RecordedExercise[] = [];
  for (const e of d.exercises) {
    const name = exerciseName(library, e.exerciseId);
    const exercise = library.find((x) => x.id === e.exerciseId);
    const bodyweightExercise = exercise?.loadConvention === "bodyweight";
    const by = exercise?.measuredBy ?? "reps";
    const sets: RecordedSet[] = [];
    for (const s of e.sets) {
      const bodyweight = bodyweightExercise && s.bodyweight;
      const reps = parseAmount(s.reps);
      const load = bodyweight ? undefined : parseAmount(s.load);
      const rpe = parseAmount(s.effort);
      if (reps === "invalid" || load === "invalid") return `Check the numbers for ${name}.`;
      if (rpe === "invalid" || !validEffort(rpe)) return `Effort (RPE) for ${name} is from 1 to 10.`;
      // Bodyweight on its own isn't a typed value, so a set with nothing else stays out.
      if (reps !== undefined || load !== undefined || rpe !== undefined)
        sets.push({
          type: s.type,
          reps: by === "reps" ? reps : undefined,
          durationSec: by === "time" ? reps : undefined,
          distanceM: by === "distance" ? reps : undefined,
          load: bodyweight ? 0 : load,
          effort: rpe,
        });
    }
    if (sets.length > 0) exercises.push({ exerciseId: e.exerciseId, sets });
  }
  return { durationMin, distanceMi, effort, exercises };
}

function ExerciseSelect({ value, onChange, label }: { value: string; onChange: (id: string) => void; label: string }) {
  const { state, open } = useApp();
  return (
    <select
      className={`${inputClass} font-semibold`}
      value={value}
      aria-label={label}
      onChange={(e) => (e.target.value === "__new" ? open({ kind: "exercises" }) : onChange(e.target.value))}
    >
      {state.exercises.map((x) => (
        <option key={x.id} value={x.id}>
          {x.name}
        </option>
      ))}
      <option value="__new">+ Add to your exercise library…</option>
    </select>
  );
}

function TrainingEditor({ draft, onChange, strength }: { draft: TrainingDraft; onChange: (d: TrainingDraft) => void; strength: boolean }) {
  const { state, today } = useApp();
  const updateExercise = (key: string, f: (e: ExerciseDraft) => ExerciseDraft) =>
    onChange({ ...draft, exercises: draft.exercises.map((e) => (e.key === key ? f(e) : e)) });
  const updateSet = (ex: string, set: string, patch: Partial<SetDraft>) =>
    updateExercise(ex, (x) => ({ ...x, sets: x.sets.map((y) => (y.key === set ? { ...y, ...patch } : y)) }));
  return (
    <div className="space-y-4">
      <div className={`grid gap-3 ${strength ? "grid-cols-2" : "grid-cols-3"}`}>
        <Field label="Minutes">
          <input className={inputClass} inputMode="decimal" value={draft.duration} placeholder="—" onChange={(e) => onChange({ ...draft, duration: e.target.value })} />
        </Field>
        {!strength && (
          <Field label="Miles">
            <input className={inputClass} inputMode="decimal" value={draft.distance} placeholder="—" onChange={(e) => onChange({ ...draft, distance: e.target.value })} />
          </Field>
        )}
        <Field label="Effort 1–10">
          <input className={inputClass} inputMode="numeric" value={draft.effort} placeholder="optional" onChange={(e) => onChange({ ...draft, effort: e.target.value })} />
        </Field>
      </div>
      {strength && (
        <div className="space-y-3">
          {draft.exercises.map((e) => {
            const ex = state.exercises.find((x) => x.id === e.exerciseId);
            const e1rm = recentOneRepMax(state, e.exerciseId, today);
            let working = 0;
            return (
              <div key={e.key} className="rounded-2xl bg-cream p-3">
                <div className="flex items-center gap-2">
                  <ExerciseSelect value={e.exerciseId} label="Exercise" onChange={(id) => updateExercise(e.key, (x) => ({ ...x, exerciseId: id }))} />
                  {e.target?.superset && <Pill tone="sage">Superset {e.target.superset}</Pill>}
                </div>
                <p className="mt-1 text-xs text-muted">
                  {ex?.measuredBy === "time" ? "Seconds, then load" : ex?.measuredBy === "distance" ? "Metres, then load" : "Reps, then load"} in {ex?.unit ?? "lb"}
                  {ex?.loadConvention === "perHand" && ", per hand"}
                  {ex?.loadConvention === "bodyweight" && ", added to bodyweight"}
                </p>
                {e.target && (
                  <div className="mt-1 text-xs text-muted">
                    <p className="font-medium">Planned</p>
                    {describeSets(e.target, ex, e1rm).map((line) => (
                      <p key={line}>{line}</p>
                    ))}
                  </div>
                )}
                <ol className="mt-2 space-y-2">
                  {e.sets.map((s) => {
                    if (s.type === "working") working += 1;
                    const n = working;
                    const label = s.type === "warmup" ? "W" : String(n);
                    const loadPh = s.target?.load
                      ? s.target.load.kind === "absolute"
                        ? String(s.target.load.value)
                        : e1rm !== undefined
                          ? String(Math.round((e1rm * s.target.load.value) / 100 / 5) * 5)
                          : `${s.target.load.value}%`
                      : "load";
                    return (
                      <li
                        key={s.key}
                        className={`grid items-center gap-1.5 ${ex?.loadConvention === "bodyweight" ? "grid-cols-[2.75rem_1fr_auto_1.6fr_1fr_2.75rem]" : "grid-cols-[2.75rem_1fr_auto_1fr_1fr_2.75rem]"}`}
                      >
                        <button
                          type="button"
                          className={`grid size-11 shrink-0 place-items-center rounded-xl text-xs font-semibold ${s.type === "warmup" ? "bg-honey-soft text-honey" : "bg-card text-muted"}`}
                          aria-label={`Set type: ${s.type === "warmup" ? "warm-up" : "working"}. Tap to switch.`}
                          onClick={() => updateSet(e.key, s.key, { type: s.type === "warmup" ? "working" : "warmup" })}
                        >
                          {label}
                        </button>
                        <input
                          className={`${inputClass} px-2`}
                          inputMode="numeric"
                          value={s.reps}
                          placeholder={s.target ? targetAmount(s.target, ex).replace(/ [sm]$/, "") : ex?.measuredBy === "time" ? "s" : ex?.measuredBy === "distance" ? "m" : "reps"}
                          aria-label={`${ex?.name} set ${label} ${ex?.measuredBy === "time" ? "seconds" : ex?.measuredBy === "distance" ? "metres" : "reps"}`}
                          onChange={(ev) => updateSet(e.key, s.key, { reps: ev.target.value })}
                        />
                        <span className="text-xs text-muted">×</span>
                        {ex?.loadConvention === "bodyweight" && s.bodyweight ? (
                          <button
                            type="button"
                            aria-pressed="true"
                            aria-label={`${ex.name} set ${label}: bodyweight. Tap to add load.`}
                            className="min-h-11 min-w-0 rounded-xl border border-pine bg-pine-soft px-1 text-xs font-semibold text-pine-strong"
                            onClick={() => updateSet(e.key, s.key, { bodyweight: false, load: "" })}
                          >
                            Bodyweight
                          </button>
                        ) : (
                          <span className="flex min-w-0 gap-1">
                            {ex?.loadConvention === "bodyweight" && (
                              <button
                                type="button"
                                aria-pressed="false"
                                aria-label={`${ex.name} set ${label}: bodyweight`}
                                className="min-h-11 shrink-0 rounded-xl border border-line-strong bg-card px-1.5 text-2xs font-semibold text-muted hover:bg-cream"
                                onClick={() => updateSet(e.key, s.key, { bodyweight: true, load: "" })}
                              >
                                BW
                              </button>
                            )}
                            <input
                              className={`${inputClass} min-w-0 px-2`}
                              inputMode="decimal"
                              value={s.load}
                              placeholder={ex?.loadConvention === "bodyweight" && loadPh === "load" ? "+" : loadPh}
                              aria-label={`${ex?.name} set ${label} load in ${ex?.unit ?? "lb"}${ex?.loadConvention === "bodyweight" ? ", added" : ""}`}
                              onChange={(ev) => updateSet(e.key, s.key, { load: ev.target.value })}
                            />
                          </span>
                        )}
                        {s.type === "warmup" ? (
                          <span />
                        ) : (
                          <input
                            className={`${inputClass} px-2`}
                            inputMode="numeric"
                            value={s.effort}
                            placeholder="RPE"
                            aria-label={`${ex?.name} set ${label} effort (RPE), optional`}
                            onChange={(ev) => updateSet(e.key, s.key, { effort: ev.target.value })}
                          />
                        )}
                        <button
                          type="button"
                          className="grid size-11 place-items-center rounded-full text-muted hover:bg-line hover:text-ink"
                          aria-label={`Remove ${ex?.name} set ${label}`}
                          onClick={() => updateExercise(e.key, (x) => ({ ...x, sets: x.sets.filter((y) => y.key !== s.key) }))}
                        >
                          <Icon name="close" className="size-4" />
                        </button>
                      </li>
                    );
                  })}
                </ol>
                <div className="mt-1 flex gap-1">
                  <Button variant="ghost" className="-ml-2" onClick={() => updateExercise(e.key, (x) => ({ ...x, sets: [...x.sets, emptySet()] }))}>
                    <Icon name="plus" className="size-4" /> Add set
                  </Button>
                  <Button variant="ghost" onClick={() => updateExercise(e.key, (x) => ({ ...x, sets: [emptySet("warmup"), ...x.sets] }))}>
                    <Icon name="plus" className="size-4" /> Warm-up
                  </Button>
                </div>
              </div>
            );
          })}
          <Button
            className="w-full"
            onClick={() => onChange({ ...draft, exercises: [...draft.exercises, { key: uid("ex"), exerciseId: state.exercises[0]?.id ?? "", sets: [emptySet()] }] })}
          >
            <Icon name="plus" className="size-4" /> Add exercise
          </Button>
          <p className="text-xs text-muted">
            Placeholders show the plan. Only what you type is recorded; blank sets are left out. W marks a warm-up set, which never counts toward records or progression. Effort
            (RPE) is optional.
          </p>
        </div>
      )}
    </div>
  );
}

// ---- Set targets, shared by workout templates and planned workouts ----

interface SetTargetDraft {
  key: string;
  type: SetType;
  /** Reps, seconds or metres, by the exercise's measuredBy. */
  reps: string;
  load: string;
  rest: string;
}

export interface TargetDraft {
  key: string;
  exerciseId: string;
  superset: string;
  progression: string;
  sets: SetTargetDraft[];
}

const setTargetDraft = (s: SetTarget): SetTargetDraft => ({ key: uid("st"), type: s.type, reps: amountText(s), load: loadText(s.load), rest: str(s.restSec) });

export function targetDrafts(work: Work | undefined): TargetDraft[] {
  if (work?.kind !== "strength") return [];
  return work.exercises.map((e) => ({ key: uid("t"), exerciseId: e.exerciseId, superset: e.superset ?? "", progression: e.progression ?? "", sets: e.sets.map(setTargetDraft) }));
}

export function parseTargets(drafts: TargetDraft[], library: Exercise[]): ExerciseTarget[] | string {
  const out: ExerciseTarget[] = [];
  for (const d of drafts) {
    const name = exerciseName(library, d.exerciseId);
    const by = library.find((x) => x.id === d.exerciseId)?.measuredBy ?? "reps";
    const sets: SetTarget[] = [];
    for (const s of d.sets) {
      const load = parseLoad(s.load);
      const rest = parseAmount(s.rest);
      if (load === null) return `Load for ${name}: a weight such as 135${by === "reps" ? ", or a percentage such as 75%" : ""}.`;
      // Percentage loads come from the estimated one-rep max, which only reps exercises have.
      if (load?.kind === "percent" && by !== "reps") return `Load for ${name}: a weight such as 20. Percentages are for exercises measured by reps.`;
      if (rest === "invalid") return `Rest for ${name} is in seconds.`;
      if (by === "reps") {
        const reps = parseReps(s.reps);
        if (!reps) return `Reps for ${name}: a number, a range such as 8-12, or AMRAP.`;
        sets.push({ type: s.type, reps, load, restSec: rest });
      } else {
        const amount = parseWhole(s.reps);
        if (amount === null) return `${by === "time" ? "Seconds" : "Metres"} for ${name}: a whole number, such as ${by === "time" ? "45" : "40"}.`;
        sets.push({ type: s.type, ...(by === "time" ? { durationSec: amount } : { distanceM: amount }), load, restSec: rest });
      }
    }
    if (sets.length === 0) return `Give ${name} at least one set.`;
    out.push({ exerciseId: d.exerciseId, sets, superset: d.superset || undefined, progression: d.progression.trim() || undefined });
  }
  return out;
}

const blankSetTarget = (type: SetType = "working"): SetTargetDraft => ({ key: uid("st"), type, reps: type === "warmup" ? "5" : "8-12", load: "", rest: type === "warmup" ? "60" : "120" });

export function TargetsEditor({ targets, onChange }: { targets: TargetDraft[]; onChange: (t: TargetDraft[]) => void }) {
  const { state, today } = useApp();
  const update = (key: string, f: (t: TargetDraft) => TargetDraft) => onChange(targets.map((t) => (t.key === key ? f(t) : t)));
  const updateSet = (t: string, s: string, patch: Partial<SetTargetDraft>) => update(t, (x) => ({ ...x, sets: x.sets.map((y) => (y.key === s ? { ...y, ...patch } : y)) }));
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium">Exercises and set targets</p>
      <p className="text-xs text-muted">
        Reps: 5, a range such as 8-12, or AMRAP; or seconds or metres for exercises measured by time or distance. Load: 135, or for reps exercises 75% of the estimated one-rep max. Rest in seconds, after the set.
      </p>
      {targets.map((x) => {
        const ex = state.exercises.find((e) => e.id === x.exerciseId);
        const e1rm = recentOneRepMax(state, x.exerciseId, today);
        let working = 0;
        return (
          <div key={x.key} className="space-y-2 rounded-2xl bg-cream p-3">
            <div className="flex gap-2">
              <ExerciseSelect
                value={x.exerciseId}
                label="Exercise"
                onChange={(id) =>
                  update(x.key, (t) => {
                    // Reps, seconds and metres don't carry over between exercises measured differently.
                    const same = state.exercises.find((e) => e.id === id)?.measuredBy === ex?.measuredBy;
                    return { ...t, exerciseId: id, sets: same ? t.sets : t.sets.map((y) => ({ ...y, reps: "" })) };
                  })
                }
              />
              <select className={`${inputClass} w-24 px-2`} value={x.superset} aria-label={`Superset group for ${ex?.name}`} onChange={(e) => update(x.key, (t) => ({ ...t, superset: e.target.value }))}>
                <option value="">Solo</option>
                {["A", "B", "C"].map((g) => (
                  <option key={g} value={g}>
                    Superset {g}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-line"
                aria-label={`Remove ${ex?.name ?? "exercise"}`}
                onClick={() => onChange(targets.filter((y) => y.key !== x.key))}
              >
                <Icon name="close" className="size-4" />
              </button>
            </div>
            {e1rm !== undefined && <p className="text-xs text-muted">Estimated one-rep max {e1rm} {ex?.unit}, from working sets in the last {RECENT_WEEKS} weeks.</p>}
            <div className="grid grid-cols-[2.75rem_1fr_1fr_4.5rem_2.75rem] gap-1.5 text-2xs font-medium text-muted" aria-hidden="true">
              <span>Set</span>
              <span>{ex?.measuredBy === "time" ? "Seconds" : ex?.measuredBy === "distance" ? "Metres" : "Reps"}</span>
              <span>Load ({ex?.loadConvention === "perHand" ? `${ex.unit} per hand` : ex?.loadConvention === "bodyweight" ? `+${ex.unit}` : (ex?.unit ?? "lb")})</span>
              <span>Rest s</span>
            </div>
            <ol className="space-y-1.5">
              {x.sets.map((s) => {
                if (s.type === "working") working += 1;
                const label = s.type === "warmup" ? "W" : String(working);
                return (
                  <li key={s.key} className="grid grid-cols-[2.75rem_1fr_1fr_4.5rem_2.75rem] items-center gap-1.5">
                    <button
                      type="button"
                      className={`grid size-11 shrink-0 place-items-center rounded-xl text-xs font-semibold ${s.type === "warmup" ? "bg-honey-soft text-honey" : "bg-card text-muted"}`}
                      aria-label={`Set type: ${s.type === "warmup" ? "warm-up" : "working"}. Tap to switch.`}
                      onClick={() => updateSet(x.key, s.key, { type: s.type === "warmup" ? "working" : "warmup" })}
                    >
                      {label}
                    </button>
                    <input
                      className={`${inputClass} px-2`}
                      value={s.reps}
                      aria-label={`${ex?.name} set ${label} ${ex?.measuredBy === "time" ? "seconds" : ex?.measuredBy === "distance" ? "metres" : "reps"}`}
                      placeholder={ex?.measuredBy === "time" ? "s" : ex?.measuredBy === "distance" ? "m" : "reps"}
                      onChange={(e) => updateSet(x.key, s.key, { reps: e.target.value })}
                    />
                    <input className={`${inputClass} px-2`} value={s.load} aria-label={`${ex?.name} set ${label} load`} placeholder="load" onChange={(e) => updateSet(x.key, s.key, { load: e.target.value })} />
                    <input
                      className={`${inputClass} px-2`}
                      inputMode="numeric"
                      value={s.rest}
                      aria-label={`${ex?.name} set ${label} rest in seconds`}
                      placeholder="rest s"
                      onChange={(e) => updateSet(x.key, s.key, { rest: e.target.value })}
                    />
                    <button
                      type="button"
                      className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-line"
                      aria-label={`Remove ${ex?.name} set ${label}`}
                      onClick={() => update(x.key, (t) => ({ ...t, sets: t.sets.filter((y) => y.key !== s.key) }))}
                    >
                      <Icon name="close" className="size-4" />
                    </button>
                  </li>
                );
              })}
            </ol>
            <div className="flex gap-1">
              <Button
                variant="ghost"
                className="-ml-2"
                onClick={() => update(x.key, (t) => ({ ...t, sets: [...t.sets, t.sets.length ? { ...t.sets[t.sets.length - 1], key: uid("st") } : blankSetTarget()] }))}
              >
                <Icon name="plus" className="size-4" /> Add set
              </Button>
              <Button variant="ghost" onClick={() => update(x.key, (t) => ({ ...t, sets: [blankSetTarget("warmup"), ...t.sets] }))}>
                <Icon name="plus" className="size-4" /> Warm-up
              </Button>
            </div>
            <input
              className={inputClass}
              value={x.progression}
              aria-label={`Progression rule for ${ex?.name}`}
              placeholder="Progression rule (optional), e.g. add 5 lb when all sets hit reps"
              onChange={(e) => update(x.key, (t) => ({ ...t, progression: e.target.value }))}
            />
          </div>
        );
      })}
      <Button
        variant="ghost"
        onClick={() =>
          onChange([
            ...targets,
            { key: uid("t"), exerciseId: state.exercises[0]?.id ?? "", superset: "", progression: "", sets: [blankSetTarget(), blankSetTarget(), blankSetTarget()] },
          ])
        }
      >
        <Icon name="plus" className="size-4" /> Add exercise
      </Button>
    </div>
  );
}

/** Read-only set targets, as on a planned workout card. */
export function TargetsList({ work }: { work: Extract<Work, { kind: "strength" }> }) {
  const { state, today } = useApp();
  return (
    <ul className="divide-y divide-line rounded-2xl border border-dashed border-line-strong">
      {work.exercises.map((t, i) => {
        const ex = state.exercises.find((e) => e.id === t.exerciseId);
        return (
          <li key={`${t.exerciseId}-${i}`} className="px-3 py-2 text-sm">
            <p className="flex items-center gap-1.5 font-medium">
              {ex?.name ?? "Unknown exercise"}
              {t.superset && <Pill tone="sage">Superset {t.superset}</Pill>}
            </p>
            {describeSets(t, ex, recentOneRepMax(state, t.exerciseId, today)).map((line) => (
              <p key={line} className="text-muted tabular-nums">
                {line}
              </p>
            ))}
            {t.progression && <p className="text-xs text-faint">Progression: {t.progression}</p>}
          </li>
        );
      })}
    </ul>
  );
}

// ---- Meals: portions and the simulated agent ----

interface PortionDraft {
  key: string;
  food: string;
  amount: string;
  nutrition: Record<Nutrient, string>;
  labels: FoodLabel[];
  estimated: boolean;
}

function portionDraft(p: Portion): PortionDraft {
  return {
    key: uid("portion"),
    food: p.food,
    amount: p.amount,
    nutrition: { calories: str(p.calories), protein: str(p.protein), carbs: str(p.carbs), fat: str(p.fat) },
    labels: [...p.labels],
    estimated: p.estimated ?? false,
  };
}

const emptyPortion = (): PortionDraft => portionDraft({ food: "", amount: "", labels: [] });

function parsePortion(d: PortionDraft): Portion | "invalid" | null {
  if (!d.food.trim()) return null;
  const portion: Portion = { food: d.food.trim(), amount: d.amount.trim(), labels: d.labels, estimated: d.estimated || undefined };
  for (const { id } of NUTRIENTS) {
    const v = parseAmount(d.nutrition[id]);
    if (v === "invalid") return "invalid";
    portion[id] = v;
  }
  return portion;
}

function parsePortions(drafts: PortionDraft[]): Portion[] | string {
  const out: Portion[] = [];
  for (const d of drafts) {
    const p = parsePortion(d);
    if (p === "invalid") return `Check the numbers for ${d.food || "a portion"}.`;
    if (p) out.push(p);
  }
  return out;
}

export function nutritionSummary(values: Partial<Record<Nutrient, number>>, estimated: Nutrient[], incomplete: Nutrient[] = []): string {
  const parts = NUTRIENTS.filter((n) => values[n.id] !== undefined).map(
    (n) => `${estimated.includes(n.id) ? "≈ " : ""}${values[n.id]?.toLocaleString()}${incomplete.includes(n.id) ? "+" : ""}${n.id === "calories" ? " kcal" : ` g ${n.label.toLowerCase()}`}`,
  );
  return parts.join(" · ");
}

function PortionsEditor({ portions, onChange }: { portions: PortionDraft[]; onChange: (p: PortionDraft[]) => void }) {
  const update = (key: string, f: (p: PortionDraft) => PortionDraft) => onChange(portions.map((p) => (p.key === key ? f(p) : p)));
  const parsed = portions.map(parsePortion).filter((p): p is Portion => p !== null && p !== "invalid");
  const totals = portionsNutrition(parsed);
  return (
    <div className="space-y-2">
      {portions.map((p) => (
        <div key={p.key} className="space-y-2 rounded-2xl bg-cream p-3">
          <div className="flex gap-2">
            <input className={`${inputClass} font-semibold`} value={p.food} placeholder="Food" aria-label="Food" onChange={(e) => update(p.key, (x) => ({ ...x, food: e.target.value }))} />
            <input
              className={`${inputClass} w-32`}
              value={p.amount}
              placeholder="Amount"
              aria-label={`Amount of ${p.food || "food"}`}
              onChange={(e) => update(p.key, (x) => ({ ...x, amount: e.target.value }))}
            />
            <button
              type="button"
              className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-line"
              aria-label={`Remove ${p.food || "portion"}`}
              onClick={() => onChange(portions.filter((x) => x.key !== p.key))}
            >
              <Icon name="close" className="size-4" />
            </button>
          </div>
          <div className="grid grid-cols-4 gap-2">
            {NUTRIENTS.map((n) => (
              <label key={n.id} className="block">
                <span className="mb-0.5 block text-2xs font-medium text-muted">
                  {p.estimated && p.nutrition[n.id] !== "" ? "≈ " : ""}
                  {n.label}
                  {n.id !== "calories" && " (g)"}
                </span>
                <input
                  className={`${inputClass} px-2`}
                  inputMode="decimal"
                  value={p.nutrition[n.id]}
                  placeholder="—"
                  // Setting a value yourself makes the portion yours, not an estimate.
                  onChange={(e) => update(p.key, (x) => ({ ...x, estimated: false, nutrition: { ...x.nutrition, [n.id]: e.target.value } }))}
                />
              </label>
            ))}
          </div>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label={`Food labels for ${p.food || "portion"}`}>
            {FOOD_LABELS.map((l) => {
              const on = p.labels.includes(l.id);
              return (
                <button
                  key={l.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => update(p.key, (x) => ({ ...x, labels: on ? x.labels.filter((y) => y !== l.id) : [...x.labels, l.id] }))}
                  className={`tap-44 min-h-9 rounded-full px-2.5 text-xs font-semibold ${on ? "bg-pine text-white" : "bg-card text-muted hover:text-ink"}`}
                >
                  {l.label}
                </button>
              );
            })}
          </div>
        </div>
      ))}
      <Button variant="ghost" className="-ml-2" onClick={() => onChange([...portions, emptyPortion()])}>
        <Icon name="plus" className="size-4" /> Add portion
      </Button>
      {parsed.length > 0 && (
        <p className="rounded-xl bg-pine-soft px-3 py-2 text-sm text-pine-strong">
          Adds up to {nutritionSummary(totals.values, totals.estimated, totals.incomplete) || "nothing known yet"}
        </p>
      )}
    </div>
  );
}

/** The agent fills in portions from the description, using the same engine as the conversation. */
function AgentAssist({ description, onPortions }: { description: string; onPortions: (r: Extract<AgentReply, { kind: "portions" }>) => void }) {
  const { state } = useApp();
  const [question, setQuestion] = useState<Extract<AgentReply, { kind: "question" }> | null>(null);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [note, setNote] = useState<string | null>(null);
  const ask = (given: Record<string, number>) => {
    const reply = estimateMeal(state, description, given);
    if (reply.kind === "question") {
      setQuestion(reply);
      setNote(null);
      return;
    }
    setQuestion(null);
    setNote(reply.note);
    onPortions(reply);
  };
  return (
    <div className="space-y-2">
      <Button className="w-full border border-plum-soft bg-card text-plum hover:bg-plum-soft" disabled={!description.trim()} onClick={() => ask({})}>
        <Icon name="spark" className="size-4" /> Fill in portions with the built-in agent
      </Button>
      {question && (
        <ClarifyingQuestion
          question={question.question}
          options={question.options}
          onAnswer={(i) => {
            const next = { ...answers, [question.key]: question.options[i].factor };
            setAnswers(next);
            ask(next);
          }}
        />
      )}
      {note && <Notice tone="plum">{note}</Notice>}
    </div>
  );
}

// ---- Add or edit an entry ----

/** A comma-separated list, such as a usual meal's aliases. */
function parseList(text: string): string[] {
  return [...new Set(text.split(",").map((t) => t.trim().toLowerCase()).filter(Boolean))];
}

export function EntrySheet({
  date: initialDate,
  entryKind,
  entryId,
  measurement,
  onClose,
}: { date: string; entryKind?: EntryKind; entryId?: string; measurement?: MeasurementName; onClose: () => void }) {
  const { state, today, dispatch, toast, showConversation } = useApp();
  const offerRest = useRestOffer();
  const existing = state.entries.find((e) => e.id === entryId);
  const fromTurn = existing ? turnForEntry(state, existing.id) : undefined;
  const [kind, setKind] = useState<EntryKind>(existing?.kind ?? entryKind ?? "drink");
  const [date, setDate] = useState(existing?.date ?? initialDate);
  const [time, setTime] = useState(existing?.time ?? "");
  const [note, setNote] = useState(existing?.note ?? "");
  // Per-kind fields, kept as strings so blank stays distinct from zero.
  const initialName = existing ? (existing.kind === "reflection" || existing.kind === "measurement" ? "" : entryTitle(existing)) : kind === "drink" ? "Water" : "";
  const [name, setName] = useState(initialName);
  const [calories, setCalories] = useState(existing && (existing.kind === "meal" || existing.kind === "drink") ? str(existing.calories) : "");
  const [protein, setProtein] = useState(existing?.kind === "meal" ? str(existing.protein) : "");
  const [portions, setPortions] = useState<PortionDraft[]>(existing?.kind === "meal" ? existing.portions.map(portionDraft) : []);
  const [usualMealId, setUsualMealId] = useState(existing?.kind === "meal" ? existing.usualMealId : undefined);
  const [byAgent, setByAgent] = useState(false);
  const [remember, setRemember] = useState(false);
  const [volume, setVolume] = useState(existing?.kind === "drink" ? str(existing.volumeMl) : "");
  const [activity, setActivity] = useState<Activity>(existing?.kind === "training" ? existing.activity : "walk");
  const [training, setTraining] = useState<TrainingDraft>(() => trainingDraft(existing?.kind === "training" ? existing : undefined, undefined));
  const [measure, setMeasure] = useState<MeasurementName>(existing?.kind === "measurement" ? existing.name : (measurement ?? "weight"));
  const [value, setValue] = useState(existing?.kind === "measurement" ? str(existing.value) : "");
  const [ratings, setRatings] = useState<Partial<Record<RatingName, number>>>(existing?.kind === "reflection" ? existing.ratings : {});
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const estimates = existing?.estimates ?? [];
  const est = (field: string) => (estimates.includes(field) ? " ≈" : "");

  const switchKind = (k: EntryKind) => {
    setKind(k);
    setError(null);
    if (k === "drink" && !name) setName("Water");
    if (k !== "drink" && name === "Water") setName("");
  };

  const save = () => {
    if (date > today) return setError("Entries are for things that already happened.");
    const base = { date, time: time || undefined, source: existing?.source ?? ("you" as const), note: note.trim() || undefined };
    // A field the person typed over stops being an estimate.
    const remaining = (now: Record<string, string>, before: Record<string, string | undefined>) => {
      const left = estimates.filter((f) => now[f] === undefined || now[f] === before[f]);
      return left.length ? left : undefined;
    };
    let entry: EntryInput;
    switch (kind) {
      case "drink": {
        const v = parseAmount(volume);
        const c = parseAmount(calories);
        if (!name.trim()) return setError("What did you drink?");
        if (v === "invalid" || c === "invalid") return setError("Amounts must be zero or more.");
        const before = existing?.kind === "drink" ? { volumeMl: str(existing.volumeMl), calories: str(existing.calories) } : {};
        entry = { ...base, kind, what: name.trim(), volumeMl: v, calories: c, estimates: remaining({ volumeMl: volume, calories }, before) };
        break;
      }
      case "meal": {
        if (!name.trim()) return setError("Describe the meal in a few words.");
        // The agent recorded it if it filled in the portions; editing them later keeps that source.
        const source = existing?.source ?? (byAgent ? "agent" : "you");
        const parts = parsePortions(portions);
        if (typeof parts === "string") return setError(parts);
        if (parts.length > 0) {
          entry = { ...base, source, kind, description: name.trim(), portions: parts, usualMealId };
          if (remember) {
            // The agent's estimates stay marked ≈ in the usual meal, and in meals recorded from it, until you edit them.
            const usual: UsualMeal = { id: uid("um"), name: name.trim(), aliases: [name.trim().toLowerCase()], portions: structuredClone(parts) };
            dispatch({ type: "saveUsualMeal", meal: usual });
          }
          break;
        }
        const c = parseAmount(calories);
        const p = parseAmount(protein);
        if (c === "invalid" || p === "invalid") return setError("Amounts must be zero or more.");
        const before = existing?.kind === "meal" ? { calories: str(existing.calories), protein: str(existing.protein) } : {};
        entry = { ...base, source, kind, description: name.trim(), portions: [], calories: c, protein: p, estimates: remaining({ calories, protein }, before) };
        break;
      }
      case "training": {
        if (!name.trim()) return setError("Name the session, like “Evening walk”.");
        const details = parseTraining(training, state.exercises);
        if (typeof details === "string") return setError(details);
        const before = existing?.kind === "training" ? { durationMin: str(existing.durationMin) } : {};
        entry = { ...base, kind, name: name.trim(), activity, ...details, estimates: remaining({ durationMin: training.duration }, before) };
        break;
      }
      case "measurement": {
        const v = parseAmount(value);
        if (v === undefined || v === "invalid") return setError("Enter the number you measured.");
        entry = { ...base, kind, name: measure, value: v };
        break;
      }
      case "reflection":
        if (Object.keys(ratings).length === 0 && !note.trim()) return setError("Rate at least one thing, or write a note.");
        entry = { ...base, kind, ratings };
        break;
    }
    const id = existing?.id ?? uid("e");
    dispatch({ type: "saveEntry", id, entry });
    const linked = state.plans.some((p) => p.outcome?.entryId === id);
    if (entry.kind === "training" && !linked && offerRest(id, entry.date)) return onClose();
    toast({ message: existing ? "Entry updated" : `${ENTRY_KINDS.find((k) => k.id === kind)?.label} added to the log` });
    onClose();
  };

  const placeholders = { drink: "Water", meal: "Chicken burrito bowl, extra rice", training: "Evening walk" } as const;
  const nameLabels = { drink: "What", meal: "What you ate", training: "Name" } as const;

  return (
    <Sheet
      title={existing ? "Edit entry" : "Add to the log"}
      onClose={onClose}
      footer={
        <>
          {existing && (
            <Button
              variant="danger"
              onClick={() => {
                if (!confirmDelete) return setConfirmDelete(true);
                dispatch({ type: "deleteEntry", id: existing.id });
                toast({ message: "Entry deleted" });
                onClose();
              }}
            >
              {confirmDelete ? "Yes, delete it" : "Delete"}
            </Button>
          )}
          <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {existing ? (
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
            <span>Recorded by {existing.source === "you" ? "you" : existing.source === "agent" ? `${agentLabel(existing.agent)}, for you` : "your phone"}</span>
            <SourceBadge source={existing.source} agent={existing.agent} />
            {fromTurn && (
              <button type="button" className="font-semibold text-plum underline-offset-2 hover:underline" onClick={() => showConversation(fromTurn.id)}>
                See the conversation
              </button>
            )}
          </div>
        ) : (
          <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="group" aria-label="Entry kind">
            {ENTRY_KINDS.map((k) => (
              <button
                key={k.id}
                type="button"
                aria-pressed={kind === k.id}
                onClick={() => switchKind(k.id)}
                className={`flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl border px-3 text-sm font-semibold ${kind === k.id ? "border-pine bg-pine-soft text-pine-strong" : "border-line-strong bg-card hover:bg-cream"}`}
              >
                <Icon name={KIND_ICONS[k.id]} className="size-4" />
                {k.label}
              </button>
            ))}
          </div>
        )}
        {(estimates.length > 0 || portions.some((p) => p.estimated)) && (
          <Notice tone="plum">≈ marks values the agent estimated. Change one and it becomes your number.</Notice>
        )}

        {(kind === "drink" || kind === "meal" || kind === "training") && (
          <div className={kind === "training" ? "grid grid-cols-[1fr_8rem] gap-3" : ""}>
            <Field label={nameLabels[kind]}>
              <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder={placeholders[kind]} />
            </Field>
            {kind === "training" && (
              <Field label="Type">
                <ActivitySelect value={activity} onChange={setActivity} />
              </Field>
            )}
          </div>
        )}

        {kind === "drink" && (
          <>
            <div className="flex flex-wrap gap-2">
              {[250, 330, 500, 750].map((ml) => (
                <Button key={ml} className="min-h-11" aria-pressed={volume === String(ml)} onClick={() => setVolume(String(ml))}>
                  {ml} ml
                </Button>
              ))}
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label={`Amount (ml)${est("volumeMl")}`}>
                <input className={inputClass} inputMode="decimal" value={volume} placeholder="—" onChange={(e) => setVolume(e.target.value)} />
              </Field>
              <Field label={`Calories${est("calories")}`}>
                <input className={inputClass} inputMode="decimal" value={calories} placeholder="—" onChange={(e) => setCalories(e.target.value)} />
              </Field>
            </div>
          </>
        )}

        {kind === "meal" && (
          <>
            <AgentAssist
              description={name}
              onPortions={(r) => {
                setPortions(r.portions.map(portionDraft));
                setUsualMealId(r.usualMealId);
                setByAgent(true);
              }}
            />
            <div>
              <p className="mb-1.5 text-sm font-medium">Portions</p>
              {portions.length === 0 && <p className="mb-1 text-xs text-muted">No portions. Add them, let the agent fill them in, or just record totals below.</p>}
              <PortionsEditor portions={portions} onChange={setPortions} />
            </div>
            {portions.length === 0 && (
              <div className="grid grid-cols-2 gap-3">
                <Field label={`Total calories${est("calories")}`}>
                  <input className={inputClass} inputMode="decimal" value={calories} placeholder="—" onChange={(e) => setCalories(e.target.value)} />
                </Field>
                <Field label={`Total protein (g)${est("protein")}`}>
                  <input className={inputClass} inputMode="decimal" value={protein} placeholder="—" onChange={(e) => setProtein(e.target.value)} />
                </Field>
              </div>
            )}
            {usualMealId ? (
              <p className="text-xs text-muted">Usual meal: {state.usualMeals.find((u) => u.id === usualMealId)?.name ?? "no longer saved"}</p>
            ) : (
              portions.length > 0 && (
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="size-4 accent-pine" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
                  Remember as a usual meal, so the agent recognizes it next time
                </label>
              )
            )}
          </>
        )}

        {kind === "training" && <TrainingEditor draft={training} onChange={setTraining} strength={activity === "strength"} />}

        {kind === "measurement" && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="What">
              <select className={inputClass} value={measure} onChange={(e) => setMeasure(e.target.value as MeasurementName)}>
                {(Object.keys(MEASUREMENTS) as MeasurementName[]).map((m) => (
                  <option key={m} value={m}>
                    {MEASUREMENTS[m].label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label={`Value (${MEASUREMENTS[measure].unit})`}>
              <input
                className={inputClass}
                inputMode="decimal"
                value={value}
                // Your last weigh-in as a guide, never recorded unless you type it.
                placeholder={measure === "weight" ? (latestWeight(state)?.value.toString() ?? "") : ""}
                onChange={(e) => setValue(e.target.value)}
              />
            </Field>
          </div>
        )}

        {kind === "reflection" && (
          <div className="space-y-3">
            <p className="text-sm text-muted">How are you feeling? Rate what's useful and skip the rest.</p>
            {RATINGS.map((r) => (
              <fieldset key={r.id}>
                <legend className="mb-1 flex w-full justify-between text-sm">
                  <span className="font-medium">{r.label}</span>
                  <span className="text-xs text-muted">
                    1 {r.low} · 5 {r.high}
                  </span>
                </legend>
                <div className="grid grid-cols-5 gap-1.5">
                  {[1, 2, 3, 4, 5].map((n) => (
                    <button
                      key={n}
                      type="button"
                      aria-pressed={ratings[r.id] === n}
                      aria-label={`${r.label} ${n}`}
                      onClick={() =>
                        setRatings((prev) => {
                          const next = { ...prev };
                          if (next[r.id] === n) delete next[r.id];
                          else next[r.id] = n;
                          return next;
                        })
                      }
                      className={`min-h-11 rounded-xl border text-sm font-semibold ${ratings[r.id] === n ? "border-pine bg-pine text-white" : "border-line-strong bg-card hover:bg-cream"}`}
                    >
                      {n}
                    </button>
                  ))}
                </div>
              </fieldset>
            ))}
          </div>
        )}

        <div className="grid grid-cols-2 gap-3">
          <Field label="Date">
            <input type="date" className={inputClass} value={date} max={today} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="Time (optional)">
            <input type="time" className={inputClass} value={time} onChange={(e) => setTime(e.target.value)} />
          </Field>
        </div>
        <Field label={kind === "reflection" ? "Note" : "Note (optional)"}>
          <textarea className={`${inputClass} min-h-20 py-2`} value={note} onChange={(e) => setNote(e.target.value)} />
        </Field>
        {confirmDelete && <Notice tone="danger">Deleting removes this entry. A plan it fulfilled goes back to not recorded.</Notice>}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

// ---- Record what became of a plan item ----

const OUTCOME_ORDER: OutcomeKind[] = ["done", "partial", "skipped", "replaced"];
const REST_OUTCOMES: OutcomeKind[] = ["done", "replaced"];

export function RecordSheet({ planId, preset, onClose }: { planId: string; preset?: OutcomeKind; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const offerRest = useRestOffer();
  const plan = state.plans.find((p) => p.id === planId);
  const existing = state.entries.find((e) => e.id === plan?.outcome?.entryId);
  const wasReplaced = plan?.outcome?.kind === "replaced";

  const [kind, setKind] = useState<OutcomeKind>(preset ?? plan?.outcome?.kind ?? "done");
  const [date, setDate] = useState(existing?.date ?? (plan && plan.date <= today ? plan.date : today));
  const [note, setNote] = useState(existing?.note ?? "");
  const [reason, setReason] = useState(plan?.outcome?.reason ?? "");
  const [altName, setAltName] = useState(wasReplaced && existing ? entryTitle(existing) : "");
  const [altActivity, setAltActivity] = useState<Activity>(existing?.kind === "training" && wasReplaced ? existing.activity : "ride");
  const [training, setTraining] = useState<TrainingDraft>(() => trainingDraft(existing?.kind === "training" ? existing : undefined, wasReplaced ? undefined : plan?.work));
  const [error, setError] = useState<string | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);

  if (!plan) return null;
  const replaced = kind === "replaced";
  const activity = replaced ? altActivity : (plan.activity ?? "other");
  const discards = kind === "skipped" && existing !== undefined;
  const rest = plan.kind === "rest";
  // Rest is done, or something else (such as training) happened instead.
  const restDone = rest && kind === "done";
  // Training instead of planned rest stays in the log if the outcome is cleared.
  const confirmsClear = existing !== undefined && !rest;

  const save = () => {
    if (restDone) {
      dispatch({ type: "recordOutcome", planId: plan.id, kind });
      toast({ message: "Rest day: done" });
      return onClose();
    }
    if (kind === "skipped") {
      dispatch({ type: "recordOutcome", planId: plan.id, kind, reason: reason.trim() || undefined });
      toast({ message: discards ? "Marked skipped · its entry was removed" : "Marked skipped" });
      return onClose();
    }
    if (replaced && !altName.trim()) return setError("What happened instead?");
    if (date > today) return setError("Outcomes are for things that already happened.");
    const base = { date, source: "you" as const, note: note.trim() || undefined };
    // Plan items are planned workouts and planned rest; either way, what happened is training.
    const details = parseTraining(training, state.exercises);
    if (typeof details === "string") return setError(details);
    const entry: EntryInput = { ...base, kind: "training", name: replaced ? altName.trim() : plan.title, activity, ...details };
    const entryId = existing?.id ?? uid("e");
    const record: Action = { type: "recordOutcome", planId: plan.id, kind, entry, entryId };
    dispatch(record);
    // A recorded strength session is followed by the agent's suggestion for next time, as its own turn.
    if (!existing) suggestAfterSession(reducer(state, record), today, dispatch, entryId);
    // Training recorded for another plan item can fall on a date with planned rest.
    if (!rest && entry.kind === "training" && restOn(state.plans, entry.date)?.id !== plan.id && offerRest(entryId, entry.date)) return onClose();
    toast({ message: `${plan.title}: ${OUTCOME_LABELS[kind].toLowerCase()}` });
    onClose();
  };

  return (
    <Sheet
      title={plan.outcome ? "Edit outcome" : "How did it go?"}
      onClose={onClose}
      footer={
        <>
          {plan.outcome && (
            <Button
              variant="danger"
              onClick={() => {
                if (confirmsClear && !confirmClear) return setConfirmClear(true);
                dispatch({ type: "clearOutcome", planId: plan.id });
                toast({ message: "Outcome cleared · back to not recorded" });
                onClose();
              }}
            >
              {confirmClear ? "Yes, clear it" : "Clear outcome"}
            </Button>
          )}
          <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <div className="flex items-center gap-3 rounded-2xl bg-cream p-3">
          <KindBadge icon={plan.kind === "workout" ? (plan.activity ?? "other") : plan.kind} />
          <div className="min-w-0">
            <p className="font-semibold">{plan.title}</p>
            <p className="text-sm text-muted">
              Planned {shortDate(plan.date)}
              {plan.work && ` · ${summarizeWork(plan.work, state.exercises)}`}
            </p>
          </div>
        </div>
        {confirmClear && <Notice tone="danger">Clearing removes the entry recorded for this plan. The plan stays and shows as not recorded.</Notice>}
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Outcome</legend>
          <div className="grid grid-cols-2 gap-2">
            {(rest ? REST_OUTCOMES : OUTCOME_ORDER).map((k) => (
              <button
                key={k}
                type="button"
                aria-pressed={kind === k}
                onClick={() => {
                  setKind(k);
                  setError(null);
                }}
                className={`min-h-12 rounded-2xl border px-3 text-sm font-semibold ${kind === k ? "border-pine bg-pine-soft text-pine-strong" : "border-line-strong bg-card hover:bg-cream"}`}
              >
                {k === "replaced" ? "Something else" : OUTCOME_LABELS[k]}
              </button>
            ))}
          </div>
        </fieldset>
        {restDone ? null : kind === "skipped" ? (
          <>
            <Field label="Reason (optional)" hint="Skipping adds nothing to the log and leaves your other plans alone.">
              <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Busy day, sore, travelling…" />
            </Field>
            {discards && <Notice tone="honey">This plan already has an entry. Saving as skipped removes it.</Notice>}
          </>
        ) : (
          <>
            {replaced && (
              <div className="grid grid-cols-[1fr_8rem] gap-3">
                <Field label="What happened instead?">
                  <input
                    className={inputClass}
                    value={altName}
                    onChange={(e) => setAltName(e.target.value)}
                    placeholder="Trail run"
                  />
                </Field>
                <Field label="Type">
                  <ActivitySelect value={altActivity} onChange={setAltActivity} />
                </Field>
              </div>
            )}
            <Field label="Date" hint={date !== plan.date ? `Recorded on ${shortDate(date)}. The plan stays on ${shortDate(plan.date)}.` : undefined}>
              <input type="date" className={inputClass} value={date} max={today} onChange={(e) => setDate(e.target.value)} />
            </Field>
            <Field label="Note (optional)">
              <textarea className={`${inputClass} min-h-20 py-2`} value={note} onChange={(e) => setNote(e.target.value)} />
            </Field>
            <TrainingEditor draft={training} onChange={setTraining} strength={activity === "strength"} />
          </>
        )}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

// ---- Plan something on a date ----

/** Plan a workout from a template. Planned rest is set from the day itself. */
export function PlanSheet({ date, onClose }: { date: string; onClose: () => void }) {
  const { state, dispatch, toast, open } = useApp();
  const rest = restOn(state.plans, date);

  if (!state.currentSeasonId || inOpenPause(state, date)) {
    return (
      <Sheet title={`Plan for ${shortDate(date)}`} onClose={onClose}>
        <p className="text-sm text-muted">{state.currentSeasonId ? "Unpause to plan." : "Start a season before planning."}</p>
      </Sheet>
    );
  }

  const add = (plan: Omit<PlanItem, "id" | "seasonId">) => {
    dispatch({ type: "addPlan", plan });
    toast({ message: `${plan.title} planned for ${shortDate(date)}` });
    onClose();
  };

  return (
    <Sheet title={`Plan a workout for ${shortDate(date)}`} onClose={onClose}>
      <div className="space-y-4">
        {rest && !rest.outcome && <p className="text-sm text-muted">A workout replaces the rest planned for this day.</p>}
        <ul className="space-y-2">
          {state.templates.map((tpl) => (
            <li key={tpl.id}>
              <button
                type="button"
                className="flex w-full items-center gap-3 rounded-2xl bg-cream p-3 text-left hover:bg-cream-deep"
                onClick={() => add({ date, kind: "workout", title: tpl.name, activity: tpl.activity, work: tpl.work })}
              >
                <KindBadge icon={tpl.activity} />
                <span className="min-w-0">
                  <span className="block font-semibold">{tpl.name}</span>
                  <span className="block truncate text-sm text-muted">{summarizeWork(tpl.work, state.exercises)}</span>
                </span>
              </button>
            </li>
          ))}
          <li>
            <Button variant="ghost" className="w-full" onClick={() => open({ kind: "template" })}>
              <Icon name="plus" className="size-4" /> New workout
            </Button>
          </li>
        </ul>
      </div>
    </Sheet>
  );
}

// ---- Workout templates ----

export function TemplateSheet({ templateId, onClose }: { templateId?: string; onClose: () => void }) {
  const { state, dispatch, toast } = useApp();
  const existing = state.templates.find((tpl) => tpl.id === templateId);
  const work = existing?.work;
  const [name, setName] = useState(existing?.name ?? "");
  const [activity, setActivity] = useState<Activity>(existing?.activity ?? "strength");
  const [targets, setTargets] = useState<TargetDraft[]>(() => targetDrafts(work));
  const [duration, setDuration] = useState(work?.kind === "cardio" ? str(work.durationMin) : "");
  const [distance, setDistance] = useState(work?.kind === "cardio" ? str(work.distanceMi) : "");
  const [intent, setIntent] = useState(work?.kind === "cardio" ? (work.intent ?? "") : "");
  const [error, setError] = useState<string | null>(null);
  const strength = activity === "strength";

  const save = () => {
    if (!name.trim()) return setError("Name the workout.");
    let next: Work;
    if (strength) {
      const exercises = parseTargets(targets, state.exercises);
      if (typeof exercises === "string") return setError(exercises);
      if (exercises.length === 0) return setError("Add at least one exercise.");
      next = { kind: "strength", exercises };
    } else {
      const d = parseAmount(duration);
      const dist = parseAmount(distance);
      if (d === "invalid" || dist === "invalid") return setError("Duration and distance must be zero or more.");
      next = { kind: "cardio", durationMin: d, distanceMi: dist, intent: intent.trim() || undefined };
    }
    const template: WorkoutTemplate = { id: existing?.id ?? uid("tpl"), name: name.trim(), activity, work: next };
    dispatch({ type: "saveTemplate", template });
    toast({ message: existing ? `${template.name} updated` : `${template.name} added to your workouts` });
    onClose();
  };

  return (
    <Sheet
      title={existing ? "Edit workout" : "New workout"}
      onClose={onClose}
      footer={
        <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
          Save
        </Button>
      }
    >
      <div className="space-y-4">
        {existing && <Notice>Changes apply when you next plan this workout. Workouts already planned keep their own copy.</Notice>}
        <div className="grid grid-cols-[1fr_8rem] gap-3">
          <Field label="Name">
            <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="Strength C" />
          </Field>
          <Field label="Type">
            <ActivitySelect value={activity} onChange={setActivity} />
          </Field>
        </div>
        {strength ? (
          <TargetsEditor targets={targets} onChange={setTargets} />
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Minutes">
                <input className={inputClass} inputMode="decimal" value={duration} onChange={(e) => setDuration(e.target.value)} />
              </Field>
              <Field label="Miles">
                <input className={inputClass} inputMode="decimal" value={distance} onChange={(e) => setDistance(e.target.value)} />
              </Field>
            </div>
            <Field label="Intent (optional)">
              <input className={inputClass} value={intent} onChange={(e) => setIntent(e.target.value)} placeholder="Easy, conversational pace" />
            </Field>
          </>
        )}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

// ---- Seasons, goals and habits ----

const READ_FROM: { id: GoalReading["from"]; label: string }[] = [
  { id: "goalValues", label: "Values I record" },
  { id: "bodyWeight", label: "Body weight" },
  { id: "personalRecord", label: "Personal record" },
];

const THRESHOLD_DIRECTIONS: { id: ThresholdDirection; label: string }[] = [
  { id: "atMost", label: "At most" },
  { id: "atLeast", label: "At least" },
  { id: "between", label: "Between" },
];

/**
 * A goal is a quantifiable result: one number compared with a threshold. Adding
 * one sets its kind, what it reads, its threshold and its end date, none of
 * which change afterwards, and asks for its first system in the same step.
 */
export function GoalSheet({ seasonId, goalId, onClose }: { seasonId: string; goalId?: string; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const existing = state.seasons.find((s) => s.id === seasonId)?.goals.find((g) => g.id === goalId);
  // A personal record reads the heaviest load for a number of reps, so only exercises measured by reps.
  const lifts = state.exercises.filter((x) => x.measuredBy === "reps");
  const [kind, setKind] = useState<GoalKind>(existing?.kind ?? "reach");
  const [title, setTitle] = useState(existing?.title ?? "");
  const [identity, setIdentity] = useState(existing?.identity ?? "");
  const [from, setFrom] = useState<GoalReading["from"]>("goalValues");
  const [exerciseId, setExerciseId] = useState(lifts[0]?.id ?? "");
  const [reps, setReps] = useState("1");
  const [load, setLoad] = useState("");
  const [unit, setUnit] = useState("");
  const [direction, setDirection] = useState<ThresholdDirection>("atMost");
  const [value, setValue] = useState("");
  const [high, setHigh] = useState("");
  const [endDate, setEndDate] = useState("");
  const [system, setSystem] = useState("");
  const [whenWhere, setWhenWhere] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const exercise = lifts.find((x) => x.id === exerciseId);
  const shownUnit = from === "bodyWeight" ? MEASUREMENTS.weight.unit : unit.trim();

  const changeKind = (k: GoalKind) => {
    setKind(k);
    // A personal record is something reached once; a range is something kept.
    if (k === "keep" && from === "personalRecord") setFrom("goalValues");
    if (k === "reach" && direction === "between") setDirection("atMost");
  };

  const reading = (): GoalReading | string => {
    if (from === "personalRecord") {
      const n = parseAmount(reps);
      const l = parseAmount(load);
      if (!exercise) return "Choose the exercise.";
      if (n === undefined || n === "invalid" || n < 1 || !Number.isInteger(n)) return "Reps must be a whole number, 1 or more.";
      if (l === undefined || l === "invalid") return exercise.loadConvention === "bodyweight" ? "Enter the added load. Use 0 for bodyweight alone." : "Enter the load to reach.";
      return { from: "personalRecord", exerciseId: exercise.id, reps: n, load: l };
    }
    if (from === "goalValues" && !unit.trim()) return "Name the unit you'll record, such as min, cm or km.";
    const v = parseAmount(value);
    if (v === undefined || v === "invalid") return "Enter the number to compare with.";
    const threshold = { direction, value: v };
    if (direction === "between") {
      const h = parseAmount(high);
      if (h === undefined || h === "invalid" || h <= v) return "The range's upper number must be more than its lower.";
      Object.assign(threshold, { high: h });
    }
    return from === "bodyWeight" ? { from, ...threshold } : { from: "goalValues", unit: unit.trim(), ...threshold };
  };

  const save = () => {
    if (!title.trim()) return setError("State the result, like “Deadlift 250 lb”.");
    if (existing) {
      dispatch({ type: "saveGoal", goalId: existing.id, title: title.trim(), identity: identity.trim() || undefined });
      return onClose();
    }
    const reads = reading();
    if (typeof reads === "string") return setError(reads);
    if (endDate && endDate < today) return setError("The end date can't be before today.");
    if (!system.trim()) return setError("Name its first system: how you'll pursue it, like “Lift twice a week”.");
    dispatch({
      type: "addGoal",
      seasonId,
      goal: {
        id: uid("goal"),
        title: title.trim(),
        identity: identity.trim() || undefined,
        kind,
        endDate: endDate || undefined,
        reads,
        values: [],
        started: today,
        systems: [{ id: uid("sys"), title: system.trim(), whenWhere: whenWhere.trim() || undefined, habits: [] }],
      },
    });
    toast({ message: "Goal added" });
    onClose();
  };

  return (
    <Sheet
      title={existing ? "Edit goal" : "New goal"}
      onClose={onClose}
      footer={
        <>
          {existing && (
            <Button
              variant="danger"
              onClick={() => {
                if (existing.systems.some((sys) => sys.habits.length > 0) && !confirm) return setConfirm(true);
                dispatch({ type: "removeGoal", goalId: existing.id, today });
                toast({ message: `${existing.title} ends from today` });
                onClose();
              }}
            >
              {confirm ? "Yes, remove it" : "Remove goal"}
            </Button>
          )}
          <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
            {existing ? "Save" : "Add goal"}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {existing ? (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 rounded-2xl bg-cream px-3 py-2.5 text-sm">
            <dt className="text-muted">Kind</dt>
            <dd>{goalKindLabel(existing)}</dd>
            <dt className="text-muted">Reads</dt>
            <dd>{readingText(existing.reads, state.exercises)}</dd>
            <dt className="text-muted">Now</dt>
            <dd>{goalStatusText(goalStatus(state, existing, today))}</dd>
          </dl>
        ) : (
          <div>
            <Segmented
              label="Kind"
              value={kind}
              onChange={changeKind}
              options={[
                { id: "reach", label: "Reach" },
                { id: "keep", label: "Keep" },
              ]}
            />
            <p className="mt-1.5 text-xs text-muted">{kind === "reach" ? "A number you get to once." : "A number you hold, judged week by week."}</p>
          </div>
        )}
        <Field label="Goal" hint={existing ? "To change what it reads or its end date, remove it and add another." : undefined}>
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} placeholder={kind === "reach" ? "Deadlift 250 lb" : "Body weight between 168 and 174 lb"} />
        </Field>
        {!existing && (
          <>
            <Segmented label="It reads" value={from} onChange={setFrom} options={READ_FROM.filter((o) => kind === "reach" || o.id !== "personalRecord")} />
            {from === "personalRecord" ? (
              <div className="space-y-3 rounded-2xl bg-cream p-3">
                <Field label="Exercise">
                  <select className={inputClass} value={exerciseId} onChange={(e) => setExerciseId(e.target.value)}>
                    {lifts.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <div className="grid grid-cols-2 gap-3">
                  <Field label="Reps, at least">
                    <input className={inputClass} inputMode="numeric" value={reps} onChange={(e) => setReps(e.target.value)} />
                  </Field>
                  <Field label={`${exercise?.loadConvention === "bodyweight" ? "Added load" : exercise?.loadConvention === "perHand" ? "Load per hand" : "Load"}, at least (${exercise?.unit ?? "lb"})`}>
                    <input className={inputClass} inputMode="decimal" value={load} placeholder={exercise?.loadConvention === "bodyweight" ? "0" : ""} onChange={(e) => setLoad(e.target.value)} />
                  </Field>
                </div>
              </div>
            ) : (
              <div className="space-y-3 rounded-2xl bg-cream p-3">
                {from === "goalValues" && (
                  <Field label="Unit" hint="You record the number on Season, or ask Koach to.">
                    <input className={inputClass} value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="min, cm, km…" autoCapitalize="none" />
                  </Field>
                )}
                <Segmented label={kind === "reach" ? "Reached when it's" : "Holding when it's"} value={direction} onChange={setDirection} options={THRESHOLD_DIRECTIONS.filter((o) => kind === "keep" || o.id !== "between")} />
                <div className="grid grid-cols-2 gap-3">
                  <Field label={`${direction === "between" ? "From" : "Number"}${shownUnit ? ` (${shownUnit})` : ""}`}>
                    <input className={inputClass} inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
                  </Field>
                  {direction === "between" && (
                    <Field label={`To${shownUnit ? ` (${shownUnit})` : ""}`}>
                      <input className={inputClass} inputMode="decimal" value={high} onChange={(e) => setHigh(e.target.value)} />
                    </Field>
                  )}
                </div>
              </div>
            )}
            <Field label={kind === "reach" ? "Reach it by (optional)" : "Keep it until (optional)"}>
              <input type="date" className={inputClass} value={endDate} min={today} onChange={(e) => setEndDate(e.target.value)} />
            </Field>
          </>
        )}
        <Field label="Identity (optional)" hint="Who you're becoming.">
          <input className={inputClass} value={identity} onChange={(e) => setIdentity(e.target.value)} placeholder="someone who trains" />
        </Field>
        {!existing && (
          <fieldset className="space-y-4 border-t border-line pt-4">
            <legend className="sr-only">Its first system</legend>
            <Field label="Its first system" hint="How you'll pursue it. Habits go inside.">
              <input className={inputClass} value={system} onChange={(e) => setSystem(e.target.value)} placeholder="Lift twice a week" />
            </Field>
            <Field label="When and where (optional)">
              <input className={inputClass} value={whenWhere} onChange={(e) => setWhenWhere(e.target.value)} placeholder="Mon and Thu at 7, before work" />
            </Field>
          </fieldset>
        )}
        {confirm && existing && <Notice tone="honey">Ends this goal, its systems and their habits from today. Earlier days and weeks keep them, and its values stay.</Notice>}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

/**
 * A goal value: a date and a number, in the unit the goal names. A date holds
 * one per goal, so entering it again replaces it. Earlier values are listed
 * beneath, each edited or deleted like an entry.
 */
export function GoalValueSheet({ goalId, on: initial, onClose }: { goalId: string; on?: string; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const goal = state.seasons.flatMap((s) => s.goals).find((g) => g.id === goalId);
  // The date of the value being edited, when one is.
  const [editing, setEditing] = useState(initial);
  const [on, setOn] = useState(initial ?? today);
  const [value, setValue] = useState(() => String(goal?.values.find((v) => v.on === initial)?.value ?? ""));
  const [error, setError] = useState<string | null>(null);
  if (!goal || goal.reads.from !== "goalValues") return null;
  const unit = goal.reads.unit;
  const values = [...goal.values].sort((a, b) => b.on.localeCompare(a.on));
  const sameDay = goal.values.find((v) => v.on === on && v.on !== editing);
  const save = () => {
    const n = parseAmount(value);
    if (n === undefined || n === "invalid") return setError(`Enter the number, in ${unit}.`);
    if (!on || on > today) return setError("A value is for a day that has happened.");
    if (on < goal.started) return setError(`This goal started on ${shortDate(goal.started)}; it reads values from then on.`);
    dispatch({ type: "saveGoalValue", goalId: goal.id, value: { on, value: n, source: "you" }, replaces: editing });
    toast({ message: `${n.toLocaleString()} ${unit} recorded for ${dayMonthShort(on)}` });
    onClose();
  };
  return (
    <Sheet
      title={editing ? "Edit value" : "Add value"}
      onClose={onClose}
      footer={
        <>
          {editing && (
            <Button
              variant="danger"
              onClick={() => {
                dispatch({ type: "removeGoalValue", goalId: goal.id, on: editing });
                toast({ message: "Value deleted" });
                onClose();
              }}
            >
              Delete
            </Button>
          )}
          <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <div className="rounded-2xl bg-cream px-3 py-2.5">
          <p className="font-display text-lg font-semibold">{goal.title}</p>
          <p className="text-xs text-muted">{readingText(goal.reads, state.exercises)}</p>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Date">
            <input type="date" className={inputClass} value={on} min={goal.started} max={today} onChange={(e) => setOn(e.target.value)} />
          </Field>
          <Field label={`Value (${unit})`}>
            <input className={inputClass} inputMode="decimal" data-autofocus value={value} onChange={(e) => setValue(e.target.value)} />
          </Field>
        </div>
        {sameDay && (
          <p className="-mt-3 text-xs text-muted">
            Replaces the {sameDay.value.toLocaleString()} {unit} recorded for {dayMonthShort(on)}.
          </p>
        )}
        {values.length > 0 && (
          <div>
            <p className="mb-1.5 text-sm font-medium">Recorded</p>
            <ul className="divide-y divide-line-strong/50 overflow-hidden rounded-2xl bg-cream">
              {values.map((v) => (
                <li key={v.on}>
                  <button
                    type="button"
                    aria-pressed={editing === v.on}
                    className={`flex min-h-11 w-full items-center gap-2 px-3 text-left text-sm hover:bg-cream-deep/60 ${editing === v.on ? "bg-cream-deep/60" : ""}`}
                    onClick={() => {
                      setEditing(v.on);
                      setOn(v.on);
                      setValue(String(v.value));
                      setError(null);
                    }}
                  >
                    <span className="flex-1">{shortDate(v.on)}</span>
                    {v.source === "agent" && <span className="text-xs text-muted">{v.agent ?? "Agent"}</span>}
                    <span className="font-semibold">
                      {v.value.toLocaleString()} {unit}
                    </span>
                    <Icon name="edit" className="size-4 shrink-0 text-faint" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

/** A system: how a goal is pursued. It holds habits and, optionally, this season's progression rule. */
export function SystemSheet({ goalId, systemId, onClose }: { goalId: string; systemId?: string; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const goal = state.seasons.flatMap((s) => s.goals).find((g) => g.id === goalId);
  const existing = goal?.systems.find((sys) => sys.id === systemId);
  const [title, setTitle] = useState(existing?.title ?? "");
  const [whenWhere, setWhenWhere] = useState(existing?.whenWhere ?? "");
  const [progression, setProgression] = useState(existing?.progression ?? "");
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  if (!goal) return null;
  // A goal always has a way to pursue it, so its last system can't be removed on its own.
  const onlySystem = goal.systems.filter((sys) => sys.ended === undefined).length <= 1;
  return (
    <Sheet
      title={existing ? "Edit system" : "New system"}
      onClose={onClose}
      footer={
        <>
          {existing && !onlySystem && (
            <Button
              variant="danger"
              onClick={() => {
                if (existing.habits.length > 0 && !confirm) return setConfirm(true);
                dispatch({ type: "removeSystem", systemId: existing.id, today });
                toast({ message: `${existing.title} ends from today` });
                onClose();
              }}
            >
              {confirm ? "Yes, remove it" : "Remove system"}
            </Button>
          )}
          <Button
            variant="primary"
            className="ml-auto min-w-28"
            onClick={() => {
              if (!title.trim()) return setError("Name the system, like “Lift twice a week”.");
              dispatch({ type: "saveSystem", goalId, system: { id: existing?.id ?? uid("sys"), title: title.trim(), whenWhere: whenWhere.trim() || undefined, progression: progression.trim() || undefined } });
              toast({ message: existing ? "System updated" : "System added" });
              onClose();
            }}
          >
            {existing ? "Save" : "Add system"}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        <p className="text-sm text-muted">
          For <span className="font-semibold text-ink">{goal.title}</span>
        </p>
        <Field label="System">
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Lift twice a week" />
        </Field>
        <Field label="When and where (optional)">
          <input className={inputClass} value={whenWhere} onChange={(e) => setWhenWhere(e.target.value)} placeholder="Mon and Thu at 7, before work" />
        </Field>
        <Field label="Progression rule (optional)" hint="The agent follows it for this season. A rule on an exercise comes first.">
          <textarea className={`${inputClass} min-h-20 py-2`} value={progression} placeholder="Hold bench if a set falls short twice" onChange={(e) => setProgression(e.target.value)} />
        </Field>
        {confirm && existing && <Notice tone="honey">Ends this system and its habits from today. Earlier days and weeks keep them.</Notice>}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

/** A progression rule for an activity type, kept across seasons. */
export function ProgressionRuleSheet({ activity: initial, onClose }: { activity?: Activity; onClose: () => void }) {
  const { state, dispatch } = useApp();
  const free = ACTIVITIES.filter((a) => a.id === initial || !state.progressionRules.some((r) => r.activity === a.id));
  const [activity, setActivity] = useState<Activity>(initial ?? free[0]?.id ?? "strength");
  const existing = state.progressionRules.find((r) => r.activity === activity);
  const [text, setText] = useState(existing?.text ?? "");
  const [error, setError] = useState<string | null>(null);
  return (
    <Sheet
      title="Progression rule"
      onClose={onClose}
      footer={
        <>
          {initial && (
            <Button
              variant="danger"
              onClick={() => {
                dispatch({ type: "saveProgressionRule", activity, text: "" });
                onClose();
              }}
            >
              Remove
            </Button>
          )}
          <Button
            variant="primary"
            className="ml-auto min-w-28"
            onClick={() => {
              if (!text.trim()) return setError("Write the rule in your own words.");
              dispatch({ type: "saveProgressionRule", activity, text });
              onClose();
            }}
          >
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Activity">
          <select className={inputClass} value={activity} disabled={initial !== undefined} onChange={(e) => setActivity(e.target.value as Activity)}>
            {free.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Rule" hint="Koach follows it when suggesting your next targets. Nothing changes until you apply a suggestion.">
          <textarea className={`${inputClass} min-h-24 py-2`} value={text} placeholder="Add 5 lb when every working set hits its reps" onChange={(e) => setText(e.target.value)} />
        </Field>
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

type MatcherPreset = { key: string; label: string; matcher: Matcher };

const COUNT_PRESETS: MatcherPreset[] = [
  { key: "training", label: "Training sessions (any)", matcher: { type: "training" } },
  { key: "ride", label: "Rides", matcher: { type: "training", activity: "ride" } },
  { key: "run", label: "Runs", matcher: { type: "training", activity: "run" } },
  { key: "strength", label: "Strength sessions", matcher: { type: "training", activity: "strength" } },
  { key: "walk", label: "Walks", matcher: { type: "training", activity: "walk" } },
  { key: "reflections", label: "Reflections", matcher: { type: "reflections" } },
  { key: "meals", label: "Meals", matcher: { type: "meals" } },
];

const AMOUNT_PRESETS: MatcherPreset[] = [
  { key: "calories", label: "Calories from meals and drinks (kcal)", matcher: { type: "calories" } },
  { key: "protein", label: "Protein from meals (g)", matcher: { type: "protein" } },
  { key: "vegetable", label: "Vegetable portions", matcher: { type: "foodLabel", label: "vegetable" } },
  { key: "fruit", label: "Fruit portions", matcher: { type: "foodLabel", label: "fruit" } },
  { key: "wholeGrain", label: "Whole-grain portions", matcher: { type: "foodLabel", label: "wholeGrain" } },
  { key: "ultraProcessed", label: "Ultra-processed portions", matcher: { type: "foodLabel", label: "ultraProcessed" } },
  { key: "steps", label: "Steps", matcher: { type: "measurement", name: "steps" } },
  { key: "sleep", label: "Sleep (h)", matcher: { type: "measurement", name: "sleep" } },
];

function presetKey(m: Matcher): string {
  if (m.type === "training") return m.activity ?? "training";
  if (m.type === "measurement") return m.name;
  if (m.type === "foodLabel") return m.label;
  return m.type;
}

export function HabitSheet({ systemId, habitId, onClose }: { systemId: string; habitId?: string; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const goal = state.seasons.flatMap((s) => s.goals).find((g) => g.systems.some((sys) => sys.id === systemId));
  const [chosenSystem, setChosenSystem] = useState(systemId);
  const system = goal?.systems.find((sys) => sys.id === chosenSystem);
  const existing = system?.habits.find((p) => p.id === habitId);
  const systems = goal?.systems.filter((sys) => sys.ended === undefined) ?? [];
  const existingMatcher = existing && existing.measure.kind !== "checkin" ? existing.measure.matcher : undefined;
  const current = existing ? targetChangeOn(existing, today) : undefined;
  const currentTarget = current?.value;
  const [title, setTitle] = useState(existing?.title ?? "");
  const [cue, setCue] = useState(existing?.cue ?? "");
  const [measure, setMeasure] = useState<"checkin" | "count" | "amount">(existing?.measure.kind ?? "count");
  const [period, setPeriod] = useState<Period>(existing?.period ?? "week");
  const [preset, setPreset] = useState(existingMatcher ? presetKey(existingMatcher) : "training");
  const [target, setTarget] = useState(str(currentTarget));
  const [direction, setDirection] = useState<TargetDirection>(current?.direction ?? "atLeast");
  const [tolerance, setTolerance] = useState(str(current?.tolerance));
  const [error, setError] = useState<string | null>(null);
  const presets = measure === "amount" ? AMOUNT_PRESETS : COUNT_PRESETS;
  const chosen = presets.find((p) => p.key === preset) ?? presets[0];

  const changeMeasure = (m: "checkin" | "count" | "amount") => {
    setMeasure(m);
    if (m === "amount" && !AMOUNT_PRESETS.some((p) => p.key === preset)) setPreset("calories");
    if (m === "count" && !COUNT_PRESETS.some((p) => p.key === preset)) setPreset("training");
    setPeriod(m === "count" ? "week" : "day");
  };

  if (!goal || !system) return null;

  const save = () => {
    if (!title.trim()) return setError("Name the habit, like “8,000 steps a day”.");
    const tgt = parseAmount(target);
    if (tgt === "invalid") return setError("The target must be zero or more.");
    const tol = direction === "about" ? parseAmount(tolerance) : undefined;
    if (tol === "invalid") return setError("The tolerance must be zero or more.");
    const next: Habit["measure"] =
      measure === "checkin"
        ? { kind: "checkin" }
        : { kind: measure, matcher: chosen.matcher };
    const value = measure === "checkin" ? undefined : tgt;
    const change = { from: today, value, direction: value === undefined ? undefined : direction, tolerance: value === undefined ? undefined : tol };
    const unchanged = value === currentTarget && change.direction === current?.direction && change.tolerance === current?.tolerance;
    // A changed target applies from today; earlier periods keep the one they had.
    const targets = !existing ? [change] : unchanged ? existing.targets : [...existing.targets.filter((x) => x.from < today), change];
    dispatch({ type: "saveHabit", systemId: chosenSystem, habit: { ...existing, id: existing?.id ?? uid("pr"), title: title.trim(), cue: cue.trim() || undefined, period, measure: next, targets } });
    toast({ message: existing ? "Habit updated" : "Habit added" });
    onClose();
  };

  const unit = measure === "amount" ? unitFor(chosen.matcher) : measure === "count" ? "times" : "";

  return (
    <Sheet
      title={existing ? "Edit habit" : "New habit"}
      onClose={onClose}
      footer={
        <>
          {existing && (
            <Button
              variant="danger"
              onClick={() => {
                dispatch({ type: "removeHabit", habitId: existing.id, today });
                toast({ message: `${existing.title} ends from today` });
                onClose();
              }}
            >
              Remove
            </Button>
          )}
          <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {existing || systems.length < 2 ? (
          <p className="text-sm text-muted">
            In <span className="font-semibold text-ink">{system.title}</span>, for {goal.title}
          </p>
        ) : (
          <Field label="System" hint={`For ${goal.title}`}>
            <select className={inputClass} value={chosenSystem} onChange={(e) => setChosenSystem(e.target.value)}>
              {systems.map((sys) => (
                <option key={sys.id} value={sys.id}>
                  {sys.title}
                </option>
              ))}
            </select>
          </Field>
        )}
        {existing && (
          <div className="space-y-1.5 rounded-2xl bg-cream px-3 py-2.5 text-sm">
            <p>
              <span className="text-muted">{existing.period === "day" ? "Today" : "This week"}: </span>
              {progressText(progress(state, existing, today))}
            </p>
            <p className="flex items-center gap-2 text-muted">
              {existing.period === "day" ? "Last 7 days" : "Last 4 weeks"}
              <RecordMarks marks={recentRecord(state, existing, today)} label={recordLabel(state, existing, today)} />
            </p>
          </div>
        )}
        <Field label="Habit">
          <input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Ride 3 times a week" />
        </Field>
        <Field label="Cue (optional)" hint="When, where or after what it happens.">
          <input className={inputClass} value={cue} onChange={(e) => setCue(e.target.value)} placeholder="After my morning coffee" />
        </Field>
        <Segmented
          label="Measured by"
          value={measure}
          onChange={changeMeasure}
          options={[
            { id: "checkin", label: "Check-in" },
            { id: "count", label: "Count" },
            { id: "amount", label: "Amount" },
          ]}
        />
        <p className="-mt-2 text-xs text-muted">
          {measure === "checkin" && "You answer yes or no for each period. Unanswered stays unknown."}
          {measure === "count" && "Counts matching entries in the log."}
          {measure === "amount" && "Adds up a quantity from matching entries. Nothing recorded is not zero; an entry missing the value makes the total read as at least, like 650+."}
        </p>
        {measure !== "checkin" && (
          <Field label={measure === "count" ? "Count" : "Add up"}>
            <select className={inputClass} value={chosen.key} onChange={(e) => setPreset(e.target.value)}>
              {presets.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Segmented
          label="Each"
          value={period}
          onChange={setPeriod}
          options={[
            { id: "day", label: "Day" },
            { id: "week", label: "Week" },
          ]}
        />
        {measure !== "checkin" && (
          <Field
            label={`Target (optional${unit ? `, ${unit}` : ""})`}
            hint={existing ? "A new target applies from today. Earlier days keep the target they had." : "Leave blank to just keep track."}
          >
            <input className={inputClass} inputMode="decimal" value={target} placeholder="—" onChange={(e) => setTarget(e.target.value)} />
          </Field>
        )}
        {measure !== "checkin" && target.trim() !== "" && (
          <>
            <Segmented label="On track when it's" value={direction} onChange={setDirection} options={DIRECTIONS} />
            <p className="-mt-2 text-xs text-muted">
              {direction === "atLeast" && "More is fine. Short of it reads as still to go, never as a failure."}
              {direction === "atMost" && "Staying under is on track; going over is the miss."}
              {direction === "about" && "Within the tolerance either way is on track."}
            </p>
            {direction === "about" && (
              <Field label={`Tolerance, either way${unit ? ` (${unit})` : ""}`}>
                <input className={inputClass} inputMode="decimal" value={tolerance} placeholder="0" onChange={(e) => setTolerance(e.target.value)} />
              </Field>
            )}
          </>
        )}
        {measure === "amount" && chosen.matcher.type === "calories" && (
          <Notice>Training days don't raise this target: your activity level already covers training, so session calories are never added back.</Notice>
        )}
        {existing && existing.targets.length > 1 && (
          <div className="rounded-2xl bg-cream p-3 text-sm">
            <p className="mb-1 font-medium">Target history</p>
            <ul className="space-y-0.5 text-muted">
              {existing.targets.map((x) => (
                <li key={x.from}>
                  From {shortDate(x.from)}: {targetPhrase(x, existingMatcher ? unitFor(existingMatcher) : "")}
                </li>
              ))}
            </ul>
          </div>
        )}
        {existingMatcher && <p className="text-xs text-muted">Currently counting: {matcherLabel(existingMatcher)}</p>}
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

export function SeasonSheet({ seasonId, onClose }: { seasonId?: string; onClose: () => void }) {
  const { state, today, dispatch, toast } = useApp();
  const existing = state.seasons.find((s) => s.id === seasonId);
  const [name, setName] = useState(existing?.name ?? "");
  const [start, setStart] = useState(existing?.start ?? today);
  const [end, setEnd] = useState(existing?.end ?? "");
  const [error, setError] = useState<string | null>(null);
  const save = () => {
    if (!name.trim()) return setError("Name the season.");
    if (end && end < start) return setError("The end date can't be before the start.");
    if (existing) dispatch({ type: "saveSeason", id: existing.id, name: name.trim(), start, end: end || undefined });
    else {
      dispatch({ type: "startSeason", name: name.trim(), start, end: end || undefined });
      toast({ message: `${name.trim()} is now your current season` });
    }
    onClose();
  };
  return (
    <Sheet
      title={existing ? "Edit season" : "Start a new season"}
      onClose={onClose}
      footer={
        <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
          {existing ? "Save" : "Start season"}
        </Button>
      }
    >
      <div className="space-y-4">
        {!existing && state.currentSeasonId && <Notice>Your current season, its goals and the log stay as they are. Plans keep their season.</Notice>}
        <Field label="Name" hint="Any name. It doesn't have to match a quarter.">
          <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="Winter strength" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Starts">
            <input type="date" className={inputClass} value={start} onChange={(e) => setStart(e.target.value)} />
          </Field>
          <Field label="Ends (optional)">
            <input type="date" className={inputClass} value={end} onChange={(e) => setEnd(e.target.value)} />
          </Field>
        </div>
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

// ---- Exercise library ----

export function ExerciseLibrarySheet({ onClose }: { onClose: () => void }) {
  const { state, dispatch, toast } = useApp();
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [measuredBy, setMeasuredBy] = useState<MeasuredBy>("reps");
  const [convention, setConvention] = useState<LoadConvention>("total");
  const [unit, setUnit] = useState<LoadUnit>("lb");
  const [error, setError] = useState<string | null>(null);
  const recorded = editing && editing !== "new" ? recordedSetCount(state.entries, editing) > 0 : false;
  const startEdit = (ex?: Exercise) => {
    setEditing(ex?.id ?? "new");
    setName(ex?.name ?? "");
    setMeasuredBy(ex?.measuredBy ?? "reps");
    setConvention(ex?.loadConvention ?? "total");
    setUnit(ex?.unit ?? "lb");
    setError(null);
  };
  const save = () => {
    if (!name.trim()) return setError("Name the exercise.");
    const clash = state.exercises.find((x) => x.name.toLowerCase() === name.trim().toLowerCase() && x.id !== editing);
    if (clash) return setError(`${clash.name} is already in your library.`);
    const renamed = editing !== "new" && state.exercises.find((x) => x.id === editing)?.name !== name.trim();
    dispatch({ type: "saveExercise", exercise: { id: editing === "new" || !editing ? uid("ex") : editing, name: name.trim(), measuredBy, loadConvention: convention, unit } });
    toast({ message: renamed ? "Renamed. Its history and targets come with it." : editing === "new" ? `${name.trim()} added to your library` : "Exercise updated" });
    setEditing(null);
  };
  return (
    <Sheet title="Exercise library" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-sm text-muted">Your own movements, seeded with common ones. Renaming keeps history.</p>
        <ul className="divide-y divide-line">
          {state.exercises.map((x) => {
            const records = personalRecords(state.entries, x);
            const count = recordedSetCount(state.entries, x.id);
            const hasRecords = records.reps.length > 0 || records.longest !== undefined;
            const per = x.measuredBy === "time" ? "s" : "m";
            const amount = (n: number) => (x.measuredBy === "time" ? formatRest(n) : `${n} m`);
            const load = (n: number) => (x.loadConvention === "bodyweight" ? (n === 0 ? "bodyweight" : `+${n} ${x.unit}`) : `${n} ${x.unit}${x.loadConvention === "perHand" ? " per hand" : ""}`);
            const isOpen = openId === x.id;
            const day = (d: string) => shortDate(d);
            return (
              <li key={x.id} className="py-2">
                <div className="flex items-center gap-3">
                  <button type="button" className="min-w-0 flex-1 text-left" aria-expanded={hasRecords ? isOpen : undefined} disabled={!hasRecords} onClick={() => setOpenId(isOpen ? null : x.id)}>
                    <span className="block text-sm font-semibold">{x.name}</span>
                    <span className="block text-xs text-muted">
                      {MEASURED_BY.find((m) => m.id === x.measuredBy)?.label} · {LOAD_CONVENTIONS.find((c) => c.id === x.loadConvention)?.label} · {x.unit}
                      {count > 0 ? ` · ${count} recorded sets` : " · nothing recorded yet"}
                      {records.oneRepMax && ` · est. 1RM ${records.oneRepMax.value} ${x.unit}`}
                    </span>
                  </button>
                  {hasRecords && (
                    <button type="button" className="grid size-11 shrink-0 place-items-center rounded-full text-muted hover:bg-cream" aria-label={isOpen ? `Hide records for ${x.name}` : `Show records for ${x.name}`} onClick={() => setOpenId(isOpen ? null : x.id)}>
                      <Icon name="down" className={`size-4 transition-transform ${isOpen ? "rotate-180" : ""}`} />
                    </button>
                  )}
                  <Button variant="ghost" className="min-h-11 px-3" aria-label={`Edit ${x.name}`} onClick={() => startEdit(x)}>
                    <Icon name="edit" className="size-4" />
                  </Button>
                </div>
                {isOpen && (
                  <dl className="mt-2 space-y-1 rounded-2xl bg-cream p-3 text-xs">
                    {records.oneRepMax && (
                      <div className="flex justify-between gap-2">
                        <dt className="text-muted">Est. one-rep max</dt>
                        <dd className="tabular-nums">
                          {records.oneRepMax.value} {x.unit} · {day(records.oneRepMax.date)}
                        </dd>
                      </div>
                    )}
                    {records.reps.map((r) => (
                      <div key={r.reps} className="flex justify-between gap-2">
                        <dt className="text-muted">
                          {r.reps}+ rep{r.reps === 1 ? "" : "s"}
                        </dt>
                        <dd className="tabular-nums">
                          {x.loadConvention === "bodyweight" ? "+" : ""}
                          {r.load} {x.unit} · {day(r.date)}
                        </dd>
                      </div>
                    ))}
                    {records.longest && (
                      <div className="flex justify-between gap-2">
                        <dt className="text-muted">Longest set</dt>
                        <dd className="tabular-nums">
                          {amount(records.longest.value)} · {day(records.longest.date)}
                        </dd>
                      </div>
                    )}
                    {records.loadFor.map((r) => (
                      <div key={r.amount} className="flex justify-between gap-2">
                        <dt className="text-muted">
                          {r.amount}+ {per}
                        </dt>
                        <dd className="tabular-nums">
                          {load(r.load)} · {day(r.date)}
                        </dd>
                      </div>
                    ))}
                    {records.sets.map((r) => (
                      <div key={`${r.sets}x${r.reps}`} className="flex justify-between gap-2">
                        <dt className="text-muted">
                          {r.sets} × {r.reps}
                        </dt>
                        <dd className="tabular-nums">
                          {x.loadConvention === "bodyweight" ? "+" : ""}
                          {r.load} {x.unit} · {day(r.date)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                )}
              </li>
            );
          })}
        </ul>
        {editing ? (
          <div className="space-y-3 rounded-2xl bg-cream p-3">
            <Field label="Name">
              <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} placeholder="Bulgarian split squat" />
            </Field>
            <Segmented label="Measured by" value={measuredBy} onChange={setMeasuredBy} options={MEASURED_BY} />
            <p className="-mt-2 text-xs text-muted">
              {MEASURED_BY.find((m) => m.id === measuredBy)?.hint}
              {measuredBy !== "reps" && " Percentage loads and the estimated one-rep max are for reps only."}
              {recorded && " Changing it doesn't convert sets already recorded."}
            </p>
            <Segmented label="Load is stated as" value={convention} onChange={setConvention} options={LOAD_CONVENTIONS} />
            <p className="-mt-2 text-xs text-muted">{LOAD_CONVENTIONS.find((c) => c.id === convention)?.hint}</p>
            <Segmented
              label="Unit"
              value={unit}
              onChange={setUnit}
              options={[
                { id: "lb", label: "lb" },
                { id: "kg", label: "kg" },
              ]}
            />
            <ErrorText error={error} />
            <div className="flex gap-2">
              <Button onClick={() => setEditing(null)}>Cancel</Button>
              <Button variant="primary" className="ml-auto" onClick={save}>
                {editing === "new" ? "Add exercise" : "Save"}
              </Button>
            </div>
          </div>
        ) : (
          <Button className="w-full" onClick={() => startEdit()}>
            <Icon name="plus" className="size-4" /> New exercise
          </Button>
        )}
      </div>
    </Sheet>
  );
}

// ---- Usual meals ----

export function UsualMealSheet({ usualMealId, onClose }: { usualMealId: string; onClose: () => void }) {
  const { state, dispatch, toast } = useApp();
  const existing = state.usualMeals.find((m) => m.id === usualMealId);
  const [name, setName] = useState(existing?.name ?? "");
  const [aliases, setAliases] = useState(existing?.aliases.join(", ") ?? "");
  const [portions, setPortions] = useState<PortionDraft[]>(existing?.portions.map(portionDraft) ?? []);
  const [error, setError] = useState<string | null>(null);
  if (!existing) return null;
  const save = () => {
    if (!name.trim()) return setError("Name the usual meal.");
    const parts = parsePortions(portions);
    if (typeof parts === "string") return setError(parts);
    if (parts.length === 0) return setError("A usual meal needs at least one portion.");
    dispatch({ type: "saveUsualMeal", meal: { id: existing.id, name: name.trim(), aliases: parseList(aliases), portions: parts } });
    toast({ message: `${name.trim()} updated. The agent uses it from now on.` });
    onClose();
  };
  return (
    <Sheet
      title="Usual meal"
      onClose={onClose}
      footer={
        <>
          <Button
            variant="danger"
            onClick={() => {
              dispatch({ type: "removeUsualMeal", id: existing.id });
              toast({ message: "Forgotten. Meals already logged keep their portions." });
              onClose();
            }}
          >
            Forget it
          </Button>
          <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
            Save
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-muted">The agent recognizes this meal and reuses these portions. Editing it changes future meals only.</p>
        <Field label="Name">
          <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Recognized when you say" hint="Separate with commas.">
          <input className={inputClass} value={aliases} onChange={(e) => setAliases(e.target.value)} />
        </Field>
        <PortionsEditor portions={portions} onChange={setPortions} />
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}

// ---- Profile ----

export const CALORIE_AIMS = [
  { value: 0, label: "Maintain weight" },
  { value: -250, label: "Lose gently (−250 kcal)" },
  { value: -500, label: "Lose (−500 kcal)" },
  { value: 250, label: "Gain gently (+250 kcal)" },
];

export function ProfileSheet({ onClose }: { onClose: () => void }) {
  const { state, dispatch, toast } = useApp();
  const p = state.profile;
  const [birthDate, setBirthDate] = useState(p.birthDate);
  const [sex, setSex] = useState<Profile["sex"]>(p.sex);
  const [feet, setFeet] = useState(String(Math.floor(p.heightIn / 12)));
  const [inches, setInches] = useState(String(p.heightIn % 12));
  const [level, setLevel] = useState(p.activityLevel);
  const [aim, setAim] = useState(p.calorieAdjustment);
  const [home, setHome] = useState(p.homeLocation);
  const [error, setError] = useState<string | null>(null);
  const save = () => {
    const ft = Number(feet);
    const inch = Number(inches);
    if (!birthDate) return setError("Add your birth date.");
    if (!Number.isFinite(ft) || !Number.isFinite(inch) || ft < 3 || ft > 8 || inch < 0 || inch >= 12) return setError("Check your height.");
    dispatch({ type: "saveProfile", profile: { birthDate, sex, heightIn: ft * 12 + inch, activityLevel: level, calorieAdjustment: aim, homeLocation: home.trim() } });
    toast({ message: "Profile saved" });
    onClose();
  };
  return (
    <Sheet
      title="Profile"
      onClose={onClose}
      footer={
        <Button variant="primary" className="ml-auto min-w-28" onClick={save}>
          Save
        </Button>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-muted">Steady facts for calorie math and the weather. Body weight isn't here: it changes, so it's a measurement in your log.</p>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Birth date">
            <input type="date" className={inputClass} value={birthDate} onChange={(e) => setBirthDate(e.target.value)} />
          </Field>
          <Field label="Sex">
            <select className={inputClass} value={sex} onChange={(e) => setSex(e.target.value as Profile["sex"])}>
              <option value="male">Male</option>
              <option value="female">Female</option>
            </select>
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Height (ft)">
            <input className={inputClass} inputMode="numeric" value={feet} onChange={(e) => setFeet(e.target.value)} />
          </Field>
          <Field label="Height (in)">
            <input className={inputClass} inputMode="numeric" value={inches} onChange={(e) => setInches(e.target.value)} />
          </Field>
        </div>
        <Field label="Activity level">
          <select className={inputClass} value={level} onChange={(e) => setLevel(e.target.value as Profile["activityLevel"])}>
            {ACTIVITY_LEVELS.map((l) => (
              <option key={l.id} value={l.id}>
                {l.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Calorie aim">
          <select className={inputClass} value={aim} onChange={(e) => setAim(Number(e.target.value))}>
            {CALORIE_AIMS.map((a) => (
              <option key={a.value} value={a.value}>
                {a.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Home location" hint="For the forecast, when plans depend on the weather.">
          <input className={inputClass} value={home} placeholder="City" onChange={(e) => setHome(e.target.value)} />
        </Field>
        <ErrorText error={error} />
      </div>
    </Sheet>
  );
}


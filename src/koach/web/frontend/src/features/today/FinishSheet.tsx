import type { Goal } from "@/features/season/format";
import type { SetTargetOut } from "@/features/training/templates";
import {
  type Exercise,
  type RecordedSet,
  type Units,
  activityLabel,
  sessionDetail,
} from "@/features/training/training";
import { OUTCOME_LABELS, type PlanItem } from "@/features/week/plans";
import { apiFetch } from "@/lib/api";
import { FailureNote, Icon, Sheet, inputClass } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { SplitsLine } from "./SplitsLine";
import {
  type PlanRecording,
  changedLoad,
  changedReps,
  distanceText,
  doneAmount,
  isSegments,
  missLine,
  offPace,
  paceClock,
  paceUnit,
  recordedLoad,
  segmentPace,
  segmentsLine,
  targetsLine,
} from "./planText";
import { steadyTarget } from "./splits";

type Outcome = PlanRecording["suggested_outcome"];
type Target = SetTargetOut;

/**
 * What Finish shows: a session recorded from its plan (T73), or a live
 * workout still in progress (T74), whose plan may be none.
 */
export type FinishFound = Omit<PlanRecording, "plan_item" | "suggested_outcome"> & {
  plan_item: PlanItem | null;
  suggested_outcome: Outcome | null;
};

const chip =
  "inline-flex min-h-11 items-center gap-1.5 rounded-xl border px-3 text-sm font-semibold transition-colors duration-150 active:scale-[0.98]";
const chipOff = `${chip} border-transparent bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line`;
const chipOn = `${chip} border-pine bg-pine-soft text-pine-strong`;

/**
 * Finish (T73): what was planned beside what was recorded, the outcome Koach
 * suggests for the person to confirm, effort, and Counts toward with a target on the
 * focus first, + Goal and No goal. The session is already recorded; Save
 * sends only what was changed here, and Close keeps it as recorded.
 *
 * `live` (T74): the workout is still in progress, Counts toward shows what
 * Finish links by default, and Save finishes it in one request with the
 * outcome, effort and any change to its goals; Keep going closes the sheet.
 */
export function FinishSheet({
  found,
  library,
  goals,
  units,
  onClose,
  onSaved,
  live = false,
}: {
  found: FinishFound;
  library: Map<string, Exercise>;
  goals: Goal[];
  units: Units;
  onClose: () => void;
  onSaved: (message: string) => void;
  live?: boolean;
}) {
  const queryClient = useQueryClient();
  const { session, plan_item: item } = found;
  const workout = item?.workout;
  const name = workout?.name ?? activityLabel(session.activity_type);
  const recorded = (item?.outcome?.outcome ?? found.suggested_outcome ?? "done") as Outcome;
  const [outcome, setOutcome] = useState<Outcome>(recorded);
  const [effort, setEffort] = useState<number | null>(session.effort);
  const [note, setNote] = useState(session.note ?? "");
  const noteChanged = (note.trim() || null) !== (session.note ?? null);
  const sources = session.goals ?? [];
  const linkedFocus = sources.find((g) => g.is_focus)?.goal_id ?? null;
  const linked = sources.map((g) => g.goal_id);
  const [focus, setFocus] = useState<string | null>(linkedFocus);
  const [chosen, setChosen] = useState<string[]>(linked);
  const [none, setNone] = useState(session.goal_links === "none");
  const [adding, setAdding] = useState(false);
  const byId = new Map(goals.map((g) => [g.id, g]));
  const targets = new Map<string, Target>(
    (workout?.exercises ?? []).flatMap((e) => e.sets.map((s) => [s.id, s] as const)),
  );
  const segments = (workout?.exercises ?? []).some((e) => isSegments(library.get(e.exercise_id)));

  const same =
    !none &&
    session.goal_links !== "none" &&
    focus === linkedFocus &&
    chosen.length === linked.length &&
    chosen.every((g) => linked.includes(g));
  const save = useMutation({
    mutationFn: async () => {
      if (live) {
        await apiFetch("/api/training-sessions/{entry_id}/finish", {
          method: "post",
          params: { entry_id: session.id },
          body: {
            outcome: item ? outcome : null,
            effort,
            // Left out keeps it; Finish can't clear a note it never showed.
            note: note.trim() || null,
            goals: same
              ? null
              : none
                ? { none: true }
                : { none: false, goal_ids: chosen, focus_goal_id: focus },
          },
        });
        return;
      }
      if (item && outcome !== recorded) {
        await apiFetch("/api/plan-items/{plan_item_id}/outcome", {
          method: "put",
          params: { plan_item_id: item.id },
          body: { outcome, entry_id: session.id },
        });
      }
      if (effort !== session.effort || noteChanged) {
        await apiFetch("/api/training-sessions/{entry_id}", {
          method: "patch",
          params: { entry_id: session.id },
          body: {
            ...(effort !== session.effort ? { effort } : {}),
            ...(noteChanged ? { note: note.trim() || null } : {}),
          },
        });
      }
      if (!same) {
        await apiFetch("/api/entries/{entry_id}/goals", {
          method: "put",
          params: { entry_id: session.id },
          body: none ? { none: true } : { none: false, goal_ids: chosen, focus_goal_id: focus },
        });
      }
    },
    onSuccess: async () => {
      await Promise.all(
        ["entries", "training-sessions", "season", "workout"].map((key) =>
          queryClient.invalidateQueries({ queryKey: [key] }),
        ),
      );
      onSaved(item ? `${name} saved · plan marked ${OUTCOME_LABELS[outcome]}` : `${name} saved`);
    },
  });

  const toggle = (goalId: string) => {
    setNone(false);
    if (chosen.includes(goalId)) {
      // Removing the focus drops its link and the focus together.
      setChosen(chosen.filter((g) => g !== goalId));
      if (focus === goalId) setFocus(null);
    } else {
      setChosen([...chosen, goalId]);
    }
  };
  const shown = [...(focus ? [focus] : []), ...linked.filter((g) => g !== focus)];
  for (const g of chosen) if (!shown.includes(g)) shown.push(g);
  const addable = goals.filter((g) => !shown.includes(g.id) && g.ended_on == null);
  const why = [
    sources.some((g) => g.is_focus && g.source === "plan") ? "focus from the plan" : null,
    sources.some((g) => g.source === "inferred")
      ? `${sources
          .filter((g) => g.source === "inferred")
          .map((g) => byId.get(g.goal_id)?.title ?? "a goal")
          .join(", ")} from the ${segments ? "distance" : "exercises"}`
      : null,
  ].filter(Boolean);

  // Only what the line names: a segment's time, a lift's reps.
  const missing = segments ? "duration_seconds" : "reps";
  const unknown = found.sets.filter((s) => s.unknown.includes(missing));
  const recordedCount = session.sets.length;
  const plannedCount = targets.size;
  const firstMiss = found.misses[0];

  return (
    <Sheet
      title={`Finish ${name}`}
      busy={save.isPending}
      onClose={onClose}
      cancelLabel={live ? "Keep going" : undefined}
      onSubmit={() => save.mutate()}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save workout"}
    >
      <section aria-label="Plan and what you did" className="rounded-2xl bg-cream p-3">
        {session.activity_type === "ruck" ? (
          // A ruck reads as its time, distance and pack weight, not as sets.
          <p className="text-sm">{sessionDetail(session, units)}</p>
        ) : segments ? (
          <>
            <SegmentRows found={found} targets={targets} units={units} />
            <SplitsLine
              splits={session.splits ?? []}
              target={steadyTarget(workout, library)}
              units={units}
              className="mt-2 border-t border-edge pt-2 text-sm"
            />
          </>
        ) : (
          <ExerciseRows found={found} targets={targets} library={library} units={units} />
        )}
        {session.activity_type !== "ruck" && (
          <p className="mt-2 text-xs text-muted">
            {live && session.started_at && (
              <>
                {Math.max(1, Math.round((Date.now() - Date.parse(session.started_at)) / 60_000))}{" "}
                min ·{" "}
              </>
            )}
            {item ? `${recordedCount} of ${plannedCount}` : recordedCount}{" "}
            {segments ? "segments" : "sets"} recorded
            {unknown.length > 0 && (
              <>
                {" · "}
                {segments
                  ? `${unknown.length} without a time: tell Koach to add them`
                  : `${unknown.length} without reps: tell Koach how many`}
              </>
            )}
          </p>
        )}
      </section>

      {item && found.suggested_outcome && (
        <fieldset className="space-y-2">
          <legend className="text-sm font-semibold">How did the plan go?</legend>
          <div className="flex flex-wrap gap-2">
            {(["done", "partly_done"] as const).map((kind) => (
              <button
                key={kind}
                type="button"
                aria-pressed={outcome === kind}
                onClick={() => setOutcome(kind)}
                className={outcome === kind ? chipOn : chipOff}
              >
                {OUTCOME_LABELS[kind]}
              </button>
            ))}
          </div>
          <p className="text-xs text-muted">
            Koach suggests “{OUTCOME_LABELS[found.suggested_outcome]}”
            {firstMiss
              ? `: ${missLine(firstMiss, library, units, segments, workout)}.`
              : session.activity_type === "ruck"
                ? "."
                : `: every ${segments ? "segment" : "set"} met its target.`}
          </p>
        </fieldset>
      )}

      <fieldset className="space-y-2">
        <legend className="text-sm font-semibold">Effort</legend>
        {/* 1–10, so an easy run can be rated too: effort decides progression. */}
        <div className="grid grid-cols-5 gap-2">
          {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
            <button
              key={n}
              type="button"
              aria-pressed={effort === n}
              aria-label={`Effort ${n}`}
              onClick={() => setEffort(effort === n ? null : n)}
              className={`${effort === n ? chipOn : chipOff} flex-1 justify-center`}
            >
              {n}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="space-y-2">
        <label htmlFor="finish-note" className="text-sm font-semibold">
          Note on the workout
        </label>
        <textarea
          id="finish-note"
          rows={2}
          maxLength={4000}
          value={note}
          placeholder="How it went overall"
          onChange={(event) => setNote(event.target.value)}
          className={`${inputClass} py-2`}
        />
      </div>

      <fieldset className="space-y-2">
        <legend className="text-sm font-semibold">Counts toward</legend>
        <div className="flex flex-wrap gap-2">
          {!none &&
            shown.map((goalId) => {
              const on = chosen.includes(goalId);
              const isFocus = goalId === focus && on;
              return (
                <button
                  key={goalId}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(goalId)}
                  className={on ? chipOn : chipOff}
                >
                  {isFocus ? <Icon name="target" /> : on ? <Icon name="check" /> : null}
                  {byId.get(goalId)?.title ?? "A goal"}
                  {isFocus ? " · focus" : ""}
                </button>
              );
            })}
          {none && <span className={chipOn}>No goal</span>}
          {!adding && addable.length > 0 && (
            <button type="button" onClick={() => setAdding(true)} className={chipOff}>
              <Icon name="plus" /> Goal
            </button>
          )}
        </div>
        {adding && (
          <div className="flex flex-wrap gap-2" aria-label="Add a goal">
            {addable.map((g) => (
              <button
                key={g.id}
                type="button"
                onClick={() => {
                  toggle(g.id);
                  setAdding(false);
                }}
                className={`${chipOff} border-dashed`}
              >
                <Icon name="plus" /> {g.title}
              </button>
            ))}
          </div>
        )}
        <p className="text-xs text-muted">
          {none
            ? "No goal: this workout wasn't for one."
            : why.length
              ? `${capital(why.join("; "))}.`
              : "Not decided yet."}{" "}
          <button
            type="button"
            onClick={() => {
              setNone(!none);
              setAdding(false);
            }}
            className="inline-flex min-h-11 items-center font-semibold text-sky"
          >
            {none ? "Choose goals" : "No goal"}
          </button>
        </p>
      </fieldset>
      {save.isError && (
        <FailureNote>That didn't reach Koach. Your choices are still here; save again.</FailureNote>
      )}
    </Sheet>
  );
}

function capital(text: string): string {
  return text.slice(0, 1).toUpperCase() + text.slice(1);
}

function Honey({ on, children }: { on: boolean; children: ReactNode }) {
  return on ? <span className="font-semibold text-honey">{children}</span> : <>{children}</>;
}

/** Exercise · Plan · Did, with a value changed from the plan in honey. */
function ExerciseRows({
  found,
  targets,
  library,
  units,
}: {
  found: FinishFound;
  targets: Map<string, Target>;
  library: Map<string, Exercise>;
  units: Units;
}) {
  const workout = found.plan_item?.workout;
  const byExercise = new Map<string, RecordedSet[]>();
  for (const set of found.session.sets) {
    byExercise.set(set.exercise_id, [...(byExercise.get(set.exercise_id) ?? []), set]);
  }
  const order = [
    ...(workout?.exercises.map((e) => e.exercise_id) ?? []),
    ...byExercise.keys(),
  ].filter((id, i, all) => all.indexOf(id) === i);
  return (
    <div className="grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-1.5 text-sm">
      <span className="text-xs font-semibold text-muted">Exercise</span>
      <span className="text-xs text-muted">Plan</span>
      <span className="text-right text-xs text-muted">Did</span>
      {order.map((exerciseId) => {
        const exercise = library.get(exerciseId);
        const planned = workout?.exercises.find((e) => e.exercise_id === exerciseId);
        // Warm-ups aside when it has working sets, as the plan line reads.
        const all = byExercise.get(exerciseId) ?? [];
        const working = all.filter((s) => s.set_type !== "warm_up");
        const sets = working.length ? working : all;
        // Each set's load as read: a kept plan load reads as planned, rounded (redesign 22).
        const loads = [
          ...new Set(
            sets.map((s) => recordedLoad(s, targets.get(s.set_target_id ?? ""), exercise)),
          ),
        ];
        const [load] = loads;
        return (
          <div key={exerciseId} className="contents">
            <span>{exercise?.name ?? "Exercise"}</span>
            <span className="text-faint">
              {planned ? targetsLine(planned.sets, exercise, units) : "added"}
            </span>
            <span className="text-right font-semibold tabular-nums">
              {sets.length === 0
                ? "–"
                : sets.map((s, i) => {
                    const target = s.set_target_id ? targets.get(s.set_target_id) : undefined;
                    return (
                      <span key={s.set_target_id ?? i}>
                        {i > 0 && ", "}
                        <Honey on={changedReps(s, target)}>{doneAmount(s, exercise, units)}</Honey>
                      </span>
                    );
                  })}
              {loads.length === 1 && load != null && load !== "BW" && (
                <Honey
                  on={sets.some((s) =>
                    changedLoad(s, targets.get(s.set_target_id ?? ""), exercise),
                  )}
                >
                  {` @ ${load} ${exercise?.unit ?? "kg"}`}
                </Honey>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/** Segment · Plan · Did: each segment's time and pace, off its range in honey. */
function SegmentRows({
  found,
  targets,
  units,
}: {
  found: FinishFound;
  targets: Map<string, Target>;
  units: Units;
}) {
  const names: Record<string, string> = {
    warm_up: "Warm-up",
    rep: "Rep",
    jog: "Jog",
    cool_down: "Cool-down",
  };
  let rep = 0;
  return (
    <div className="grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-1.5 text-sm">
      <span className="text-xs font-semibold text-muted">Segment</span>
      <span className="text-xs text-muted">Plan</span>
      <span className="text-right text-xs text-muted">Did</span>
      {found.session.sets.map((s, i) => {
        const target = s.set_target_id ? targets.get(s.set_target_id) : undefined;
        const n = target?.label === "rep" ? ++rep : null;
        const metres = s.distance_m != null ? Number(s.distance_m) : null;
        const pace = segmentPace(s.duration_seconds, metres);
        const off = offPace(pace, target);
        return (
          // biome-ignore lint/suspicious/noArrayIndexKey: recorded segments, in order
          <div key={i} className="contents">
            <span>
              {target?.label ? names[target.label] : "Run"}
              {n ? ` ${n}` : ""}
            </span>
            <span className="text-faint">{target ? segmentsLine([target], units) : ""}</span>
            <span className="text-right font-semibold tabular-nums">
              {pace ? (
                <Honey on={off}>{`${paceClock(pace, units)}${paceUnit(units)}`}</Honey>
              ) : metres != null ? (
                `${distanceText(metres, units)} · time –`
              ) : (
                "–"
              )}
            </span>
          </div>
        );
      })}
      {found.session.sets.length === 0 && (
        <>
          <span>Run</span>
          <span className="text-faint" />
          <span className="text-right font-semibold tabular-nums">
            {found.session.distance_m != null
              ? distanceText(Number(found.session.distance_m), units)
              : "–"}
          </span>
        </>
      )}
    </div>
  );
}

import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Field, Icon, Sheet, dangerButton, inputClass } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  ACTIVITIES,
  type ActivityType,
  type Exercise,
  type ExerciseDraft,
  type Session,
  type SetDraft,
  type Units,
  activityLabel,
  amountLabel,
  displayDistance,
  displayLoad,
  distanceUnit,
  draftsOf,
  emptySet,
  ruckExercise,
  setsIn,
  typed,
} from "./training";

type Props = {
  date: string;
  units: Units;
  /** The session to edit; absent to record a new one. */
  session?: Session;
  /** The sheet's title for a session: its planned workout's name (T73). */
  title?: string;
  onClose: () => void;
};

const ghost =
  "inline-flex min-h-11 items-center gap-1.5 rounded-2xl px-2 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft";

// Record or edit a training session (TRN-5): its activity, and for strength its
// exercises and sets. Only the activity and date are needed (constitution 1.8);
// a blank field is unknown, never 0 (1.1). The entry's ID is chosen when the sheet
// opens, so saving again after a lost answer records the session once (3.4).
export function TrainingSheet({ date, units, session, title, onClose }: Props) {
  const queryClient = useQueryClient();
  const library = useQuery({
    queryKey: ["exercises"],
    queryFn: () => apiFetch("/api/exercises"),
  });
  const exercises = library.data?.exercises ?? [];
  const byId = new Map(exercises.map((x) => [x.id, x]));
  const ruck = ruckExercise(exercises);
  const [id] = useState(() => session?.id ?? crypto.randomUUID());
  const unit = distanceUnit(units);
  const [initial] = useState(() => ({
    activity: session?.activity_type ?? ("strength" as ActivityType),
    time: session?.local_time?.slice(0, 5) ?? "",
    minutes:
      session?.duration_seconds != null ? String(Math.round(session.duration_seconds / 60)) : "",
    distance: session?.distance_m != null ? displayDistance(session.distance_m, units) : "",
    effort: session?.effort != null ? String(session.effort) : "",
    note: session?.note ?? "",
    // The first set with a load is a ruck's pack weight, read once the library names its unit.
    weight: session?.sets.find((s) => s.load_kg != null)?.load_kg ?? null,
  }));
  const [activity, setActivity] = useState<ActivityType>(initial.activity);
  const [time, setTime] = useState(initial.time);
  const [minutes, setMinutes] = useState(initial.minutes);
  const [distance, setDistance] = useState(initial.distance);
  const [effort, setEffort] = useState(initial.effort);
  const [note, setNote] = useState(initial.note);
  // Typed in the Ruck exercise's unit; null until a recorded weight is shown in it.
  const [weight, setWeight] = useState<string | null>(initial.weight == null ? "" : null);
  if (weight === null && ruck && initial.weight != null)
    setWeight(displayLoad(initial.weight, ruck.unit));
  // Sets are sent only once the person changes one, so an edit elsewhere never
  // rewrites them (the API replaces the whole list).
  const [setsTouched, setSetsTouched] = useState(false);
  // Drafts of a recorded session wait for the library, which names each exercise.
  const [drafts, setDrafts] = useState<ExerciseDraft[] | null>(session ? null : []);
  if (drafts === null && library.data) setDrafts(draftsOf(session as Session, byId));
  const strength = activity === "strength";
  const rucking = activity === "ruck";

  const changeDrafts = (f: (all: ExerciseDraft[]) => ExerciseDraft[]) => {
    setSetsTouched(true);
    setDrafts((all) => f(all ?? []));
  };
  const updateExercise = (key: string, f: (d: ExerciseDraft) => ExerciseDraft) =>
    changeDrafts((all) => all.map((d) => (d.key === key ? f(d) : d)));
  const updateSet = (ex: string, set: string, patch: Partial<SetDraft>) =>
    updateExercise(ex, (d) => ({
      ...d,
      sets: d.sets.map((s) => (s.key === set ? { ...s, ...patch } : s)),
    }));

  const done = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["entries"] }),
      queryClient.invalidateQueries({ queryKey: ["training-sessions"] }),
      queryClient.invalidateQueries({ queryKey: ["exercise-records"] }),
    ]);
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      const typedMinutes = typed(minutes);
      const typedDistance = typed(distance);
      const typedEffort = typed(effort);
      const fields = {
        local_time: time ? `${time}:00` : null,
        activity_type: activity,
        duration_seconds: typedMinutes === null ? null : Math.round(Number(typedMinutes) * 60),
        distance: typedDistance === null ? null : { value: typedDistance, unit },
        effort: typedEffort === null ? null : Number(typedEffort),
        note: note.trim() || null,
      };
      // A ruck's one Ruck set holds its pack weight with its time and distance,
      // so the Ruck exercise's history has them too. Other sets are kept as they were.
      const typedWeight = typed(weight ?? "");
      const shownWeight =
        initial.weight == null ? "" : displayLoad(initial.weight, ruck?.unit ?? "kg");
      // A weight left as shown is resent in kg as stored, not as its rounding.
      const ruckLoad = (value: string, unit: "kg" | "lb") =>
        initial.weight != null && weight === shownWeight
          ? { value: initial.weight, unit: "kg" as const }
          : { value, unit };
      const ruckSets =
        rucking && ruck && (typedWeight ?? typedMinutes ?? typedDistance) !== null
          ? [
              {
                exercise_id: ruck.id,
                set_type: "working" as const,
                ...(fields.duration_seconds === null
                  ? {}
                  : { duration_seconds: fields.duration_seconds }),
                ...(fields.distance === null ? {} : { distance: fields.distance }),
                ...(typedWeight === null ? {} : { load: ruckLoad(typedWeight, ruck.unit) }),
              },
            ]
          : [];
      const otherSets = () =>
        setsIn(
          (drafts ?? []).filter((d) => d.exerciseId !== ruck?.id),
          byId,
        );
      if (!session) {
        await apiFetch("/api/training-sessions", {
          method: "post",
          body: {
            id,
            local_date: date,
            ...fields,
            distance: strength ? null : fields.distance,
            sets: strength ? setsIn(drafts ?? [], byId) : ruckSets,
          },
        });
        return;
      }
      // Only what the person changed, so an estimate they left alone keeps its
      // mark and a value is never rewritten as its rounding (TDD 5.3).
      const body: Record<string, unknown> = {};
      if (time !== initial.time) body.local_time = fields.local_time;
      if (activity !== initial.activity) body.activity_type = activity;
      if (minutes !== initial.minutes) body.duration_seconds = fields.duration_seconds;
      if (distance !== initial.distance) body.distance = fields.distance;
      if (effort !== initial.effort) body.effort = fields.effort;
      if (note !== initial.note) body.note = fields.note;
      if (setsTouched) body.sets = setsIn(drafts ?? [], byId);
      else if (
        (rucking || initial.activity === "ruck") &&
        (activity !== initial.activity ||
          minutes !== initial.minutes ||
          distance !== initial.distance ||
          (weight ?? "") !== shownWeight)
      )
        body.sets = [...otherSets(), ...ruckSets];
      await apiFetch("/api/training-sessions/{entry_id}", {
        method: "patch",
        params: { entry_id: id },
        body: body as never,
      });
    },
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/entries/{entry_id}", { method: "delete", params: { entry_id: id } }),
    onSuccess: done,
  });
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;

  return (
    <Sheet
      title={
        session ? (title ?? `${activityLabel(session.activity_type)} workout`) : "Log a workout"
      }
      busy={busy}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        session && (
          <button
            type="button"
            disabled={busy}
            onClick={() => remove.mutate()}
            className={dangerButton}
          >
            {remove.isPending ? "Deleting…" : "Delete"}
          </button>
        )
      }
    >
      <div className="grid grid-cols-[minmax(0,1fr)_8rem] gap-3">
        <Field id="training-activity" label="Activity">
          <select
            id="training-activity"
            value={activity}
            onChange={(event) => setActivity(event.target.value as ActivityType)}
            className={inputClass}
          >
            {ACTIVITIES.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
              </option>
            ))}
          </select>
        </Field>
        <Field id="training-time" label="Time">
          <input
            id="training-time"
            type="time"
            value={time}
            onChange={(event) => setTime(event.target.value)}
            className={inputClass}
          />
        </Field>
      </div>
      <div
        className={`grid gap-3 ${strength || (rucking && ruck) ? "grid-cols-2" : "grid-cols-3"}`}
      >
        <Field id="training-minutes" label="Minutes">
          <input
            id="training-minutes"
            inputMode="decimal"
            autoComplete="off"
            placeholder="—"
            value={minutes}
            onChange={(event) => setMinutes(event.target.value)}
            className={`${inputClass} tabular-nums`}
          />
        </Field>
        {!strength && (
          <Field id="training-distance" label={unit === "mi" ? "Miles" : "Kilometres"}>
            <input
              id="training-distance"
              inputMode="decimal"
              autoComplete="off"
              placeholder="—"
              value={distance}
              onChange={(event) => setDistance(event.target.value)}
              className={`${inputClass} tabular-nums`}
            />
          </Field>
        )}
        {rucking && ruck && (
          <Field id="training-weight" label={`Pack weight (${ruck.unit})`}>
            <input
              id="training-weight"
              inputMode="decimal"
              autoComplete="off"
              placeholder="—"
              value={weight ?? ""}
              onChange={(event) => setWeight(event.target.value)}
              className={`${inputClass} tabular-nums`}
            />
          </Field>
        )}
        <Field id="training-effort" label="Effort 1–10">
          <input
            id="training-effort"
            inputMode="numeric"
            autoComplete="off"
            placeholder="—"
            value={effort}
            onChange={(event) => setEffort(event.target.value)}
            className={`${inputClass} tabular-nums`}
          />
        </Field>
      </div>

      {strength &&
        (library.isError ? (
          <FailureNote>Koach couldn't load your exercises. Close and open this again.</FailureNote>
        ) : drafts === null || !library.data ? (
          <p className="text-sm text-muted">Loading your exercises…</p>
        ) : (
          <div className="space-y-3">
            {drafts.map((draft, index) => (
              <ExerciseBlock
                key={draft.key}
                index={index}
                draft={draft}
                exercises={exercises}
                exercise={byId.get(draft.exerciseId)}
                onExercise={(exerciseId) =>
                  updateExercise(draft.key, (d) => ({ ...d, exerciseId }))
                }
                onSet={(set, patch) => updateSet(draft.key, set, patch)}
                onSets={(f) => updateExercise(draft.key, (d) => ({ ...d, sets: f(d.sets) }))}
                onRemove={() => changeDrafts((all) => all.filter((d) => d.key !== draft.key))}
              />
            ))}
            <button
              type="button"
              disabled={exercises.length === 0}
              onClick={() =>
                changeDrafts((all) => [
                  ...all,
                  {
                    key: crypto.randomUUID(),
                    exerciseId: exercises[0]?.id ?? "",
                    sets: [emptySet()],
                  },
                ])
              }
              className="inline-flex min-h-11 w-full items-center justify-center gap-1.5 rounded-2xl bg-cream-deep px-4 text-sm font-semibold text-ink [@media(hover:hover)]:hover:bg-line"
            >
              <Icon name="plus" /> Add exercise
            </button>
            <p className="text-xs text-muted">
              Blank sets are left out. W marks a warm-up set, which never counts toward records.
            </p>
          </div>
        ))}

      <Field id="training-note" label="Note">
        <textarea
          id="training-note"
          rows={2}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          className={`${inputClass} py-2`}
        />
      </Field>

      {failed && (
        <FailureNote>
          {failed instanceof ApiError && failed.status === 422
            ? "Check the numbers: effort is 1 to 10, and amounts are 0 or more."
            : failed instanceof ApiError && failed.status === 409
              ? "Koach saved this workout before your last change. Open it from Today's log to change it."
              : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
    </Sheet>
  );
}

function ExerciseBlock({
  index,
  draft,
  exercises,
  exercise,
  onExercise,
  onSet,
  onSets,
  onRemove,
}: {
  index: number;
  draft: ExerciseDraft;
  exercises: Exercise[];
  exercise: Exercise | undefined;
  onExercise: (id: string) => void;
  onSet: (set: string, patch: Partial<SetDraft>) => void;
  onSets: (f: (sets: SetDraft[]) => SetDraft[]) => void;
  onRemove: () => void;
}) {
  const name = exercise?.name ?? `exercise ${index + 1}`;
  const measured = amountLabel(exercise?.measured_by ?? "reps");
  const bodyweight = exercise?.load_convention === "bodyweight_plus";
  const unit = exercise?.unit ?? "kg";
  let working = 0;
  return (
    <div className="rounded-2xl bg-cream p-3">
      <div className="flex items-center gap-2">
        <select
          aria-label={`Exercise ${index + 1}`}
          value={draft.exerciseId}
          onChange={(event) => onExercise(event.target.value)}
          className={`${inputClass} min-w-0 flex-1 font-semibold`}
        >
          {exercises.map((x) => (
            <option key={x.id} value={x.id}>
              {x.name}
            </option>
          ))}
        </select>
        <button
          type="button"
          aria-label={`Remove ${name}`}
          onClick={onRemove}
          className="grid size-11 shrink-0 place-items-center rounded-full text-muted [@media(hover:hover)]:hover:bg-line"
        >
          <Icon name="close" />
        </button>
      </div>
      <p className="mt-1 text-xs text-muted">
        {measured[0].toUpperCase() + measured.slice(1)}, then load in {unit}
        {exercise?.load_convention === "per_hand" && ", per hand"}
        {bodyweight && ", added to bodyweight"}
      </p>
      <ol className="mt-2 space-y-2">
        {draft.sets.map((set) => {
          if (set.type === "working") working += 1;
          const label = set.type === "warm_up" ? "W" : String(working);
          const spoken = `${name} set ${set.type === "warm_up" ? "W" : working}`;
          return (
            <li
              key={set.key}
              className="grid grid-cols-[2.75rem_minmax(0,1fr)_auto_minmax(0,1.3fr)_minmax(0,1fr)_2.75rem] items-center gap-1.5"
            >
              <button
                type="button"
                aria-label={`${spoken}: ${set.type === "warm_up" ? "warm-up" : "working"}. Tap to switch.`}
                onClick={() =>
                  onSet(set.key, {
                    type: set.type === "warm_up" ? "working" : "warm_up",
                    effort: "",
                  })
                }
                className={`grid size-11 place-items-center rounded-xl text-xs font-semibold ${
                  set.type === "warm_up" ? "bg-honey-soft text-honey" : "bg-card text-muted"
                }`}
              >
                {label}
              </button>
              <input
                inputMode={exercise?.measured_by === "reps" ? "numeric" : "decimal"}
                autoComplete="off"
                placeholder={
                  exercise?.measured_by === "time"
                    ? "s"
                    : exercise?.measured_by === "distance"
                      ? "m"
                      : "reps"
                }
                aria-label={`${spoken} ${measured}`}
                value={set.amount}
                onChange={(event) => onSet(set.key, { amount: event.target.value })}
                className={`${inputClass} px-2 tabular-nums`}
              />
              <span aria-hidden="true" className="text-xs text-muted">
                ×
              </span>
              {set.bodyweight ? (
                <button
                  type="button"
                  aria-pressed="true"
                  aria-label={`${spoken}: bodyweight. Tap to add load.`}
                  onClick={() => onSet(set.key, { bodyweight: false })}
                  className="min-h-11 min-w-0 rounded-xl border border-pine bg-pine-soft px-1 text-xs font-semibold text-pine-strong"
                >
                  Bodyweight
                </button>
              ) : (
                <span className="flex min-w-0 gap-1">
                  {bodyweight && (
                    <button
                      type="button"
                      aria-pressed="false"
                      aria-label={`${spoken}: bodyweight`}
                      onClick={() => onSet(set.key, { bodyweight: true, load: "" })}
                      className="min-h-11 shrink-0 rounded-xl bg-cream-deep px-1.5 text-2xs font-semibold text-muted"
                    >
                      BW
                    </button>
                  )}
                  <input
                    inputMode="decimal"
                    autoComplete="off"
                    placeholder={bodyweight ? "+" : unit}
                    aria-label={`${spoken} load in ${unit}${bodyweight ? ", added" : ""}`}
                    value={set.load}
                    onChange={(event) => onSet(set.key, { load: event.target.value })}
                    className={`${inputClass} min-w-0 px-2 tabular-nums`}
                  />
                </span>
              )}
              {set.type === "warm_up" ? (
                <span />
              ) : (
                <input
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="RPE"
                  aria-label={`${spoken} effort, optional`}
                  value={set.effort}
                  onChange={(event) => onSet(set.key, { effort: event.target.value })}
                  className={`${inputClass} px-2 tabular-nums`}
                />
              )}
              <button
                type="button"
                aria-label={`Remove ${spoken}`}
                onClick={() => onSets((sets) => sets.filter((s) => s.key !== set.key))}
                className="grid size-11 place-items-center rounded-full text-muted [@media(hover:hover)]:hover:bg-line"
              >
                <Icon name="close" />
              </button>
            </li>
          );
        })}
      </ol>
      <div className="mt-1 flex gap-1">
        <button
          type="button"
          aria-label={`Add a set of ${name}`}
          onClick={() => onSets((sets) => [...sets, emptySet()])}
          className={`${ghost} -ml-2`}
        >
          <Icon name="plus" /> Add set
        </button>
        <button
          type="button"
          aria-label={`Add a warm-up set of ${name}`}
          onClick={() => onSets((sets) => [emptySet("warm_up"), ...sets])}
          className={ghost}
        >
          <Icon name="plus" /> Warm-up
        </button>
      </div>
    </div>
  );
}

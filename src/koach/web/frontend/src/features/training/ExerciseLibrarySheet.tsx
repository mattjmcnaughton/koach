import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Field, Sheet, inputClass } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { FormCues } from "./FormCues";
import { TrainingMaxes } from "./TrainingMaxes";
import {
  type Exercise,
  LOAD_CONVENTIONS,
  type LoadConvention,
  type LoadUnit,
  MEASURED_BY,
  type MeasuredBy,
  recordLine,
} from "./training";

// The exercise library (TRN-1, TRN-2, TRN-8): the person's movements, seeded with
// common ones, each with its personal records. Renaming keeps history; a name
// another exercise has, in any case, is refused.
export function ExerciseLibrarySheet({ onClose }: { onClose: () => void }) {
  const library = useQuery({ queryKey: ["exercises"], queryFn: () => apiFetch("/api/exercises") });
  const [open, setOpen] = useState<string | null>(null);
  const [editing, setEditing] = useState<Exercise | "new" | null>(null);
  const exercises = library.data
    ? [...library.data.exercises].sort((a, b) => a.name.localeCompare(b.name))
    : [];

  return (
    <Sheet
      title="Exercise library"
      busy={false}
      onClose={onClose}
      onSubmit={onClose}
      submitLabel="Done"
    >
      <p className="text-sm text-muted">
        Your own movements, seeded with common ones. Renaming keeps history.
      </p>
      {editing ? (
        <ExerciseForm
          key={editing === "new" ? "new" : editing.id}
          exercise={editing === "new" ? undefined : editing}
          onDone={() => setEditing(null)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setEditing("new")}
          className="inline-flex min-h-11 w-full items-center justify-center rounded-2xl bg-cream-deep px-4 text-sm font-semibold text-ink [@media(hover:hover)]:hover:bg-line"
        >
          Add an exercise
        </button>
      )}
      {library.isError ? (
        <FailureNote>Koach couldn't load your exercises. Close and open this again.</FailureNote>
      ) : !library.data ? (
        <p className="text-sm text-muted">Loading your exercises…</p>
      ) : (
        <ul aria-label="Exercises" className="-mx-2 divide-y divide-line">
          {exercises.map((x) => (
            <li key={x.id} className="px-2 py-1">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  aria-expanded={open === x.id}
                  onClick={() => setOpen(open === x.id ? null : x.id)}
                  className="min-h-11 min-w-0 flex-1 rounded-xl py-1 text-left"
                >
                  <span className="block text-sm font-semibold">{x.name}</span>
                  <span className="block text-xs text-muted">
                    {MEASURED_BY.find((m) => m.id === x.measured_by)?.label} ·{" "}
                    {LOAD_CONVENTIONS.find((c) => c.id === x.load_convention)?.label} · {x.unit}
                  </span>
                </button>
                <button
                  type="button"
                  aria-label={`Edit ${x.name}`}
                  onClick={() => setEditing(x)}
                  className="inline-flex min-h-11 items-center rounded-2xl px-3 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
                >
                  Edit
                </button>
              </div>
              {open === x.id && (
                <>
                  <Records exercise={x} />
                  <section
                    aria-label={`${x.name} form cues`}
                    className="mb-2 space-y-1.5 rounded-2xl bg-cream p-3"
                  >
                    <p className="text-sm font-semibold">Form cues</p>
                    <FormCues exercise={x} />
                  </section>
                  {x.measured_by === "reps" && <TrainingMaxes exercise={x} />}
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}

function Records({ exercise }: { exercise: Exercise }) {
  const records = useQuery({
    queryKey: ["exercise-records", exercise.id],
    queryFn: () =>
      apiFetch("/api/exercises/{exercise_id}/records", { params: { exercise_id: exercise.id } }),
  });
  if (records.isError)
    return <FailureNote>Koach couldn't load the records for {exercise.name}.</FailureNote>;
  if (!records.data) return <p className="mb-2 text-xs text-muted">Loading records…</p>;
  if (records.data.records.length === 0)
    return <p className="mb-2 text-xs text-faint">Nothing recorded yet.</p>;
  return (
    <dl
      aria-label={`Records for ${exercise.name}`}
      className="mb-2 space-y-1 rounded-2xl bg-cream p-3 text-xs"
    >
      {records.data.records.map((record, i) => {
        const line = recordLine(record, exercise);
        return (
          // Records come back in a fixed order, so the index is a stable key.
          // biome-ignore lint/suspicious/noArrayIndexKey: see above
          <div key={i} className="flex justify-between gap-2">
            <dt className="text-muted">{line.label}</dt>
            <dd className="tabular-nums">{line.value}</dd>
          </div>
        );
      })}
    </dl>
  );
}

function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { id: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="space-y-1.5">
      <legend className="text-sm font-semibold">{label}</legend>
      <div className="flex flex-wrap gap-1.5">
        {options.map((o) => (
          <button
            key={o.id}
            type="button"
            aria-pressed={value === o.id}
            onClick={() => onChange(o.id)}
            className={`min-h-11 rounded-xl border px-3 text-sm font-semibold ${
              value === o.id
                ? "border-transparent bg-pine-soft text-pine-strong"
                : "border-transparent bg-cream-deep text-muted"
            }`}
          >
            {o.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function ExerciseForm({ exercise, onDone }: { exercise?: Exercise; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [id] = useState(() => exercise?.id ?? crypto.randomUUID());
  const [name, setName] = useState(exercise?.name ?? "");
  const [measuredBy, setMeasuredBy] = useState<MeasuredBy>(exercise?.measured_by ?? "reps");
  const [convention, setConvention] = useState<LoadConvention>(
    exercise?.load_convention ?? "total",
  );
  const [unit, setUnit] = useState<LoadUnit>(exercise?.unit ?? "lb");
  const save = useMutation({
    mutationFn: async () => {
      const fields = { name: name.trim(), load_convention: convention, unit };
      if (!exercise) {
        await apiFetch("/api/exercises", {
          method: "post",
          body: { id, measured_by: measuredBy, ...fields },
        });
        return;
      }
      // How an exercise is measured is sent only when it changed, since it is
      // fixed once sets are recorded.
      await apiFetch("/api/exercises/{exercise_id}", {
        method: "patch",
        params: { exercise_id: id },
        body: measuredBy === exercise.measured_by ? fields : { ...fields, measured_by: measuredBy },
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["exercises"] });
      onDone();
    },
  });
  const error = save.error;
  return (
    <div className="space-y-3 rounded-2xl bg-cream p-3">
      <Field id="exercise-name" label="Name">
        <input
          id="exercise-name"
          value={name}
          autoComplete="off"
          placeholder="Bulgarian split squat"
          onChange={(event) => setName(event.target.value)}
          className={inputClass}
        />
      </Field>
      <Choice
        label="Measured by"
        value={measuredBy}
        options={MEASURED_BY}
        onChange={setMeasuredBy}
      />
      <Choice
        label="Load is stated as"
        value={convention}
        options={LOAD_CONVENTIONS}
        onChange={setConvention}
      />
      <Choice
        label="Unit"
        value={unit}
        options={[
          { id: "lb", label: "lb" },
          { id: "kg", label: "kg" },
        ]}
        onChange={setUnit}
      />
      {error && (
        <FailureNote>
          {error instanceof ApiError && error.code === "exercise_name_taken"
            ? `Your library already has ${name.trim()}.`
            : error instanceof ApiError && error.code === "exercise_measured_by_fixed"
              ? "This exercise has recorded sets, a training max, is in a workout, or a goal reads it, so how it is measured stays."
              : error instanceof ApiError && error.status === 422
                ? "Name the exercise."
                : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
      <div className="flex justify-end gap-2">
        <button
          type="button"
          onClick={onDone}
          className="inline-flex min-h-11 items-center rounded-2xl bg-cream-deep px-4 text-sm font-semibold"
        >
          Cancel
        </button>
        <button
          type="button"
          disabled={save.isPending}
          onClick={() => save.mutate()}
          className="inline-flex min-h-11 items-center rounded-2xl bg-pine px-5 text-sm font-semibold text-on-pine disabled:opacity-50"
        >
          {save.isPending ? "Saving…" : exercise ? "Save exercise" : "Add exercise"}
        </button>
      </div>
    </div>
  );
}

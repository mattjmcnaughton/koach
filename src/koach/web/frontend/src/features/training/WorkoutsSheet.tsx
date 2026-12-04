import {
  MAX_RULE,
  type Rule,
  ruleFor,
  rulesKey,
  useRules,
  writeRule,
} from "@/features/progression/rules";
import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Field, Sheet, dangerButton, inputClass } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Plus } from "./TrainingSheet";
import {
  type TargetDraft,
  type Template,
  type TemplateExerciseDraft,
  type WorkoutExerciseIn,
  emptyTarget,
  exercisesIn,
  repeatTarget,
  takesPercent,
  templateDrafts,
  templateSummary,
} from "./templates";
import {
  ACTIVITIES,
  type ActivityType,
  type Exercise,
  activityLabel,
  amountLabel,
} from "./training";

const ghost =
  "inline-flex min-h-11 items-center gap-1.5 rounded-2xl px-2 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft";

// Your workouts (TRN-3): the templates a planned workout copies its targets from
// (TRN-4). The list opens one template's editor; saving sends its whole list.
export function WorkoutsSheet({ onClose }: { onClose: () => void }) {
  const templates = useQuery({
    queryKey: ["templates"],
    queryFn: () => apiFetch("/api/templates"),
  });
  const library = useQuery({ queryKey: ["exercises"], queryFn: () => apiFetch("/api/exercises") });
  const rules = useRules();
  const [editing, setEditing] = useState<Template | "new" | null>(null);
  const byId = new Map((library.data?.exercises ?? []).map((x) => [x.id, x]));
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const units = profile.data?.units ?? "metric";

  // A rule failing to load costs only the rule fields, never the workouts.
  if (editing && library.data && (rules.data || rules.isError))
    return (
      <TemplateSheet
        template={editing === "new" ? undefined : editing}
        rules={rules.data?.rules ?? null}
        exercises={[...library.data.exercises].sort((a, b) => a.name.localeCompare(b.name))}
        onClose={() => setEditing(null)}
      />
    );
  return (
    <Sheet
      title="Your workouts"
      busy={false}
      onClose={onClose}
      onSubmit={onClose}
      submitLabel="Done"
    >
      <button
        type="button"
        disabled={!library.data}
        onClick={() => setEditing("new")}
        className="inline-flex min-h-11 w-full items-center justify-center gap-1.5 rounded-2xl bg-cream-deep px-4 text-sm font-semibold text-ink [@media(hover:hover)]:hover:bg-line"
      >
        <Plus /> New workout
      </button>
      {templates.isError || library.isError ? (
        <FailureNote>Koach couldn't load your workouts. Close and open this again.</FailureNote>
      ) : !templates.data || !library.data ? (
        <p className="text-sm text-muted">Loading your workouts…</p>
      ) : templates.data.templates.length === 0 ? (
        <p className="text-sm text-muted">No workouts yet.</p>
      ) : (
        <ul aria-label="Workouts" className="-mx-2 divide-y divide-line">
          {templates.data.templates.map((t) => (
            <li key={t.id}>
              <button
                type="button"
                onClick={() => setEditing(t)}
                className="min-h-11 w-full rounded-xl px-2 py-2 text-left [@media(hover:hover)]:hover:bg-cream"
              >
                <span className="block text-sm font-semibold">{t.name}</span>
                <span className="block truncate text-xs text-muted">
                  {activityLabel(t.activity_type)} · {templateSummary(t, byId, units)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}

function TemplateSheet({
  template,
  rules,
  exercises,
  onClose,
}: {
  template?: Template;
  /** Null when they couldn't load: the editor then neither shows nor writes rules. */
  rules: Rule[] | null;
  exercises: Exercise[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const byId = new Map(exercises.map((x) => [x.id, x]));
  // Chosen when the sheet opens, so saving again after a lost answer creates once.
  const [id] = useState(() => template?.id ?? crypto.randomUUID());
  const [name, setName] = useState(template?.name ?? "");
  const [activity, setActivity] = useState<ActivityType>(template?.activity_type ?? "strength");
  const [drafts, setListDrafts] = useState<TemplateExerciseDraft[]>(() =>
    template
      ? templateDrafts(template, byId).map((d, i) => ({
          ...d,
          rule: ruleFor(rules ?? [], { workout_exercise_id: template.exercises[i].id })?.text ?? "",
        }))
      : [],
  );
  const [problem, setProblem] = useState<string | null>(null);
  // A problem shown is about the list as it was; any change clears it.
  const setDrafts = (f: (all: TemplateExerciseDraft[]) => TemplateExerciseDraft[]) => {
    setProblem(null);
    setListDrafts(f);
  };
  const strength = activity === "strength";

  const done = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["templates"] }),
      queryClient.invalidateQueries({ queryKey: rulesKey }),
    ]);
    onClose();
  };
  const save = useMutation({
    mutationFn: async (list: WorkoutExerciseIn[]) => {
      const body = { name: name.trim(), activity_type: activity, exercises: list };
      const saved = template
        ? await apiFetch("/api/templates/{template_id}", {
            method: "patch",
            params: { template_id: id },
            body,
          })
        : await apiFetch("/api/templates", { method: "post", body: { id, ...body } });
      if (!rules) return;
      // Saving replaced the list, in the order sent, and each rule followed its
      // exercise (T50). Read where they are now and make each row's rule read
      // what was typed. A retry finds what an earlier try wrote, so IDs can be new.
      const now = (await apiFetch("/api/progression-rules")).rules;
      for (const [i, row] of saved.exercises.entries()) {
        const scope = { workout_exercise_id: row.id };
        await writeRule(ruleFor(now, scope), scope, drafts[i]?.rule ?? "", crypto.randomUUID());
      }
    },
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/templates/{template_id}", { method: "delete", params: { template_id: id } }),
    onSuccess: done,
  });
  const submit = () => {
    if (!name.trim()) return setProblem("Name the workout.");
    // The list is kept whatever the activity, as the API keeps it.
    const list = exercisesIn(drafts, byId);
    if (typeof list === "string") return setProblem(list);
    setProblem(null);
    save.mutate(list);
  };
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;

  return (
    <Sheet
      title={template ? template.name : "New workout"}
      busy={busy}
      onClose={onClose}
      onSubmit={submit}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        template && (
          <button
            type="button"
            disabled={busy}
            onClick={() => remove.mutate()}
            className={dangerButton}
          >
            {remove.isPending ? "Removing…" : "Remove"}
          </button>
        )
      }
    >
      {template && (
        <p className="text-sm text-muted">Workouts already planned keep their own copy.</p>
      )}
      <div className="grid grid-cols-[minmax(0,1fr)_8rem] gap-3">
        <Field id="template-name" label="Name">
          <input
            id="template-name"
            value={name}
            autoComplete="off"
            placeholder="Strength A"
            onChange={(event) => setName(event.target.value)}
            className={inputClass}
          />
        </Field>
        <Field id="template-activity" label="Activity">
          <select
            id="template-activity"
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
      </div>
      {strength && (
        <ExerciseListEditor
          drafts={drafts}
          exercises={exercises}
          setDrafts={setDrafts}
          withRules={rules !== null}
        />
      )}
      {(problem || failed) && (
        <FailureNote>
          {problem ??
            (failed instanceof ApiError && failed.status === 409
              ? "This workout changed while you were editing. Save again to keep your version."
              : failed instanceof ApiError && failed.status === 422
                ? (failed.details[0]?.problem ?? "Check the sets.")
                : "That didn't reach Koach. What you typed is still here.")}
        </FailureNote>
      )}
    </Sheet>
  );
}

/**
 * A workout's exercises and set targets as typed, with "Add exercise": a
 * template's (TRN-3), or one planned workout's own copy (PROP-2). Only a
 * template's exercises hold a progression rule (TRN-9), so `withRules` there.
 */
export function ExerciseListEditor({
  drafts,
  exercises,
  setDrafts,
  withRules = false,
}: {
  drafts: TemplateExerciseDraft[];
  exercises: Exercise[];
  setDrafts: (f: (all: TemplateExerciseDraft[]) => TemplateExerciseDraft[]) => void;
  withRules?: boolean;
}) {
  const byId = new Map(exercises.map((x) => [x.id, x]));
  return (
    <div className="space-y-3">
      {drafts.map((draft, index) => (
        <TargetsBlock
          key={draft.key}
          index={index}
          draft={draft}
          exercises={exercises}
          exercise={byId.get(draft.exerciseId)}
          withRule={withRules}
          onChange={(f) => setDrafts((all) => all.map((d) => (d.key === draft.key ? f(d) : d)))}
          onRemove={() => setDrafts((all) => all.filter((d) => d.key !== draft.key))}
        />
      ))}
      <button
        type="button"
        disabled={exercises.length === 0}
        onClick={() =>
          setDrafts((all) => [
            ...all,
            {
              key: crypto.randomUUID(),
              exerciseId: exercises[0]?.id ?? "",
              sets: [emptyTarget()],
            },
          ])
        }
        className="inline-flex min-h-11 w-full items-center justify-center gap-1.5 rounded-2xl bg-cream-deep px-4 text-sm font-semibold text-ink [@media(hover:hover)]:hover:bg-line"
      >
        <Plus /> Add exercise
      </button>
      <p className="text-xs text-muted">
        Reps as 5, a range as 8–12, or AMRAP. Load and rest are optional.
      </p>
    </div>
  );
}

function TargetsBlock({
  index,
  draft,
  exercises,
  exercise,
  withRule,
  onChange,
  onRemove,
}: {
  index: number;
  draft: TemplateExerciseDraft;
  exercises: Exercise[];
  exercise: Exercise | undefined;
  withRule: boolean;
  onChange: (f: (d: TemplateExerciseDraft) => TemplateExerciseDraft) => void;
  onRemove: () => void;
}) {
  const name = exercise?.name ?? `exercise ${index + 1}`;
  const measured = amountLabel(exercise?.measured_by ?? "reps");
  const unit = exercise?.unit ?? "kg";
  const setTarget = (key: string, patch: Partial<TargetDraft>) =>
    onChange((d) => ({ ...d, sets: d.sets.map((s) => (s.key === key ? { ...s, ...patch } : s)) }));
  let working = 0;
  return (
    <div className="rounded-2xl bg-cream p-3">
      <div className="flex items-center gap-2">
        <select
          aria-label={`Exercise ${index + 1}`}
          value={draft.exerciseId}
          onChange={(event) => onChange((d) => ({ ...d, exerciseId: event.target.value }))}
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
          <span aria-hidden="true">×</span>
        </button>
      </div>
      <p className="mt-1 text-xs text-muted">
        {measured[0].toUpperCase() + measured.slice(1)}, load in {unit}
        {exercise?.load_convention === "per_hand" && " per hand"}
        {exercise?.load_convention === "bodyweight_plus" && " added"}
        {exercise && takesPercent(exercise) && " or % of training max"}, rest in seconds
      </p>
      <ol className="mt-2 space-y-2">
        {draft.sets.map((set) => {
          if (set.type === "working") working += 1;
          const label = set.type === "warm_up" ? "W" : String(working);
          const spoken = `${name} set ${label}`;
          return (
            <li
              key={set.key}
              className="grid grid-cols-[2.75rem_minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_2.75rem] items-center gap-1.5"
            >
              <button
                type="button"
                aria-label={`${spoken}: ${set.type === "warm_up" ? "warm-up" : "working"}. Tap to switch.`}
                onClick={() =>
                  setTarget(set.key, { type: set.type === "warm_up" ? "working" : "warm_up" })
                }
                className={`grid size-11 place-items-center rounded-xl text-xs font-semibold ${
                  set.type === "warm_up" ? "bg-honey-soft text-honey" : "bg-card text-muted"
                }`}
              >
                {label}
              </button>
              <input
                autoComplete="off"
                inputMode={exercise?.measured_by === "reps" ? "text" : "decimal"}
                placeholder={
                  exercise?.measured_by === "time"
                    ? "s"
                    : exercise?.measured_by === "distance"
                      ? "m"
                      : "reps"
                }
                aria-label={`${spoken} ${measured}`}
                value={set.amount}
                onChange={(event) => setTarget(set.key, { amount: event.target.value })}
                className={`${inputClass} px-2 tabular-nums`}
              />
              <input
                autoComplete="off"
                inputMode="decimal"
                placeholder={unit}
                aria-label={`${spoken} load in ${unit}, optional`}
                value={set.load}
                onChange={(event) => setTarget(set.key, { load: event.target.value })}
                className={`${inputClass} px-2 tabular-nums`}
              />
              <input
                autoComplete="off"
                inputMode="numeric"
                placeholder="rest"
                aria-label={`${spoken} rest in seconds, optional`}
                value={set.rest}
                onChange={(event) => setTarget(set.key, { rest: event.target.value })}
                className={`${inputClass} px-2 tabular-nums`}
              />
              <button
                type="button"
                aria-label={`Remove ${spoken}`}
                onClick={() =>
                  onChange((d) => ({ ...d, sets: d.sets.filter((s) => s.key !== set.key) }))
                }
                className="grid size-11 place-items-center rounded-full text-muted [@media(hover:hover)]:hover:bg-line"
              >
                <span aria-hidden="true">×</span>
              </button>
            </li>
          );
        })}
      </ol>
      <div className="mt-1 flex gap-1">
        <button
          type="button"
          aria-label={`Add a set of ${name}`}
          onClick={() =>
            onChange((d) => ({
              ...d,
              sets: [
                ...d.sets,
                repeatTarget([...d.sets].reverse().find((s) => s.type === "working")),
              ],
            }))
          }
          className={`${ghost} -ml-2`}
        >
          <Plus /> Add set
        </button>
        <button
          type="button"
          aria-label={`Add a warm-up set of ${name}`}
          onClick={() => onChange((d) => ({ ...d, sets: [emptyTarget("warm_up"), ...d.sets] }))}
          className={ghost}
        >
          <Plus /> Warm-up
        </button>
      </div>
      {withRule && (
        <>
          <label
            htmlFor={`${draft.key}-rule`}
            className="mt-1 block text-xs font-semibold text-muted"
          >
            Progression rule<span className="sr-only"> for {name}</span> (optional)
          </label>
          <textarea
            id={`${draft.key}-rule`}
            value={draft.rule ?? ""}
            maxLength={MAX_RULE}
            rows={1}
            placeholder="Add 5 lb when all sets hit reps"
            onChange={(event) => onChange((d) => ({ ...d, rule: event.target.value }))}
            className={`${inputClass} mt-1 min-h-11 py-2.5 text-sm [field-sizing:content]`}
          />
        </>
      )}
    </div>
  );
}

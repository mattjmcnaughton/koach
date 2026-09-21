import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import { templateKeys } from "../lib/templates";
import type { ActivityType, WorkoutTemplate } from "../lib/templates";
import { emptyExercise, initialDraft, templateRequest } from "./template-draft";
import type { ExerciseDraft } from "./template-draft";
import { CardioFields, StrengthFields } from "./template-fields";

export function TemplateNewPage() {
  const navigate = useNavigate();
  return (
    <main className="journal-page">
      <div className="season-ledger">
        <Link className="text-link back-link" to="/templates">
          All templates
        </Link>
        <h1>New template</h1>
        <TemplateEditor
          onSaved={(template) =>
            navigate({ to: "/templates/$templateId", params: { templateId: template.id } })
          }
          onCancel={() => navigate({ to: "/templates" })}
        />
      </div>
    </main>
  );
}

export function TemplateEditor({
  template,
  onSaved,
  onCancel,
}: {
  template?: WorkoutTemplate;
  onSaved: (template: WorkoutTemplate) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState(() => initialDraft(template));
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: () =>
      apiFetch<WorkoutTemplate>(
        template ? `/api/v1/templates/${template.id}` : "/api/v1/templates",
        {
          method: template ? "PATCH" : "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(templateRequest(draft)),
        },
      ),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries({ queryKey: templateKeys.all });
      onSaved(saved);
    },
  });
  function replaceActivity(activityType: ActivityType) {
    setDraft((current) => ({
      ...current,
      activityType,
      exercises: [emptyExercise()],
      duration: "",
      distance: "",
      distanceUnit: "km",
    }));
  }
  function updateExercise(index: number, exercise: ExerciseDraft) {
    setDraft((current) => ({
      ...current,
      exercises: current.exercises.map((item, itemIndex) =>
        itemIndex === index ? exercise : item,
      ),
    }));
  }
  function moveExercise(index: number, direction: -1 | 1) {
    setDraft((current) => {
      const exercises = [...current.exercises];
      [exercises[index], exercises[index + direction]] = [
        exercises[index + direction],
        exercises[index],
      ];
      return { ...current, exercises };
    });
  }
  return (
    <form
      className="journal-form template-form"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <label htmlFor="template-name">Template name</label>
      <input
        id="template-name"
        required
        maxLength={120}
        value={draft.name}
        onChange={(event) => setDraft({ ...draft, name: event.target.value })}
      />
      <label htmlFor="activity-type">Activity type</label>
      <select
        id="activity-type"
        value={draft.activityType}
        onChange={(event) => replaceActivity(event.target.value as ActivityType)}
      >
        <option value="strength">Strength</option>
        <option value="run">Run</option>
        <option value="ride">Ride</option>
        <option value="ruck">Ruck</option>
        <option value="walk">Walk</option>
        <option value="other">Other</option>
      </select>
      {draft.activityType === "strength" ? (
        <StrengthFields
          draft={draft}
          updateExercise={updateExercise}
          moveExercise={moveExercise}
          addExercise={() =>
            setDraft({ ...draft, exercises: [...draft.exercises, emptyExercise()] })
          }
          removeExercise={(index) =>
            setDraft({
              ...draft,
              exercises: draft.exercises.filter((_, itemIndex) => itemIndex !== index),
            })
          }
        />
      ) : (
        <CardioFields draft={draft} onChange={setDraft} />
      )}
      {save.error ? (
        <p className="form-error" role="alert">
          {save.error.message}
        </p>
      ) : null}
      <div className="inline-actions">
        <button className="primary-button" type="submit" disabled={save.isPending}>
          Save template
        </button>
        <button className="quiet-button" type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

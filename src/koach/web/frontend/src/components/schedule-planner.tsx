import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { apiFetch } from "../lib/api";
import type { PlannedRest, PlannedWorkout } from "../lib/schedule";
import { scheduleKeys } from "../lib/schedule";
import { seasonsQueryOptions } from "../lib/seasons";
import { templatesQueryOptions } from "../lib/templates";
import type { ActivityType } from "../lib/templates";
import { emptyExercise, initialDraft, moveItem, templateRequest } from "./template-draft";
import type { ExerciseDraft } from "./template-draft";
import { CardioFields, StrengthFields } from "./template-fields";

type PlanningMode = "template" | "direct" | "rest";

export function Planner({
  plannedOn,
  currentSeasonId,
  onClose,
}: {
  plannedOn: string;
  currentSeasonId?: string;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const seasons = useQuery(seasonsQueryOptions);
  const templates = useQuery(templatesQueryOptions(false));
  const [mode, setMode] = useState<PlanningMode>("template");
  const [seasonId, setSeasonId] = useState(currentSeasonId ?? "");
  const [templateId, setTemplateId] = useState("");
  const [draft, setDraft] = useState(() => initialDraft());
  const save = useMutation({
    mutationFn: () => {
      if (mode === "rest") {
        return apiFetch<PlannedRest>("/api/v1/schedule/rest", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ season_id: seasonId, planned_on: plannedOn }),
        });
      }
      const body =
        mode === "template"
          ? { season_id: seasonId, planned_on: plannedOn, template_id: templateId }
          : { season_id: seasonId, planned_on: plannedOn, ...templateRequest(draft) };
      return apiFetch<PlannedWorkout>("/api/v1/schedule/workouts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.all });
      onClose();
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

  return (
    <form
      className="planner-form"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <h2>Plan {plannedOn}</h2>
      <label>
        Season
        <select
          required
          disabled={seasons.isPending}
          value={seasonId}
          onChange={(event) => setSeasonId(event.target.value)}
        >
          <option value="" disabled>
            Choose a season
          </option>
          {seasons.data?.map((season) => (
            <option key={season.id} value={season.id}>
              {season.name}
            </option>
          ))}
        </select>
      </label>
      {seasons.isPending ? <output>Loading seasons…</output> : null}
      {seasons.error ? (
        <p className="form-error" role="alert">
          {seasons.error.message}
        </p>
      ) : null}
      {seasons.data?.length === 0 ? (
        <p className="empty-note">Create a season before planning a date.</p>
      ) : null}
      <fieldset className="mode-picker">
        <legend>What belongs on this date?</legend>
        <label>
          <input
            type="radio"
            name={`mode-${plannedOn}`}
            checked={mode === "template"}
            onChange={() => setMode("template")}
          />
          Use a template
        </label>
        <label>
          <input
            type="radio"
            name={`mode-${plannedOn}`}
            checked={mode === "direct"}
            onChange={() => setMode("direct")}
          />
          Enter a workout directly
        </label>
        <label>
          <input
            type="radio"
            name={`mode-${plannedOn}`}
            checked={mode === "rest"}
            onChange={() => setMode("rest")}
          />
          Mark planned rest
        </label>
      </fieldset>
      {mode === "template" ? (
        <label>
          Workout template
          <select
            required
            disabled={templates.isPending}
            value={templateId}
            onChange={(event) => setTemplateId(event.target.value)}
          >
            <option value="" disabled>
              Choose a template
            </option>
            {templates.data?.map((template) => (
              <option key={template.id} value={template.id}>
                {template.name}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      {mode === "template" && templates.isPending ? <output>Loading templates…</output> : null}
      {mode === "template" && templates.error ? (
        <p className="form-error" role="alert">
          {templates.error.message}
        </p>
      ) : null}
      {mode === "template" && templates.data?.length === 0 ? (
        <p className="empty-note">Save an active template or enter this workout directly.</p>
      ) : null}
      {mode === "direct" ? (
        <div className="direct-workout-fields">
          <label>
            Workout name
            <input
              required
              maxLength={120}
              value={draft.name}
              onChange={(event) => setDraft({ ...draft, name: event.target.value })}
            />
          </label>
          <label>
            Activity type
            <select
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
          </label>
          {draft.activityType === "strength" ? (
            <StrengthFields
              draft={draft}
              updateExercise={updateExercise}
              moveExercise={(index, direction) =>
                setDraft((current) => ({
                  ...current,
                  exercises: moveItem(current.exercises, index, direction),
                }))
              }
              addExercise={() =>
                setDraft((current) => ({
                  ...current,
                  exercises: [...current.exercises, emptyExercise()],
                }))
              }
              removeExercise={(index) =>
                setDraft((current) => ({
                  ...current,
                  exercises: current.exercises.filter((_, itemIndex) => itemIndex !== index),
                }))
              }
            />
          ) : (
            <CardioFields draft={draft} onChange={setDraft} />
          )}
        </div>
      ) : null}
      {save.error ? (
        <p className="form-error" role="alert">
          {save.error.message}
        </p>
      ) : null}
      <div className="inline-actions">
        <button
          className="primary-button"
          type="submit"
          disabled={
            save.isPending ||
            !seasonId ||
            seasons.isPending ||
            (mode === "template" && (!templateId || templates.isPending))
          }
        >
          {mode === "rest" ? "Mark planned rest" : "Add to schedule"}
        </button>
        <button className="quiet-button" type="button" onClick={onClose}>
          Cancel planning
        </button>
      </div>
    </form>
  );
}

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import { type PlannedWorkout, type RecordedPlannedWorkout, scheduleKeys } from "../lib/schedule";
import type { ActivityType } from "../lib/templates";
import { PrescriptionView } from "./prescription-view";

type Outcome = "completed" | "partial" | "skipped" | "replaced";

interface Draft {
  outcome: Outcome;
  performedOn: string;
  duration: string;
  note: string;
  actualName: string;
  actualActivityType: ActivityType;
}

const outcomeLabels: Record<Outcome, string> = {
  completed: "Completed",
  partial: "Partly completed",
  skipped: "Skipped",
  replaced: "Replaced",
};

const activityTypes: ActivityType[] = ["strength", "run", "ride", "ruck", "walk", "other"];

function initialDraft(plan: PlannedWorkout): Draft {
  return {
    outcome: "completed",
    performedOn: plan.planned_on,
    duration: "",
    note: "",
    actualName: "",
    actualActivityType: "other",
  };
}

export function WorkoutRecord({ plan }: { plan: PlannedWorkout }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => initialDraft(plan));
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [saved, setSaved] = useState<PlannedWorkout | null>(null);
  const current = saved ?? plan;
  const record = useMutation({
    mutationFn: (body: object) =>
      apiFetch<PlannedWorkout>(`/api/v1/schedule/workouts/${plan.id}/record`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: async (persisted) => {
      setSaved(persisted);
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.all });
    },
  });

  function open() {
    setDraft(initialDraft(plan));
    setSessionId(crypto.randomUUID());
    setEditing(true);
    record.reset();
  }

  function cancel() {
    setEditing(false);
    setSessionId(null);
    setDraft(initialDraft(plan));
    record.reset();
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft.outcome === "skipped") {
      record.mutate({ outcome: "skipped", reason: draft.note || null });
      return;
    }
    const body: Record<string, unknown> = {
      outcome: draft.outcome,
      session_id: sessionId,
      performed_on: draft.performedOn,
      duration_minutes: draft.duration ? Number(draft.duration) : null,
      note: draft.note || null,
    };
    if (draft.outcome === "replaced") {
      body.actual_name = draft.actualName;
      body.actual_activity_type = draft.actualActivityType;
    }
    record.mutate(body);
  }

  return (
    <div className="workout-record">
      <div className="original-target">
        <span className="record-label">Original target</span>
        <PrescriptionView plan={plan} />
      </div>
      {current.outcome !== null ? (
        <ActualSummary plan={current} />
      ) : editing ? (
        <form className="record-form" onSubmit={submit}>
          <fieldset className="outcome-picker">
            <legend>How did it go?</legend>
            {(Object.keys(outcomeLabels) as Outcome[]).map((outcome) => (
              <label key={outcome}>
                <input
                  type="radio"
                  name={`outcome-${plan.id}`}
                  value={outcome}
                  checked={draft.outcome === outcome}
                  onChange={() => setDraft({ ...draft, outcome })}
                />
                {outcomeLabels[outcome]}
              </label>
            ))}
          </fieldset>
          {draft.outcome === "replaced" ? (
            <div className="record-fields two-column-fields">
              <label>
                Actual workout name
                <input
                  required
                  maxLength={120}
                  value={draft.actualName}
                  onChange={(event) => setDraft({ ...draft, actualName: event.target.value })}
                />
              </label>
              <label>
                Actual activity type
                <select
                  value={draft.actualActivityType}
                  onChange={(event) =>
                    setDraft({
                      ...draft,
                      actualActivityType: event.target.value as ActivityType,
                    })
                  }
                >
                  {activityTypes.map((activity) => (
                    <option key={activity} value={activity}>
                      {activity}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          ) : null}
          {draft.outcome === "skipped" ? (
            <label className="record-note">
              Reason (optional)
              <textarea
                maxLength={2000}
                value={draft.note}
                onChange={(event) => setDraft({ ...draft, note: event.target.value })}
              />
            </label>
          ) : (
            <>
              <div className="record-fields two-column-fields">
                <label>
                  Performed date
                  <input
                    required
                    type="date"
                    value={draft.performedOn}
                    onChange={(event) => setDraft({ ...draft, performedOn: event.target.value })}
                  />
                </label>
                <label>
                  Duration in minutes (optional)
                  <input
                    type="number"
                    inputMode="numeric"
                    min="1"
                    max="1440"
                    step="1"
                    value={draft.duration}
                    onChange={(event) => setDraft({ ...draft, duration: event.target.value })}
                  />
                </label>
              </div>
              <label className="record-note">
                Note (optional)
                <textarea
                  maxLength={2000}
                  value={draft.note}
                  onChange={(event) => setDraft({ ...draft, note: event.target.value })}
                />
              </label>
            </>
          )}
          {record.error ? (
            <p className="form-error" role="alert">
              {record.error.message}
            </p>
          ) : null}
          <div className="inline-actions record-actions">
            <button className="primary-button" type="submit" disabled={record.isPending}>
              {record.isPending ? "Saving…" : "Save record"}
            </button>
            <button className="quiet-button" type="button" onClick={cancel}>
              Cancel recording
            </button>
          </div>
        </form>
      ) : (
        <button className="quiet-button record-button" type="button" onClick={open}>
          Record {plan.name}
        </button>
      )}
    </div>
  );
}

function ActualSummary({ plan }: { plan: RecordedPlannedWorkout }) {
  return (
    <section className="actual-summary" aria-label={`Recorded ${plan.name}`}>
      <span className="record-label">Recorded actual</span>
      <strong>{outcomeLabels[plan.outcome]}</strong>
      {plan.outcome !== "skipped" ? (
        <>
          <span>
            Planned <time dateTime={plan.planned_on}>{plan.planned_on}</time> · Performed{" "}
            <time dateTime={plan.actual_session.performed_on}>
              {plan.actual_session.performed_on}
            </time>
          </span>
          <span>
            {plan.actual_session.name} · {plan.actual_session.activity_type}
          </span>
          {plan.actual_session.performance.duration_minutes ? (
            <span>{plan.actual_session.performance.duration_minutes} min</span>
          ) : null}
          <span>Detailed measurements not recorded</span>
          {plan.actual_session.note ? <p>{plan.actual_session.note}</p> : null}
        </>
      ) : (
        <>
          <span>
            Planned <time dateTime={plan.planned_on}>{plan.planned_on}</time> · No session
          </span>
          {plan.outcome_note ? <p>{plan.outcome_note}</p> : null}
        </>
      )}
    </section>
  );
}

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import { type PlannedWorkout, type RecordedPlannedWorkout, scheduleKeys } from "../lib/schedule";
import type { ActivityType } from "../lib/templates";
import { type PerformanceDraft, emptyPerformance, performancePayload } from "./performance-draft";
import { PerformanceFields } from "./performance-fields";
import { PerformanceView } from "./performance-view";
import { PrescriptionView } from "./prescription-view";

type Outcome = "completed" | "partial" | "skipped" | "replaced";

interface Draft {
  outcome: Outcome;
  performedOn: string;
  performance: PerformanceDraft;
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
    performance: emptyPerformance(),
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
  const [validationError, setValidationError] = useState<string | null>(null);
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
    setValidationError(null);
  }

  function cancel() {
    setEditing(false);
    setSessionId(null);
    setDraft(initialDraft(plan));
    record.reset();
    setValidationError(null);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft.outcome === "skipped") {
      record.mutate({ outcome: "skipped", reason: draft.note || null });
      return;
    }
    const activityType =
      draft.outcome === "replaced" ? draft.actualActivityType : plan.activity_type;
    const built = performancePayload(activityType, draft.performance);
    if (built.error) {
      setValidationError(built.error);
      return;
    }
    setValidationError(null);
    const body: Record<string, unknown> = {
      outcome: draft.outcome,
      session_id: sessionId,
      performed_on: draft.performedOn,
      performance: built.performance,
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
                  onChange={(event) => {
                    const actualActivityType = event.target.value as ActivityType;
                    setDraft({
                      ...draft,
                      actualActivityType,
                      performance:
                        (draft.actualActivityType === "strength") ===
                        (actualActivityType === "strength")
                          ? draft.performance
                          : emptyPerformance(),
                    });
                  }}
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
              <div className="record-fields">
                <label>
                  Performed date
                  <input
                    required
                    type="date"
                    value={draft.performedOn}
                    onChange={(event) => setDraft({ ...draft, performedOn: event.target.value })}
                  />
                </label>
              </div>
              <PerformanceFields
                activityType={
                  draft.outcome === "replaced" ? draft.actualActivityType : plan.activity_type
                }
                draft={draft.performance}
                onChange={(performance) => setDraft({ ...draft, performance })}
              />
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
          {validationError || record.error ? (
            <p className="form-error" role="alert">
              {validationError ?? record.error?.message}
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
          <PerformanceView session={plan.actual_session} />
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

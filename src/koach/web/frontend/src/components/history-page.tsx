import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import {
  type PlannedHistoryEntry,
  type PlannedWorkout,
  type RecordedPlannedWorkout,
  type UnplannedHistoryEntry,
  type UnplannedTrainingSession,
  historyQueryOptions,
  scheduleKeys,
} from "../lib/schedule";
import type { ActivityType } from "../lib/templates";
import {
  type PerformanceDraft,
  emptyPerformance,
  performanceDraft,
  performancePayload,
} from "./performance-draft";
import { PerformanceFields } from "./performance-fields";
import { PerformanceView } from "./performance-view";
import { PrescriptionView } from "./prescription-view";

type CorrectionOutcome = "completed" | "partial" | "skipped" | "replaced" | "unrecorded";

interface PlannedDraft {
  outcome: CorrectionOutcome;
  performedOn: string;
  performance: PerformanceDraft;
  note: string;
  actualName: string;
  actualActivityType: ActivityType;
}

interface UnplannedDraft {
  performedOn: string;
  name: string;
  activityType: ActivityType;
  performance: PerformanceDraft;
  note: string;
}

const activityTypes: ActivityType[] = ["strength", "run", "ride", "ruck", "walk", "other"];
const sessionOutcomes = new Set<CorrectionOutcome>(["completed", "partial", "replaced"]);
const outcomeLabels: Record<CorrectionOutcome, string> = {
  completed: "Completed",
  partial: "Partly completed",
  skipped: "Skipped",
  replaced: "Replaced",
  unrecorded: "Unrecorded",
};

export function HistoryPage({ seasonId }: { seasonId?: string }) {
  const history = useQuery(historyQueryOptions(seasonId));
  const headingId = `history-heading-${seasonId ?? "all"}`;
  if (history.isPending) return <section className="history-ledger">Loading history…</section>;
  if (history.error) {
    return (
      <section className="history-ledger">
        <p className="form-error" role="alert">
          {history.error.message}
        </p>
      </section>
    );
  }
  return (
    <section className="history-ledger" aria-labelledby={headingId}>
      <div className="history-heading">
        <h2 id={headingId}>Training history</h2>
        <p>Actual sessions and reported skips, newest effective date first.</p>
      </div>
      {history.data.entries.length ? (
        <ol className="history-list">
          {history.data.entries.map((entry) =>
            entry.kind === "planned" ? (
              <PlannedHistoryRecord key={`planned-${entry.workout.id}`} entry={entry} />
            ) : (
              <UnplannedHistoryRecord key={`unplanned-${entry.session.id}`} entry={entry} />
            ),
          )}
        </ol>
      ) : (
        <p className="empty-note">No recorded training or skips in this history yet.</p>
      )}
    </section>
  );
}

function plannedDraft(plan: RecordedPlannedWorkout): PlannedDraft {
  const actual = plan.actual_session;
  return {
    outcome: plan.outcome,
    performedOn: actual?.performed_on ?? plan.planned_on,
    performance: actual ? performanceDraft(actual) : emptyPerformance(),
    note: actual?.note ?? plan.outcome_note ?? "",
    actualName: actual?.name ?? "",
    actualActivityType: actual?.activity_type ?? "other",
  };
}

function PlannedHistoryRecord({ entry }: { entry: PlannedHistoryEntry }) {
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState<RecordedPlannedWorkout | null>(null);
  const [removed, setRemoved] = useState(false);
  const plan = saved ?? entry.workout;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => plannedDraft(plan));
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [discardActual, setDiscardActual] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const correction = useMutation({
    mutationFn: (body: object) =>
      apiFetch<PlannedWorkout>(`/api/v1/schedule/workouts/${plan.id}/record`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: async (persisted) => {
      if (persisted.outcome === null) setRemoved(true);
      else setSaved(persisted);
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.all });
    },
  });

  function open() {
    setDraft(plannedDraft(plan));
    setSessionId(plan.actual_session?.id ?? crypto.randomUUID());
    setDiscardActual(false);
    setValidationError(null);
    correction.reset();
    setEditing(true);
  }

  function cancel() {
    setDraft(plannedDraft(plan));
    setEditing(false);
    setSessionId(null);
    setDiscardActual(false);
    setValidationError(null);
    correction.reset();
  }

  function chooseOutcome(outcome: CorrectionOutcome) {
    const oldType = actualType(plan, draft);
    const nextType = outcome === "replaced" ? draft.actualActivityType : plan.activity_type;
    setDraft({
      ...draft,
      outcome,
      performance:
        sessionOutcomes.has(outcome) && (oldType === "strength") === (nextType === "strength")
          ? draft.performance
          : emptyPerformance(),
    });
    setValidationError(null);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const destroysActual = plan.actual_session !== null && !sessionOutcomes.has(draft.outcome);
    if (destroysActual && !discardActual) {
      setValidationError("Confirm discarding the existing actual session.");
      return;
    }
    if (draft.outcome === "unrecorded") {
      correction.mutate({ outcome: "unrecorded", discard_actual: discardActual });
      return;
    }
    if (draft.outcome === "skipped") {
      correction.mutate({
        outcome: "skipped",
        reason: draft.note || null,
        discard_actual: discardActual,
      });
      return;
    }
    const activityType = actualType(plan, draft);
    const built = performancePayload(activityType, draft.performance);
    if (built.error) {
      setValidationError(built.error);
      return;
    }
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
    setValidationError(null);
    correction.mutate(body);
  }

  if (removed) return null;

  return (
    <li className="history-record">
      <HistoryDate effectiveOn={entry.effective_on} seasonName={plan.season_name} />
      <div className="history-record-body">
        <div className="history-plan-actual">
          <div className="original-target">
            <span className="record-label">Original target</span>
            <strong>{plan.name}</strong>
            <span>
              Planned <time dateTime={plan.planned_on}>{plan.planned_on}</time>
            </span>
            <PrescriptionView plan={plan} />
          </div>
          <PlannedActual plan={plan} />
        </div>
        {editing ? (
          <form className="record-form history-edit-form" onSubmit={submit}>
            <fieldset className="outcome-picker">
              <legend>Correct outcome</legend>
              {(Object.keys(outcomeLabels) as CorrectionOutcome[]).map((outcome) => (
                <label key={outcome}>
                  <input
                    type="radio"
                    name={`correction-outcome-${plan.id}`}
                    checked={draft.outcome === outcome}
                    onChange={() => chooseOutcome(outcome)}
                  />
                  {outcomeLabels[outcome]}
                </label>
              ))}
            </fieldset>
            {sessionOutcomes.has(draft.outcome) ? (
              <>
                {draft.outcome === "replaced" ? (
                  <ActualIdentityFields draft={draft} onChange={setDraft} />
                ) : null}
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
                  activityType={actualType(plan, draft)}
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
            ) : draft.outcome === "skipped" ? (
              <label className="record-note">
                Reason (optional)
                <textarea
                  maxLength={2000}
                  value={draft.note}
                  onChange={(event) => setDraft({ ...draft, note: event.target.value })}
                />
              </label>
            ) : (
              <p className="form-hint">This returns the plan to unanswered.</p>
            )}
            {plan.actual_session && !sessionOutcomes.has(draft.outcome) ? (
              <label className="discard-confirmation">
                <input
                  type="checkbox"
                  checked={discardActual}
                  onChange={(event) => setDiscardActual(event.target.checked)}
                />
                Confirm discarding existing actual details
              </label>
            ) : null}
            {validationError || correction.error ? (
              <p className="form-error" role="alert">
                {validationError ?? correction.error?.message}
              </p>
            ) : null}
            <CorrectionActions pending={correction.isPending} onCancel={cancel} />
          </form>
        ) : (
          <button className="quiet-button record-button" type="button" onClick={open}>
            Edit {plan.name}
          </button>
        )}
      </div>
    </li>
  );
}

function actualType(plan: RecordedPlannedWorkout, draft: PlannedDraft): ActivityType {
  return draft.outcome === "replaced" ? draft.actualActivityType : plan.activity_type;
}

function ActualIdentityFields({
  draft,
  onChange,
}: {
  draft: PlannedDraft;
  onChange: (value: PlannedDraft) => void;
}) {
  return (
    <div className="record-fields two-column-fields">
      <label>
        Actual workout name
        <input
          required
          maxLength={120}
          value={draft.actualName}
          onChange={(event) => onChange({ ...draft, actualName: event.target.value })}
        />
      </label>
      <label>
        Actual activity type
        <select
          value={draft.actualActivityType}
          onChange={(event) => {
            const activityType = event.target.value as ActivityType;
            onChange({
              ...draft,
              actualActivityType: activityType,
              performance:
                (draft.actualActivityType === "strength") === (activityType === "strength")
                  ? draft.performance
                  : emptyPerformance(),
            });
          }}
        >
          {activityTypes.map((activityType) => (
            <option key={activityType} value={activityType}>
              {activityType}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

function PlannedActual({ plan }: { plan: RecordedPlannedWorkout }) {
  if (plan.outcome === "skipped") {
    return (
      <div className="actual-summary">
        <span className="record-label">Reported outcome</span>
        <strong>Skipped</strong>
        <span>No training session recorded</span>
        {plan.outcome_note ? <p>{plan.outcome_note}</p> : null}
      </div>
    );
  }
  return (
    <div className="actual-summary">
      <span className="record-label">Recorded actual</span>
      <strong>{outcomeLabels[plan.outcome]}</strong>
      <span>
        Performed{" "}
        <time dateTime={plan.actual_session.performed_on}>{plan.actual_session.performed_on}</time>
      </span>
      <span>
        {plan.actual_session.name} · {plan.actual_session.activity_type}
      </span>
      <PerformanceView session={plan.actual_session} />
      {plan.actual_session.note ? <p>{plan.actual_session.note}</p> : null}
    </div>
  );
}

function UnplannedHistoryRecord({ entry }: { entry: UnplannedHistoryEntry }) {
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState<UnplannedTrainingSession | null>(null);
  const session = saved ?? entry.session;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<UnplannedDraft>(() => unplannedDraft(session));
  const [validationError, setValidationError] = useState<string | null>(null);
  const correction = useMutation({
    mutationFn: (body: object) =>
      apiFetch<UnplannedTrainingSession>(`/api/v1/training/sessions/${session.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: async (persisted) => {
      setSaved(persisted);
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.all });
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const built = performancePayload(draft.activityType, draft.performance);
    if (built.error) {
      setValidationError(built.error);
      return;
    }
    setValidationError(null);
    correction.mutate({
      performed_on: draft.performedOn,
      name: draft.name,
      activity_type: draft.activityType,
      performance: built.performance,
      note: draft.note || null,
    });
  }

  function cancel() {
    setDraft(unplannedDraft(session));
    setEditing(false);
    setValidationError(null);
    correction.reset();
  }

  return (
    <li className="history-record">
      <HistoryDate effectiveOn={entry.effective_on} seasonName={session.season_name} />
      <div className="history-record-body">
        <div className="actual-summary unplanned-history-actual">
          <span className="record-label">Unplanned actual</span>
          <strong>{session.name}</strong>
          <span>
            Performed <time dateTime={session.performed_on}>{session.performed_on}</time> ·{" "}
            {session.activity_type}
          </span>
          <PerformanceView session={session} />
          {session.note ? <p>{session.note}</p> : null}
        </div>
        {editing ? (
          <form className="record-form history-edit-form" onSubmit={submit}>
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
                Activity name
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
                  onChange={(event) => {
                    const activityType = event.target.value as ActivityType;
                    setDraft({
                      ...draft,
                      activityType,
                      performance:
                        (draft.activityType === "strength") === (activityType === "strength")
                          ? draft.performance
                          : emptyPerformance(),
                    });
                  }}
                >
                  {activityTypes.map((activityType) => (
                    <option key={activityType} value={activityType}>
                      {activityType}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <PerformanceFields
              activityType={draft.activityType}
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
            {validationError || correction.error ? (
              <p className="form-error" role="alert">
                {validationError ?? correction.error?.message}
              </p>
            ) : null}
            <CorrectionActions pending={correction.isPending} onCancel={cancel} />
          </form>
        ) : (
          <button
            className="quiet-button record-button"
            type="button"
            onClick={() => {
              setDraft(unplannedDraft(session));
              setValidationError(null);
              correction.reset();
              setEditing(true);
            }}
          >
            Edit {session.name}
          </button>
        )}
      </div>
    </li>
  );
}

function unplannedDraft(session: UnplannedTrainingSession): UnplannedDraft {
  return {
    performedOn: session.performed_on,
    name: session.name,
    activityType: session.activity_type,
    performance: performanceDraft(session),
    note: session.note ?? "",
  };
}

function HistoryDate({ effectiveOn, seasonName }: { effectiveOn: string; seasonName: string }) {
  return (
    <div className="history-date">
      <time dateTime={effectiveOn}>{effectiveOn}</time>
      <span>{seasonName}</span>
    </div>
  );
}

function CorrectionActions({ pending, onCancel }: { pending: boolean; onCancel: () => void }) {
  return (
    <div className="inline-actions record-actions">
      <button className="primary-button" type="submit" disabled={pending}>
        {pending ? "Saving…" : "Save correction"}
      </button>
      <button className="quiet-button" type="button" onClick={onCancel}>
        Cancel correction
      </button>
    </div>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { apiFetch } from "../lib/api";
import { type UnplannedTrainingSession, scheduleKeys } from "../lib/schedule";
import { seasonsQueryOptions } from "../lib/seasons";
import type { ActivityType } from "../lib/templates";
import { type PerformanceDraft, emptyPerformance, performancePayload } from "./performance-draft";
import { PerformanceFields } from "./performance-fields";
import { PerformanceView } from "./performance-view";

const activityTypes: ActivityType[] = ["strength", "run", "ride", "ruck", "walk", "other"];

interface Draft {
  seasonId: string;
  performedOn: string;
  name: string;
  activityType: ActivityType;
  performance: PerformanceDraft;
  note: string;
}

function emptyDraft(performedOn: string, seasonId?: string): Draft {
  return {
    seasonId: seasonId ?? "",
    performedOn,
    name: "",
    activityType: "walk",
    performance: emptyPerformance(),
    note: "",
  };
}

export function UnplannedTraining({
  sessions,
  defaultDate,
  currentSeasonId,
}: {
  sessions: UnplannedTrainingSession[];
  defaultDate: string;
  currentSeasonId?: string;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const seasons = useQuery({ ...seasonsQueryOptions, enabled: editing });
  const [draft, setDraft] = useState(() => emptyDraft(defaultDate, currentSeasonId));
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: (body: object) =>
      apiFetch<UnplannedTrainingSession>("/api/v1/training/sessions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: async () => {
      setEditing(false);
      setSessionId(null);
      await queryClient.invalidateQueries({ queryKey: scheduleKeys.all });
    },
  });

  function open() {
    setDraft(emptyDraft(defaultDate, currentSeasonId));
    setSessionId(crypto.randomUUID());
    setValidationError(null);
    create.reset();
    setEditing(true);
  }

  function cancel() {
    setEditing(false);
    setSessionId(null);
    setValidationError(null);
    create.reset();
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const built = performancePayload(draft.activityType, draft.performance);
    if (built.error) {
      setValidationError(built.error);
      return;
    }
    setValidationError(null);
    create.mutate({
      session_id: sessionId,
      season_id: draft.seasonId,
      performed_on: draft.performedOn,
      name: draft.name,
      activity_type: draft.activityType,
      performance: built.performance,
      note: draft.note || null,
    });
  }

  return (
    <section className="unplanned-training" aria-label={`Actual activity on ${defaultDate}`}>
      {sessions.length ? (
        <ul className="actual-session-list">
          {sessions.map((session) => (
            <li key={session.id}>
              <div>
                <strong>{session.name}</strong>
                <span>{session.activity_type}</span>
                <PerformanceView session={session} />
                {session.note ? <p>{session.note}</p> : null}
              </div>
              <span>{session.season_name}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {editing ? (
        <form className="record-form unplanned-form" onSubmit={submit}>
          <h3>Record unplanned activity</h3>
          {seasons.error ? (
            <p className="form-error" role="alert">
              {seasons.error.message}
            </p>
          ) : (
            <div className="record-fields two-column-fields">
              <label>
                Season
                <select
                  required
                  value={draft.seasonId}
                  onChange={(event) => setDraft({ ...draft, seasonId: event.target.value })}
                >
                  <option value="">Choose a season</option>
                  {seasons.data?.map((season) => (
                    <option key={season.id} value={season.id}>
                      {season.name}
                    </option>
                  ))}
                </select>
              </label>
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
          )}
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
          {!currentSeasonId ? (
            <p className="form-hint">Choose the season this training belongs to.</p>
          ) : null}
          {validationError || create.error ? (
            <p className="form-error" role="alert">
              {validationError ?? create.error?.message}
            </p>
          ) : null}
          <div className="inline-actions record-actions">
            <button
              className="primary-button"
              type="submit"
              disabled={create.isPending || seasons.isPending || !seasons.data?.length}
            >
              {create.isPending ? "Saving…" : "Save activity"}
            </button>
            <button className="quiet-button" type="button" onClick={cancel}>
              Cancel activity
            </button>
          </div>
        </form>
      ) : (
        <button className="quiet-button record-button" type="button" onClick={open}>
          Record unplanned activity
        </button>
      )}
    </section>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useState } from "react";
import { apiFetch } from "../lib/api";
import { addDays, scheduleKeys, weekQueryOptions } from "../lib/schedule";
import { Planner } from "./schedule-planner";
import { UnplannedTraining } from "./unplanned-training";
import { WorkoutRecord } from "./workout-record";

export function WeekPage({ initialStart }: { initialStart?: string }) {
  const [startsOn, setStartsOn] = useState(initialStart);
  const [planningDate, setPlanningDate] = useState<string | null>(null);
  const week = useQuery(weekQueryOptions(startsOn));
  if (week.isPending) return <main className="journal-page">Opening the week…</main>;
  if (week.error) {
    return (
      <main className="journal-page">
        <p className="form-error" role="alert">
          {week.error.message}
        </p>
      </main>
    );
  }
  return (
    <main className="journal-page">
      <div className="week-ledger">
        <header className="week-heading">
          <div>
            <p className="date-line">
              {week.data.starts_on} to {week.data.ends_on}
            </p>
            <h1>Week</h1>
          </div>
          <div className="week-nav" aria-label="Week navigation">
            <button
              className="quiet-button"
              type="button"
              onClick={() => setStartsOn(addDays(week.data.starts_on, -7))}
            >
              Previous week
            </button>
            <button
              className="quiet-button"
              type="button"
              onClick={() => setStartsOn(addDays(week.data.starts_on, 7))}
            >
              Next week
            </button>
          </div>
        </header>
        <ol className="week-days">
          {week.data.days.map((day) => (
            <li key={day.date} className="week-day">
              <div className="day-date">
                <time dateTime={day.date}>{day.date}</time>
                <button
                  className="quiet-button"
                  type="button"
                  aria-expanded={planningDate === day.date}
                  onClick={() => setPlanningDate(planningDate === day.date ? null : day.date)}
                >
                  Plan {day.date}
                </button>
              </div>
              <div className="day-commitments">
                {day.planned_rest ? (
                  <ScheduleRow
                    title="Planned rest"
                    detail={day.planned_rest.season_name}
                    removal={{
                      path: `/api/v1/schedule/rest/${day.planned_rest.id}`,
                      label: `Remove planned rest ${day.date}`,
                    }}
                  />
                ) : null}
                {day.planned_workouts.map((plan) => (
                  <ScheduleRow
                    key={plan.id}
                    title={plan.name}
                    detail={
                      <>
                        <WorkoutRecord plan={plan} />
                        <span>{plan.season_name}</span>
                      </>
                    }
                    removal={
                      plan.outcome === null
                        ? {
                            path: `/api/v1/schedule/workouts/${plan.id}`,
                            label: `Remove ${plan.name} ${day.date}`,
                          }
                        : undefined
                    }
                  />
                ))}
                {!day.planned_rest && !day.planned_workouts.length ? (
                  <span className="empty-day">Open</span>
                ) : null}
                <UnplannedTraining
                  sessions={day.unplanned_sessions}
                  defaultDate={day.date}
                  currentSeasonId={week.data.current_season?.id}
                />
              </div>
              {planningDate === day.date ? (
                <Planner
                  key={day.date}
                  plannedOn={day.date}
                  currentSeasonId={week.data.current_season?.id}
                  onClose={() => setPlanningDate(null)}
                />
              ) : null}
            </li>
          ))}
        </ol>
      </div>
    </main>
  );
}

function ScheduleRow({
  title,
  detail,
  removal,
}: {
  title: string;
  detail: ReactNode;
  removal?: { path: string; label: string };
}) {
  return (
    <div className="schedule-row">
      <div>
        <strong>{title}</strong>
        {detail}
      </div>
      {removal ? <RemoveButton {...removal} /> : null}
    </div>
  );
}

function RemoveButton({ path, label }: { path: string; label: string }) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => apiFetch<void>(path, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: scheduleKeys.all }),
  });
  return (
    <>
      <button
        className="quiet-button danger-button"
        type="button"
        aria-label={label}
        disabled={remove.isPending}
        onClick={() => remove.mutate()}
      >
        Remove
      </button>
      {remove.error ? (
        <p className="form-error" role="alert">
          {remove.error.message}
        </p>
      ) : null}
    </>
  );
}

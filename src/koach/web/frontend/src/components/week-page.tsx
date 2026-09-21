import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useState } from "react";
import { apiFetch } from "../lib/api";
import { addDays, scheduleKeys, weekQueryOptions } from "../lib/schedule";
import { Planner } from "./schedule-planner";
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
                    removePath={`/api/v1/schedule/rest/${day.planned_rest.id}`}
                    removeLabel={`Remove planned rest ${day.date}`}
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
                    removePath={plan.outcome ? undefined : `/api/v1/schedule/workouts/${plan.id}`}
                    removeLabel={`Remove ${plan.name} ${day.date}`}
                  />
                ))}
                {!day.planned_rest && !day.planned_workouts.length ? (
                  <span className="empty-day">Open</span>
                ) : null}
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
  removePath,
  removeLabel,
}: {
  title: string;
  detail: ReactNode;
  removePath?: string;
  removeLabel: string;
}) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => apiFetch<void>(removePath ?? "", { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: scheduleKeys.all }),
  });
  return (
    <div className="schedule-row">
      <div>
        <strong>{title}</strong>
        {detail}
      </div>
      {removePath ? (
        <button
          className="quiet-button danger-button"
          type="button"
          aria-label={removeLabel}
          disabled={remove.isPending}
          onClick={() => remove.mutate()}
        >
          Remove
        </button>
      ) : null}
      {remove.error ? (
        <p className="form-error" role="alert">
          {remove.error.message}
        </p>
      ) : null}
    </div>
  );
}

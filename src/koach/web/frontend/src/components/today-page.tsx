import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { todayQueryOptions } from "../lib/schedule";
import { UnplannedTraining } from "./unplanned-training";
import { WorkoutRecord } from "./workout-record";

export function TodayPage() {
  const today = useQuery(todayQueryOptions);
  if (today.isPending) return <main className="journal-page">Opening today…</main>;
  if (today.error) {
    return (
      <main className="journal-page">
        <p className="form-error" role="alert">
          {today.error.message}
        </p>
      </main>
    );
  }
  const { current_season: season, day } = today.data;
  return (
    <main className="journal-page">
      <div className="today-sheet">
        <header className="today-heading">
          <div>
            <p className="date-line">
              <time dateTime={today.data.local_date}>{today.data.local_date}</time>
            </p>
            <h1>Today</h1>
          </div>
          <Link className="primary-button" to="/week">
            Plan the week
          </Link>
        </header>

        <section className="season-section" aria-labelledby="commitments-heading">
          <h2 id="commitments-heading">Commitments</h2>
          {day.planned_rest ? (
            <p className="rest-note">
              Planned rest <span>{day.planned_rest.season_name}</span>
            </p>
          ) : null}
          {day.planned_workouts.length ? (
            <ul className="commitment-list">
              {day.planned_workouts.map((plan) => (
                <li key={plan.id}>
                  <div>
                    <strong>{plan.name}</strong>
                    <WorkoutRecord plan={plan} />
                  </div>
                  <span>{plan.season_name}</span>
                </li>
              ))}
            </ul>
          ) : !day.planned_rest ? (
            <p className="empty-note">Nothing planned. Leave the space open or shape the week.</p>
          ) : null}
          <UnplannedTraining
            sessions={day.unplanned_sessions}
            defaultDate={day.date}
            currentSeasonId={season?.id}
          />
        </section>

        <section className="season-section" aria-labelledby="direction-heading">
          <h2 id="direction-heading">Current direction</h2>
          {season ? (
            <>
              <strong className="current-season-name">{season.name}</strong>
              {season.goals.length ? (
                <ul className="goal-summary">
                  {season.goals.map((goal) => (
                    <li key={goal.id}>
                      <strong>{goal.description}</strong>
                      {goal.strategy ? <span>{goal.strategy}</span> : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="empty-note">This season has no goals yet.</p>
              )}
            </>
          ) : (
            <p className="empty-note">
              Choose a current season to keep your goals beside today’s training.
            </p>
          )}
        </section>
      </div>
    </main>
  );
}

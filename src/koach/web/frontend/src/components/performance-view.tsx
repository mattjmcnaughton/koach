import type { TrainingSession } from "../lib/schedule";

export function PerformanceView({ session }: { session: TrainingSession }) {
  if (session.activity_type === "strength") {
    return (
      <div className="performance-view">
        {session.performance.duration_minutes ? (
          <span>{session.performance.duration_minutes} min</span>
        ) : null}
        {session.performance.exercises.length ? (
          session.performance.exercises.map((exercise, exerciseIndex) => (
            <div className="strength-exercise" key={`${exercise.name}-${exerciseIndex}`}>
              <strong>{exercise.name}</strong>
              {exercise.sets.map((set, setIndex) => (
                <span className="set-summary" key={`${exercise.name}-${setIndex}`}>
                  Set {setIndex + 1}: {actualSetSummary(set)}
                </span>
              ))}
            </div>
          ))
        ) : (
          <span>Detailed measurements not recorded</span>
        )}
      </div>
    );
  }
  return (
    <div className="performance-view">
      {session.performance.duration_minutes ? (
        <span>{session.performance.duration_minutes} min</span>
      ) : null}
      {session.performance.distance ? (
        <span>
          {session.performance.distance.value} {session.performance.distance.unit}
        </span>
      ) : !session.performance.duration_minutes ? (
        <span>Detailed measurements not recorded</span>
      ) : null}
    </div>
  );
}

function actualSetSummary(set: {
  reps?: number;
  load?: { value: string; unit: string; basis: string };
}) {
  return [
    set.reps ? `${set.reps} reps` : null,
    set.load ? `${set.load.value} ${set.load.unit} · ${set.load.basis.replace("_", " ")}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

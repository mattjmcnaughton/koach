import { planSummary } from "../lib/schedule";
import type { PlannedWorkout } from "../lib/schedule";
import type { PrescriptionSet } from "../lib/templates";

export function PrescriptionView({ plan }: { plan: PlannedWorkout }) {
  if (plan.activity_type !== "strength") return <span>{planSummary(plan)}</span>;
  return (
    <div className="prescription-view">
      {plan.prescription.duration_minutes ? (
        <span>{plan.prescription.duration_minutes} min</span>
      ) : null}
      {plan.prescription.exercises.map((exercise, exerciseIndex) => (
        <div className="strength-exercise" key={`${exercise.name}-${exerciseIndex}`}>
          <strong>{exercise.name}</strong>
          {exercise.sets.map((set, index) => (
            <span className="set-summary" key={`${exercise.name}-${index}`}>
              Set {index + 1}: {setSummary(set)}
            </span>
          ))}
        </div>
      ))}
    </div>
  );
}

function setSummary(set: PrescriptionSet): string {
  return [
    set.reps ? `${set.reps} reps` : "reps open",
    set.load
      ? `${set.load.value} ${set.load.unit} · ${set.load.basis.replace("_", " ")}`
      : "load open",
  ].join(" · ");
}

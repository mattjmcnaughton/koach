import type { ActivityType } from "../lib/templates";
import {
  type ActualExerciseDraft,
  type ActualSetDraft,
  type PerformanceDraft,
  emptyActualExercise,
  emptyActualSet,
} from "./performance-draft";

export function PerformanceFields({
  activityType,
  draft,
  onChange,
}: {
  activityType: ActivityType;
  draft: PerformanceDraft;
  onChange: (draft: PerformanceDraft) => void;
}) {
  return (
    <fieldset className="performance-sheet">
      <legend>Actual work (optional)</legend>
      <label>
        Actual duration in minutes
        <input
          inputMode="numeric"
          value={draft.duration}
          onChange={(event) => onChange({ ...draft, duration: event.target.value })}
        />
      </label>
      {activityType === "strength" ? (
        <>
          {draft.exercises.map((exercise, exerciseIndex) => (
            <ActualExerciseFields
              key={exercise.id}
              exercise={exercise}
              exerciseIndex={exerciseIndex}
              onChange={(value) =>
                onChange({
                  ...draft,
                  exercises: draft.exercises.map((item, index) =>
                    index === exerciseIndex ? value : item,
                  ),
                })
              }
              onRemove={() =>
                onChange({
                  ...draft,
                  exercises: draft.exercises.filter((_, index) => index !== exerciseIndex),
                })
              }
            />
          ))}
          <button
            className="quiet-button sheet-action"
            type="button"
            disabled={draft.exercises.length >= 30}
            onClick={() =>
              onChange({ ...draft, exercises: [...draft.exercises, emptyActualExercise()] })
            }
          >
            Add actual exercise
          </button>
        </>
      ) : (
        <div className="distance-fields">
          <label>
            Actual distance
            <input
              inputMode="decimal"
              value={draft.distance}
              onChange={(event) => onChange({ ...draft, distance: event.target.value })}
            />
          </label>
          <label>
            Distance unit
            <select
              value={draft.distanceUnit}
              onChange={(event) =>
                onChange({
                  ...draft,
                  distanceUnit: event.target.value as PerformanceDraft["distanceUnit"],
                })
              }
            >
              <option value="km">km</option>
              <option value="mi">mi</option>
            </select>
          </label>
        </div>
      )}
    </fieldset>
  );
}

function ActualExerciseFields({
  exercise,
  exerciseIndex,
  onChange,
  onRemove,
}: {
  exercise: ActualExerciseDraft;
  exerciseIndex: number;
  onChange: (exercise: ActualExerciseDraft) => void;
  onRemove: () => void;
}) {
  return (
    <div className="exercise-block">
      <label>
        Actual exercise {exerciseIndex + 1} name
        <input
          maxLength={120}
          value={exercise.name}
          onChange={(event) => onChange({ ...exercise, name: event.target.value })}
        />
      </label>
      {exercise.sets.map((set, setIndex) => (
        <ActualSetFields
          key={set.id}
          set={set}
          prefix={`Actual exercise ${exerciseIndex + 1} set ${setIndex + 1}`}
          onChange={(value) =>
            onChange({
              ...exercise,
              sets: exercise.sets.map((item, index) => (index === setIndex ? value : item)),
            })
          }
          onRemove={() =>
            onChange({
              ...exercise,
              sets: exercise.sets.filter((_, index) => index !== setIndex),
            })
          }
        />
      ))}
      <div className="inline-actions">
        <button
          className="quiet-button"
          type="button"
          disabled={exercise.sets.length >= 50}
          onClick={() => onChange({ ...exercise, sets: [...exercise.sets, emptyActualSet()] })}
        >
          Add actual set
        </button>
        <button className="quiet-button" type="button" onClick={onRemove}>
          Remove actual exercise
        </button>
      </div>
    </div>
  );
}

function ActualSetFields({
  set,
  prefix,
  onChange,
  onRemove,
}: {
  set: ActualSetDraft;
  prefix: string;
  onChange: (set: ActualSetDraft) => void;
  onRemove: () => void;
}) {
  return (
    <div className="set-row">
      <label>
        Reps
        <input
          aria-label={`${prefix} reps`}
          inputMode="numeric"
          value={set.reps}
          onChange={(event) => onChange({ ...set, reps: event.target.value })}
        />
      </label>
      <label>
        Load
        <input
          aria-label={`${prefix} load`}
          inputMode="decimal"
          value={set.load}
          onChange={(event) => onChange({ ...set, load: event.target.value })}
        />
      </label>
      <label>
        Unit
        <select
          aria-label={`${prefix} unit`}
          value={set.unit}
          onChange={(event) =>
            onChange({ ...set, unit: event.target.value as ActualSetDraft["unit"] })
          }
        >
          <option value="kg">kg</option>
          <option value="lb">lb</option>
        </select>
      </label>
      <label>
        Basis
        <select
          aria-label={`${prefix} basis`}
          value={set.basis}
          onChange={(event) =>
            onChange({ ...set, basis: event.target.value as ActualSetDraft["basis"] })
          }
        >
          <option value="total">Total</option>
          <option value="per_hand">Per hand</option>
        </select>
      </label>
      <button className="quiet-button" type="button" onClick={onRemove}>
        Remove actual set
      </button>
    </div>
  );
}

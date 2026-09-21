import type { ExerciseDraft, SetDraft, TemplateDraft } from "./template-draft";
import { emptySet } from "./template-draft";

export function StrengthFields({
  draft,
  updateExercise,
  moveExercise,
  addExercise,
  removeExercise,
}: {
  draft: TemplateDraft;
  updateExercise: (index: number, exercise: ExerciseDraft) => void;
  moveExercise: (index: number, direction: -1 | 1) => void;
  addExercise: () => void;
  removeExercise: (index: number) => void;
}) {
  return (
    <fieldset className="exercise-sheet">
      <legend>Exercises and sets</legend>
      {draft.exercises.map((exercise, exerciseIndex) => (
        <div className="exercise-block" key={exercise.id}>
          <label>
            Exercise {exerciseIndex + 1} name
            <input
              required
              aria-label={`Exercise ${exerciseIndex + 1} name`}
              value={exercise.name}
              onChange={(event) =>
                updateExercise(exerciseIndex, { ...exercise, name: event.target.value })
              }
            />
          </label>
          <div className="reorder-actions">
            <button
              className="quiet-button"
              type="button"
              disabled={exerciseIndex === 0}
              onClick={() => moveExercise(exerciseIndex, -1)}
            >
              Move {exercise.name || `exercise ${exerciseIndex + 1}`} up
            </button>
            <button
              className="quiet-button"
              type="button"
              disabled={exerciseIndex === draft.exercises.length - 1}
              onClick={() => moveExercise(exerciseIndex, 1)}
            >
              Move {exercise.name || `exercise ${exerciseIndex + 1}`} down
            </button>
            <button
              className="quiet-button"
              type="button"
              disabled={draft.exercises.length === 1}
              onClick={() => removeExercise(exerciseIndex)}
            >
              Remove exercise
            </button>
          </div>
          {exercise.sets.map((set, setIndex) => (
            <SetFields
              key={set.id}
              exerciseIndex={exerciseIndex}
              setIndex={setIndex}
              value={set}
              onChange={(value) =>
                updateExercise(exerciseIndex, {
                  ...exercise,
                  sets: exercise.sets.map((item, itemIndex) =>
                    itemIndex === setIndex ? value : item,
                  ),
                })
              }
              onRemove={() =>
                updateExercise(exerciseIndex, {
                  ...exercise,
                  sets: exercise.sets.filter((_, itemIndex) => itemIndex !== setIndex),
                })
              }
              onMove={(direction) =>
                updateExercise(exerciseIndex, {
                  ...exercise,
                  sets: moveItem(exercise.sets, setIndex, direction),
                })
              }
              canMoveDown={setIndex < exercise.sets.length - 1}
              removable={exercise.sets.length > 1}
            />
          ))}
          <button
            className="quiet-button"
            type="button"
            onClick={() =>
              updateExercise(exerciseIndex, { ...exercise, sets: [...exercise.sets, emptySet()] })
            }
          >
            Add set
          </button>
        </div>
      ))}
      <button className="quiet-button sheet-action" type="button" onClick={addExercise}>
        Add exercise
      </button>
    </fieldset>
  );
}

function SetFields({
  exerciseIndex,
  setIndex,
  value,
  onChange,
  onRemove,
  onMove,
  canMoveDown,
  removable,
}: {
  exerciseIndex: number;
  setIndex: number;
  value: SetDraft;
  onChange: (value: SetDraft) => void;
  onRemove: () => void;
  onMove: (direction: -1 | 1) => void;
  canMoveDown: boolean;
  removable: boolean;
}) {
  const prefix = `Exercise ${exerciseIndex + 1} set ${setIndex + 1}`;
  return (
    <div className="set-row">
      <label>
        Reps
        <input
          aria-label={`${prefix} reps`}
          inputMode="numeric"
          value={value.reps}
          onChange={(event) => onChange({ ...value, reps: event.target.value })}
        />
      </label>
      <label>
        Load
        <input
          aria-label={`${prefix} load`}
          inputMode="decimal"
          value={value.load}
          onChange={(event) => onChange({ ...value, load: event.target.value })}
        />
      </label>
      <label>
        Unit
        <select
          aria-label={`${prefix} unit`}
          value={value.unit}
          onChange={(event) => onChange({ ...value, unit: event.target.value as SetDraft["unit"] })}
        >
          <option value="kg">kg</option>
          <option value="lb">lb</option>
        </select>
      </label>
      <label>
        Basis
        <select
          aria-label={`${prefix} basis`}
          value={value.basis}
          onChange={(event) =>
            onChange({ ...value, basis: event.target.value as SetDraft["basis"] })
          }
        >
          <option value="total">Total</option>
          <option value="per_hand">Per hand</option>
        </select>
      </label>
      {removable ? (
        <div className="set-actions">
          <button
            className="quiet-button"
            type="button"
            disabled={setIndex === 0}
            aria-label={`Move ${prefix.toLowerCase()} up`}
            onClick={() => onMove(-1)}
          >
            Up
          </button>
          <button
            className="quiet-button"
            type="button"
            disabled={!canMoveDown}
            aria-label={`Move ${prefix.toLowerCase()} down`}
            onClick={() => onMove(1)}
          >
            Down
          </button>
          <button
            className="quiet-button"
            type="button"
            aria-label={`Remove ${prefix.toLowerCase()}`}
            onClick={onRemove}
          >
            Remove
          </button>
        </div>
      ) : null}
    </div>
  );
}

function moveItem<T>(items: T[], index: number, direction: -1 | 1): T[] {
  const target = index + direction;
  if (target < 0 || target >= items.length) return items;
  const reordered = [...items];
  [reordered[index], reordered[target]] = [reordered[target], reordered[index]];
  return reordered;
}

export function CardioFields({
  draft,
  onChange,
}: { draft: TemplateDraft; onChange: (draft: TemplateDraft) => void }) {
  return (
    <fieldset className="target-sheet">
      <legend>Targets</legend>
      <label>
        Duration in minutes (optional)
        <input
          inputMode="numeric"
          value={draft.duration}
          onChange={(event) => onChange({ ...draft, duration: event.target.value })}
        />
      </label>
      <div className="distance-fields">
        <label>
          Distance (optional)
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
                distanceUnit: event.target.value as TemplateDraft["distanceUnit"],
              })
            }
          >
            <option value="km">km</option>
            <option value="mi">mi</option>
          </select>
        </label>
      </div>
    </fieldset>
  );
}

import { apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Exercise, type Goal, type Units, goalKindLine, goalThreshold } from "./format";
import { Choice, Field, Sheet, blankToNull, decimal, inputClass, useSave } from "./ui";

type GoalIn = components["schemas"]["GoalIn"];

export function AddGoalSheet({
  seasonId,
  units,
  onClose,
}: {
  seasonId: string;
  units: Units;
  onClose: () => void;
}) {
  const [ids] = useState(() => ({ goal: crypto.randomUUID(), system: crypto.randomUUID() }));
  const [kind, setKind] = useState<GoalIn["kind"]>("reach");
  const [reads, setReads] = useState<GoalIn["reads"]>("goal_values");
  const [direction, setDirection] = useState<GoalIn["direction"]>("at_least");
  const [title, setTitle] = useState("");
  const [unit, setUnit] = useState("");
  const [threshold, setThreshold] = useState("");
  const [high, setHigh] = useState("");
  const [endDate, setEndDate] = useState("");
  const [identity, setIdentity] = useState("");
  const [systemTitle, setSystemTitle] = useState("");
  const [whenWhere, setWhenWhere] = useState("");
  const [exerciseId, setExerciseId] = useState("");
  const [reps, setReps] = useState("1");
  // A personal record reads the heaviest load for some reps (SEA-2d), so only
  // exercises measured by reps; the library loads with the sheet.
  const library = useQuery({ queryKey: ["exercises"], queryFn: () => apiFetch("/api/exercises") });
  const lifts = library.data?.exercises.filter((e) => e.measured_by === "reps") ?? [];
  const exercise = lifts.find((e) => e.id === exerciseId) ?? lifts[0];
  const record = reads === "personal_record";
  const weightUnit = units === "us" ? "lb" : "kg";
  const between = direction === "between" && kind === "keep";
  const save = useSave(
    () =>
      apiFetch("/api/goals", {
        method: "post",
        body: {
          id: ids.goal,
          season_id: seasonId,
          title,
          identity: blankToNull(identity),
          kind,
          reads,
          direction: record
            ? "at_least"
            : between
              ? "between"
              : direction === "between"
                ? "at_least"
                : direction,
          threshold: decimal(threshold),
          threshold_high: between && !record ? decimal(high) : null,
          load_unit: reads === "goal_values" ? null : weightUnit,
          unit: reads === "goal_values" ? unit : null,
          exercise_id: record ? (exercise?.id ?? null) : null,
          reps: record ? Number(reps) : null,
          end_date: endDate || null,
          system_ids: [],
          first_system: { id: ids.system, title: systemTitle, when_where: blankToNull(whenWhere) },
        },
      }),
    onClose,
  );
  const unitText = reads === "goal_values" ? unit || "units" : weightUnit;
  return (
    <Sheet
      title="Add goal"
      busy={save.isPending}
      error={save.error}
      submitLabel="Add goal"
      onSubmit={() => save.mutate()}
      onClose={onClose}
    >
      <Choice
        legend="Kind"
        value={kind}
        options={[
          ["reach", "Achievement"],
          ["keep", "State"],
        ]}
        onChange={(value) => {
          setKind(value);
          if (value === "reach" && direction === "between") setDirection("at_least");
          // A personal record is reached once; it is never kept.
          if (value === "keep" && reads === "personal_record") setReads("goal_values");
        }}
      />
      <Field label="The result, in your words">
        {(fid) => (
          <input
            id={fid}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className={inputClass}
            placeholder={kind === "reach" ? "5 km in under 25 minutes" : "Body weight 75 to 78 kg"}
          />
        )}
      </Field>
      <Choice
        legend="What it reads"
        columns={kind === "reach" ? 3 : 2}
        value={reads}
        options={[
          ["goal_values", "Values I record"],
          ["body_weight", "Body weight"],
          ...(kind === "reach"
            ? ([["personal_record", "Personal record"]] as [GoalIn["reads"], string][])
            : []),
        ]}
        onChange={setReads}
      />
      {record && (
        <RecordFields
          lifts={lifts}
          exercise={exercise}
          setExerciseId={setExerciseId}
          reps={reps}
          setReps={setReps}
          load={threshold}
          setLoad={setThreshold}
          unit={weightUnit}
          failed={library.isError}
        />
      )}
      {reads === "goal_values" && (
        <Field label="Unit" hint="Such as min, cm or km. Values you record stay in it.">
          {(fid) => (
            <input
              id={fid}
              value={unit}
              onChange={(e) => setUnit(e.target.value)}
              className={inputClass}
            />
          )}
        </Field>
      )}
      {!record && (
        <>
          <Choice
            legend="Direction"
            columns={kind === "keep" ? 3 : 2}
            value={direction}
            options={[
              ["at_least", "At least"],
              ["at_most", "At most"],
              ...(kind === "keep"
                ? ([["between", "Between"]] as [GoalIn["direction"], string][])
                : []),
            ]}
            onChange={setDirection}
          />
          <div className={`grid gap-3 ${between ? "grid-cols-2" : "grid-cols-1"}`}>
            <Field label={between ? `From (${unitText})` : `Number (${unitText})`}>
              {(fid) => (
                <input
                  id={fid}
                  inputMode="decimal"
                  value={threshold}
                  onChange={(e) => setThreshold(e.target.value)}
                  className={`${inputClass} tabular-nums`}
                />
              )}
            </Field>
            {between && (
              <Field label={`To (${unitText})`}>
                {(fid) => (
                  <input
                    id={fid}
                    inputMode="decimal"
                    value={high}
                    onChange={(e) => setHigh(e.target.value)}
                    className={`${inputClass} tabular-nums`}
                  />
                )}
              </Field>
            )}
          </div>
        </>
      )}
      <Field label={kind === "reach" ? "Reach it by (optional)" : "Keep it until (optional)"}>
        {(fid) => (
          <input
            id={fid}
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className={inputClass}
          />
        )}
      </Field>
      <Field label="Who you're becoming (optional)">
        {(fid) => (
          <input
            id={fid}
            value={identity}
            onChange={(e) => setIdentity(e.target.value)}
            className={inputClass}
            placeholder="someone who trains"
          />
        )}
      </Field>
      <div className="space-y-3 rounded-2xl bg-cream p-3">
        <Field label="First system: how you'll pursue it">
          {(fid) => (
            <input
              id={fid}
              value={systemTitle}
              onChange={(e) => setSystemTitle(e.target.value)}
              className={inputClass}
              placeholder="Run three times a week"
            />
          )}
        </Field>
        <Field label="When and where (optional)">
          {(fid) => (
            <input
              id={fid}
              value={whenWhere}
              onChange={(e) => setWhenWhere(e.target.value)}
              className={inputClass}
              placeholder="Tue, Thu and Sat mornings"
            />
          )}
        </Field>
      </div>
      <p className="text-xs text-muted">
        Its kind, what it reads, the number and the date are fixed once added.
      </p>
    </Sheet>
  );
}

// A personal record's exercise, reps and load (SEA-2d). A bodyweight-plus-added
// exercise reads its added load, so a first unassisted pull-up is 1 rep at 0.
function RecordFields({
  lifts,
  exercise,
  setExerciseId,
  reps,
  setReps,
  load,
  setLoad,
  unit,
  failed,
}: {
  lifts: Exercise[];
  exercise: Exercise | undefined;
  setExerciseId: (id: string) => void;
  reps: string;
  setReps: (v: string) => void;
  load: string;
  setLoad: (v: string) => void;
  unit: string;
  failed: boolean;
}) {
  const added = exercise?.load_convention === "bodyweight_plus";
  const perHand = exercise?.load_convention === "per_hand";
  return (
    <div className="space-y-3 rounded-2xl bg-cream p-3">
      <Field label="Exercise">
        {(fid) => (
          <select
            id={fid}
            value={exercise?.id ?? ""}
            onChange={(e) => setExerciseId(e.target.value)}
            className={inputClass}
          >
            {lifts.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
        )}
      </Field>
      {failed && (
        <p role="alert" className="text-sm text-danger">
          Koach couldn't load your exercises. Close the sheet and open it again.
        </p>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Reps, at least">
          {(fid) => (
            <input
              id={fid}
              inputMode="numeric"
              value={reps}
              onChange={(e) => setReps(e.target.value)}
              className={`${inputClass} tabular-nums`}
            />
          )}
        </Field>
        <Field
          label={`${added ? "Added load" : perHand ? "Load per hand" : "Load"}, at least (${unit})`}
        >
          {(fid) => (
            <input
              id={fid}
              inputMode="decimal"
              value={load}
              placeholder={added ? "0" : undefined}
              onChange={(e) => setLoad(e.target.value)}
              className={`${inputClass} tabular-nums`}
            />
          )}
        </Field>
      </div>
      <p className="text-xs text-muted">
        Reached by your heaviest working set with that many reps. Warm-ups never count.
      </p>
    </div>
  );
}

export function EditGoalSheet({
  goal,
  units,
  exercises,
  onClose,
}: { goal: Goal; units: Units; exercises: Exercise[]; onClose: () => void }) {
  const [title, setTitle] = useState(goal.title);
  const [identity, setIdentity] = useState(goal.identity ?? "");
  const [removing, setRemoving] = useState(false);
  const save = useSave(
    () =>
      removing
        ? apiFetch("/api/goals/{goal_id}", { method: "delete", params: { goal_id: goal.id } })
        : apiFetch("/api/goals/{goal_id}", {
            method: "patch",
            params: { goal_id: goal.id },
            body: { title, identity: blankToNull(identity) },
          }),
    onClose,
  );
  return (
    <Sheet
      title={removing ? "Remove this goal?" : "Edit goal"}
      busy={save.isPending}
      error={save.error}
      submitLabel={removing ? "Remove goal" : "Save"}
      onSubmit={() => save.mutate()}
      onClose={removing ? () => setRemoving(false) : onClose}
      remove={removing ? undefined : { label: "Remove goal", onClick: () => setRemoving(true) }}
    >
      {removing ? (
        <p className="text-sm">
          “{goal.title}” and its systems and habits end today. Earlier days and weeks still show
          them, and nothing you recorded is deleted.
        </p>
      ) : (
        <>
          <Field label="The result, in your words">
            {(fid) => (
              <input
                id={fid}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className={inputClass}
              />
            )}
          </Field>
          <Field label="Who you're becoming (optional)">
            {(fid) => (
              <input
                id={fid}
                value={identity}
                onChange={(e) => setIdentity(e.target.value)}
                className={inputClass}
              />
            )}
          </Field>
          <div className="rounded-2xl bg-cream p-3 text-sm">
            <p className="font-semibold">{goalKindLine(goal)}</p>
            <p className="text-muted">{goalThreshold(goal, units, exercises)}</p>
            <p className="mt-1 text-xs text-muted">
              To change these, remove the goal and add another.
            </p>
          </div>
        </>
      )}
    </Sheet>
  );
}

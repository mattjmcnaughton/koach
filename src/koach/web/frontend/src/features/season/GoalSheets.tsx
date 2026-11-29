import { apiFetch } from "@/lib/api";
import type { components } from "@/lib/api.gen";
import { useState } from "react";
import { type Goal, type Units, goalKindLine, goalThreshold } from "./format";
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
  const [reads, setReads] = useState<"goal_values" | "body_weight">("goal_values");
  const [direction, setDirection] = useState<GoalIn["direction"]>("at_least");
  const [title, setTitle] = useState("");
  const [unit, setUnit] = useState("");
  const [threshold, setThreshold] = useState("");
  const [high, setHigh] = useState("");
  const [endDate, setEndDate] = useState("");
  const [identity, setIdentity] = useState("");
  const [systemTitle, setSystemTitle] = useState("");
  const [whenWhere, setWhenWhere] = useState("");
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
          direction: between ? "between" : direction === "between" ? "at_least" : direction,
          threshold: decimal(threshold),
          threshold_high: between ? decimal(high) : null,
          load_unit: reads === "body_weight" ? weightUnit : null,
          unit: reads === "goal_values" ? unit : null,
          end_date: endDate || null,
          first_system: { id: ids.system, title: systemTitle, when_where: blankToNull(whenWhere) },
        },
      }),
    onClose,
  );
  const unitText = reads === "body_weight" ? weightUnit : unit || "units";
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
          ["reach", "Reach it once"],
          ["keep", "Keep it within"],
        ]}
        onChange={(value) => {
          setKind(value);
          if (value === "reach" && direction === "between") setDirection("at_least");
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
        value={reads}
        options={[
          ["goal_values", "Values I record"],
          ["body_weight", "Body weight"],
        ]}
        onChange={setReads}
      />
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
      <Choice
        legend="Direction"
        columns={kind === "keep" ? 3 : 2}
        value={direction}
        options={[
          ["at_least", "At least"],
          ["at_most", "At most"],
          ...(kind === "keep" ? ([["between", "Between"]] as [GoalIn["direction"], string][]) : []),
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

export function EditGoalSheet({
  goal,
  units,
  onClose,
}: { goal: Goal; units: Units; onClose: () => void }) {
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
            <p className="text-muted">{goalThreshold(goal, units)}</p>
            <p className="mt-1 text-xs text-muted">
              To change these, remove the goal and add another.
            </p>
          </div>
        </>
      )}
    </Sheet>
  );
}

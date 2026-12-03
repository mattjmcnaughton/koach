import { apiFetch } from "@/lib/api";
import { Field, Sheet, inputClass, saveLabel } from "@/ui";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Goal, type Units, goalThreshold, goalValueText, shortDate } from "./format";
import { decimal, useSave } from "./ui";

type Value = { id: string; on_date: string; value: string };

// Add value (design.md, SEA-2e): the goal and what it reads, a date, the number
// in the goal's unit, and the values so far beneath, newest first. Tapping one
// edits or deletes it. A date holds one value, so saving on one replaces it.
export function GoalValueSheet({
  goal,
  units,
  today,
  onClose,
}: {
  goal: Goal;
  units: Units;
  today: string;
  onClose: () => void;
}) {
  const values = useQuery({
    queryKey: ["season", "goal-values", goal.id],
    queryFn: () => apiFetch("/api/goals/{goal_id}/values", { params: { goal_id: goal.id } }),
  });
  // Chosen when the sheet opens, so saving again returns the first save (3.4).
  const [id] = useState(() => crypto.randomUUID());
  const [editing, setEditing] = useState<Value | null>(null);
  const [onDate, setOnDate] = useState(today);
  const [number, setNumber] = useState("");
  const list = values.data?.values ?? [];
  const replaces = !editing && list.some((v) => v.on_date === onDate);

  const save = useSave(
    () =>
      editing
        ? apiFetch("/api/goal-values/{value_id}", {
            method: "patch",
            params: { value_id: editing.id },
            body: { on_date: onDate, value: decimal(number) },
          })
        : apiFetch("/api/goal-values", {
            method: "post",
            body: { id, goal_id: goal.id, on_date: onDate, value: decimal(number) },
          }),
    onClose,
  );
  const remove = useSave(
    () =>
      apiFetch("/api/goal-values/{value_id}", {
        method: "delete",
        params: { value_id: editing?.id ?? "" },
      }),
    onClose,
  );

  return (
    <Sheet
      title={editing ? "Edit value" : "Add value"}
      busy={save.isPending || remove.isPending}
      error={save.error ?? remove.error}
      submitLabel={saveLabel(
        "Save",
        save.isPending || remove.isPending,
        save.error ?? remove.error,
      )}
      onSubmit={() => save.mutate()}
      onClose={onClose}
      remove={editing ? { label: "Delete", onClick: () => remove.mutate() } : undefined}
    >
      <div>
        <p className="font-display font-semibold">{goal.title}</p>
        <p className="text-sm text-muted">{goalThreshold(goal, units)}</p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Date">
          {(fid) => (
            <input
              id={fid}
              type="date"
              value={onDate}
              min={goal.started_on}
              max={today}
              onChange={(e) => setOnDate(e.target.value)}
              className={inputClass}
            />
          )}
        </Field>
        <Field label={`Value (${goal.unit})`}>
          {(fid) => (
            <input
              id={fid}
              inputMode="decimal"
              value={number}
              onChange={(e) => setNumber(e.target.value)}
              className={inputClass}
            />
          )}
        </Field>
      </div>
      {replaces && (
        <p className="text-xs text-muted">{shortDate(onDate)} has a value. Saving replaces it.</p>
      )}
      {list.length > 0 && (
        <section aria-labelledby={`values-${goal.id}`}>
          <h3 id={`values-${goal.id}`} className="text-sm font-semibold">
            Recorded so far
          </h3>
          <ul className="mt-1 divide-y divide-line rounded-xl bg-cream">
            {list.map((v) => (
              <li key={v.id}>
                <button
                  type="button"
                  aria-pressed={editing?.id === v.id}
                  onClick={() => {
                    setEditing(v);
                    setOnDate(v.on_date);
                    setNumber(v.value);
                  }}
                  className={`flex min-h-11 w-full items-center justify-between rounded-xl px-3 text-left text-sm transition-colors [@media(hover:hover)]:hover:bg-cream-deep ${
                    editing?.id === v.id ? "font-semibold text-pine-strong" : ""
                  }`}
                >
                  <span>{shortDate(v.on_date)}</span>
                  <span className="tabular-nums">{goalValueText(goal, v.value, units)}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Sheet>
  );
}

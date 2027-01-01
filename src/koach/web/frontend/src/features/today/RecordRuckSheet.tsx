import { type Exercise, type Units, distanceUnit, typed } from "@/features/training/training";
import type { PlanItem } from "@/features/week/plans";
import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Field, Sheet, inputClass } from "@/ui";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import type { PlanRecording } from "./planText";

/**
 * Record ruck: a planned ruck recorded after the fact with its time, pack
 * weight and, optionally, distance. They are one added set of the Ruck
 * exercise, whose time and distance the server sums into the session's, as a
 * run's segments; a blank field stays unknown (constitution 1.1). Finish
 * hands the result on, as Record run does.
 */
export function RecordRuckSheet({
  item,
  units,
  ruck,
  onClose,
  onRecorded,
}: {
  item: PlanItem;
  units: Units;
  ruck: Exercise;
  onClose: () => void;
  onRecorded: (found: PlanRecording) => void;
}) {
  const [minutes, setMinutes] = useState("");
  const [distance, setDistance] = useState("");
  const [weight, setWeight] = useState("");
  // Chosen when the sheet opens, so Finish again after a lost answer records once.
  const [id] = useState(() => crypto.randomUUID());
  const unit = distanceUnit(units);
  const record = useMutation({
    mutationFn: () => {
      const m = typed(minutes);
      const d = typed(distance);
      const w = typed(weight);
      const said = m !== null || d !== null || w !== null;
      return apiFetch("/api/planned-workouts/{plan_item_id}/record", {
        method: "post",
        params: { plan_item_id: item.id },
        body: {
          id,
          changes: said
            ? [
                {
                  exercise_id: ruck.id,
                  set_type: "working" as const,
                  remove: false,
                  ...(m === null ? {} : { duration_seconds: Math.round(Number(m) * 60) }),
                  ...(d === null ? {} : { distance: { value: d, unit } }),
                  ...(w === null ? {} : { load: { value: w, unit: ruck.unit } }),
                },
              ]
            : [],
        },
      });
    },
    onSuccess: onRecorded,
  });
  const number = (
    fieldId: string,
    label: string,
    value: string,
    set: (v: string) => void,
    mode: "decimal" | "numeric" = "decimal",
  ) => (
    <Field id={fieldId} label={label}>
      <input
        id={fieldId}
        inputMode={mode}
        autoComplete="off"
        placeholder="—"
        value={value}
        onChange={(event) => set(event.target.value)}
        className={`${inputClass} tabular-nums`}
      />
    </Field>
  );
  return (
    <Sheet
      title={`Record ${item.workout?.name ?? "ruck"}`}
      busy={record.isPending}
      onClose={onClose}
      onSubmit={() => record.mutate()}
      submitLabel={record.isPending ? "Saving…" : record.isError ? "Finish again" : "Finish"}
    >
      <div className="grid grid-cols-3 gap-3">
        {number("ruck-minutes", "Minutes", minutes, setMinutes)}
        {number("ruck-weight", `Pack (${ruck.unit})`, weight, setWeight)}
        {number("ruck-distance", unit === "mi" ? "Miles" : "Kilometres", distance, setDistance)}
      </div>
      <p className="text-xs text-muted">Distance is optional.</p>
      {record.isError && (
        <FailureNote>
          {record.error instanceof ApiError && record.error.code === "plan_item_recorded"
            ? "This ruck is already recorded. Close this to see it."
            : "That didn't reach Koach. What you typed is still here; Finish again."}
        </FailureNote>
      )}
    </Sheet>
  );
}

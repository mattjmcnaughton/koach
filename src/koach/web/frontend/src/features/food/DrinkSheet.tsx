import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { FailureNote, Field, FoodDialog, dangerButton, inputClass } from "./FoodDialog";
import { type Drink, type Entry, type Units, displayVolume, volumeUnit } from "./food";
import { amount } from "./portions";

type Props = {
  date: string;
  units: Units;
  entry?: Entry & { drink: Drink };
  onClose: () => void;
};

// Record or edit a drink (FOOD-5): what it was, and optionally how much and its
// calories. A blank calories field is stored as unknown, never 0 (1.1).
export function DrinkSheet({ date, units, entry, onClose }: Props) {
  const queryClient = useQueryClient();
  const drink = entry?.drink;
  const unit = volumeUnit(units);
  const [id] = useState(() => entry?.id ?? crypto.randomUUID());
  const initial = {
    what: drink?.what ?? "",
    volume: drink?.volume_ml != null ? String(displayVolume(drink.volume_ml, units)) : "",
    calories: drink?.calories ?? "",
    time: entry?.local_time?.slice(0, 5) ?? "",
  };
  const [what, setWhat] = useState(initial.what);
  const [volume, setVolume] = useState(initial.volume);
  const [calories, setCalories] = useState(initial.calories);
  const [time, setTime] = useState(initial.time);

  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: ["entries"] });
    onClose();
  };
  const quantity = () => {
    const value = amount(volume);
    return value === null ? null : { value, unit };
  };
  const save = useMutation({
    mutationFn: async () => {
      const localTime = time ? `${time}:00` : null;
      if (!entry) {
        const body = {
          id,
          local_date: date,
          local_time: localTime,
          what: what.trim() || null,
          volume: quantity(),
          calories: amount(calories),
        };
        // Saving again unchanged after a lost answer returns the stored drink.
        await apiFetch("/api/drinks", { method: "post", body });
        return;
      }
      // Only what changed, so an estimate the person left alone keeps its mark.
      const body: Record<string, unknown> = {};
      if (time !== initial.time) body.local_time = localTime;
      if (what !== initial.what) body.what = what.trim() || null;
      if (volume !== initial.volume) body.volume = quantity();
      if (calories !== initial.calories) body.calories = amount(calories);
      await apiFetch("/api/drinks/{entry_id}", {
        method: "patch",
        params: { entry_id: id },
        body: body as never,
      });
    },
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/entries/{entry_id}", { method: "delete", params: { entry_id: id } }),
    onSuccess: done,
  });
  const busy = save.isPending || remove.isPending;
  const failed = save.error ?? remove.error;
  const mark = (column: string, typed: string, saved: string) =>
    !!drink?.estimated.includes(column) && typed === saved;

  return (
    <FoodDialog
      title={entry ? "Edit drink" : "Add a drink"}
      busy={busy}
      onClose={onClose}
      onSubmit={() => save.mutate()}
      submitLabel={save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
      danger={
        entry && (
          <button
            type="button"
            disabled={busy}
            onClick={() => remove.mutate()}
            className={dangerButton}
          >
            {remove.isPending ? "Deleting…" : "Delete"}
          </button>
        )
      }
    >
      <div className="grid grid-cols-[minmax(0,1fr)_8rem] gap-3">
        <Field id="drink-what" label="What">
          <input
            id="drink-what"
            value={what}
            placeholder="Water"
            autoComplete="off"
            onChange={(event) => setWhat(event.target.value)}
            className={inputClass}
          />
        </Field>
        <Field id="drink-time" label="Time">
          <input
            id="drink-time"
            type="time"
            value={time}
            onChange={(event) => setTime(event.target.value)}
            className={inputClass}
          />
        </Field>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field
          id="drink-volume"
          label={`Amount (${unit === "fl_oz" ? "fl oz" : "ml"})`}
          estimate={mark("volume_ml", volume, initial.volume)}
        >
          <input
            id="drink-volume"
            inputMode="decimal"
            autoComplete="off"
            placeholder="—"
            value={volume}
            onChange={(event) => setVolume(event.target.value)}
            className={`${inputClass} tabular-nums`}
          />
        </Field>
        <Field
          id="drink-calories"
          label="Calories (kcal)"
          estimate={mark("calories", calories, initial.calories)}
        >
          <input
            id="drink-calories"
            inputMode="decimal"
            autoComplete="off"
            placeholder="—"
            value={calories}
            onChange={(event) => setCalories(event.target.value)}
            className={`${inputClass} tabular-nums`}
          />
        </Field>
      </div>
      {failed && (
        <FailureNote>
          {failed instanceof ApiError && failed.status === 422
            ? "Enter amounts of 0 or more."
            : failed instanceof ApiError && failed.status === 409
              ? "Koach saved this drink before your last change. Open it from Today's log to change it."
              : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
    </FoodDialog>
  );
}

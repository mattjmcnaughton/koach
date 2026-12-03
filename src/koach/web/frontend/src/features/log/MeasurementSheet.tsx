import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  type Entry,
  type MeasurementKind,
  type Units,
  displayNumber,
  kindLabels,
  unitFor,
  unitText,
} from "./measurements";

type Props = {
  date: string;
  units: Units;
  /** The entry to edit; absent to record a new one. */
  entry?: Entry;
  /** Record only this kind, without the choice of kind, such as You's Weigh in. */
  kind?: MeasurementKind;
  /** The kinds to choose from, when not every kind; one records only it. */
  kinds?: MeasurementKind[];
  /** A grey guide in the empty value, such as the last weight; never saved. */
  guide?: string;
  onClose: () => void;
};

// Record or edit a measurement (LOG-1, LOG-5): a bottom sheet on a phone and a
// centred dialog from md up (design.md, Sheet). Only the kind and date are needed
// (constitution 1.8). The entry's ID is chosen when the sheet opens, so saving
// again after a lost answer returns the same entry (constitution 3.4).
export function MeasurementSheet({ date, units, entry, kind: one, kinds, guide, onClose }: Props) {
  const choices = kinds ?? (Object.keys(kindLabels) as MeasurementKind[]);
  const only = one ?? (choices.length === 1 ? choices[0] : undefined);
  const dialog = useRef<HTMLDialogElement>(null);
  const queryClient = useQueryClient();
  const [id] = useState(() => entry?.id ?? crypto.randomUUID());
  const initialKind: MeasurementKind = entry?.measurement?.kind ?? only ?? choices[0];
  const initialValue =
    entry?.measurement?.value != null
      ? String(displayNumber(entry.measurement.value, unitFor(initialKind, units)))
      : "";
  const initialTime = entry?.local_time?.slice(0, 5) ?? "";
  const [kind, setKind] = useState<MeasurementKind>(initialKind);
  const [value, setValue] = useState(initialValue);
  const [time, setTime] = useState(initialTime);
  const unit = unitFor(kind, units);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: ["entries"] });
    // Maintenance calories read the latest weigh-in (R2 TDD 5.1).
    await queryClient.invalidateQueries({ queryKey: ["calorie-target"] });
    onClose();
  };

  const save = useMutation({
    mutationFn: async () => {
      const typed = value.trim().replace(/,/g, "");
      const quantity = typed === "" ? null : { value: typed, unit };
      if (!entry) {
        const body = { id, kind, local_date: date, local_time: time || null, value: quantity };
        try {
          return await apiFetch("/api/measurements", { method: "post", body });
        } catch (error) {
          // An earlier Save went through but its answer was lost, and the person
          // has changed something since: save the change onto that entry.
          if (!(error instanceof ApiError && error.status === 409)) throw error;
          return apiFetch("/api/measurements/{entry_id}", {
            method: "patch",
            params: { entry_id: id },
            body: { local_time: body.local_time, value: quantity },
          });
        }
      }
      // Only what the person changed, so an untouched estimate keeps its mark.
      const body: { local_time?: string | null; value?: typeof quantity } = {};
      if (time !== initialTime) body.local_time = time || null;
      if (value !== initialValue) body.value = quantity;
      return apiFetch("/api/measurements/{entry_id}", {
        method: "patch",
        params: { entry_id: id },
        body,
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
  const invalid = failed instanceof ApiError && failed.status === 422;

  return createPortal(
    <dialog
      ref={dialog}
      aria-labelledby="measurement-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="fixed inset-x-0 top-auto bottom-0 m-0 h-fit w-full max-w-none rounded-t-3xl bg-card p-0 text-ink shadow-dock backdrop:bg-ink/40 md:inset-0 md:m-auto md:max-w-md md:rounded-3xl"
    >
      <form
        className="space-y-4 p-5 pb-[max(var(--safe-bottom),1.25rem)] md:pb-5"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <h2 id="measurement-title" className="font-display text-xl font-semibold">
          {entry
            ? kindLabels[kind]
            : only === "body_weight"
              ? "Weigh in"
              : only
                ? `Add ${kindLabels[only].toLowerCase()}`
                : "Add a measurement"}
        </h2>

        {!entry && !only && (
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold">What</legend>
            <div className="grid grid-cols-3 gap-2">
              {choices.map((choice) => (
                <label
                  key={choice}
                  className={`relative flex min-h-11 items-center justify-center rounded-xl border px-2 text-center text-sm font-semibold transition-colors ${
                    kind === choice
                      ? "border-pine bg-pine-soft text-pine-strong"
                      : "border-edge bg-card text-ink [@media(hover:hover)]:hover:bg-cream"
                  }`}
                >
                  <input
                    type="radio"
                    name="kind"
                    value={choice}
                    checked={kind === choice}
                    onChange={() => setKind(choice)}
                    className="absolute inset-0 size-full cursor-pointer appearance-none rounded-xl"
                  />
                  {kindLabels[choice]}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        <div className="grid grid-cols-[minmax(0,1fr)_8rem] gap-3">
          <div className="space-y-1.5">
            <label htmlFor="measurement-value" className="block text-sm font-semibold">
              {kind === "sleep" ? "Hours slept" : kind === "steps" ? "Steps" : `Weight in ${unit}`}
            </label>
            <div className="flex items-center gap-2">
              <input
                id="measurement-value"
                inputMode="decimal"
                autoComplete="off"
                value={value}
                placeholder={guide}
                onChange={(event) => setValue(event.target.value)}
                className="block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink tabular-nums placeholder:text-faint"
              />
              <span className="shrink-0 text-sm text-muted">{unitText[unit]}</span>
            </div>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="measurement-time" className="block text-sm font-semibold">
              Time
            </label>
            <input
              id="measurement-time"
              type="time"
              value={time}
              onChange={(event) => setTime(event.target.value)}
              className="block min-h-11 w-full rounded-xl border border-edge bg-card px-3 text-base text-ink"
            />
          </div>
        </div>
        {kind !== "body_weight" && !entry && (
          <p className="text-xs text-muted">
            {kind === "sleep"
              ? "Counts for the day you woke. Saving replaces today's sleep."
              : "Saving replaces today's steps."}
          </p>
        )}

        {failed && (
          <p role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
            {invalid
              ? kind === "sleep"
                ? "Enter hours slept, from 0 to 24."
                : "Enter a number of 0 or more."
              : "That didn't reach Koach. What you typed is still here."}
          </p>
        )}
        <div className="flex items-center justify-between gap-2">
          {entry ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => remove.mutate()}
              className="inline-flex min-h-11 items-center justify-center rounded-2xl px-3 text-sm font-semibold text-danger transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-danger-soft"
            >
              {remove.isPending ? "Deleting…" : "Delete"}
            </button>
          ) : (
            <span />
          )}
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={onClose}
              className="inline-flex min-h-11 items-center justify-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold text-ink transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-cream"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="inline-flex min-h-11 items-center justify-center rounded-2xl bg-pine px-5 text-sm font-semibold text-white transition-[background-color,transform] active:scale-[0.98] disabled:opacity-50 [@media(hover:hover)]:hover:bg-pine-strong"
            >
              {save.isPending ? "Saving…" : save.isError ? "Save again" : "Save"}
            </button>
          </div>
        </div>
      </form>
    </dialog>,
    document.body,
  );
}

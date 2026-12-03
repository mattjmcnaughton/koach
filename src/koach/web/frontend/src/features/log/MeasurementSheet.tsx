import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Segmented, Sheet, dangerButton, inputClass } from "@/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  type Entry,
  type MeasurementKind,
  type Units,
  displayNumber,
  kindLabels,
  todayIn,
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
  // The day a new reading replaces, named when it isn't today: "Mon 30 Nov's".
  const profile = useQuery({
    queryKey: ["profile"],
    queryFn: () => apiFetch("/api/profile"),
    enabled: kind !== "body_weight" && !entry,
    staleTime: Number.POSITIVE_INFINITY,
  });
  const whose =
    profile.data && date !== todayIn(profile.data.time_zone)
      ? `${new Date(`${date}T12:00:00Z`).toLocaleDateString("en-GB", {
          timeZone: "UTC",
          weekday: "short",
          day: "numeric",
          month: "short",
        })}'s`
      : "today's";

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

  const title = entry
    ? kindLabels[kind]
    : only === "body_weight"
      ? "Weigh in"
      : only
        ? `Add ${kindLabels[only].toLowerCase()}`
        : "Add a measurement";

  return (
    <Sheet
      title={title}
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
      {!entry && !only && (
        <Segmented<MeasurementKind>
          legend="What"
          value={kind}
          onChange={setKind}
          columns={choices.length}
          options={choices.map((choice) => [choice, kindLabels[choice]])}
        />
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
              className={`${inputClass} tabular-nums`}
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
            className={inputClass}
          />
        </div>
      </div>
      {kind !== "body_weight" && !entry && (
        <p className="text-xs text-muted">
          {kind === "sleep"
            ? `Counts for the day you woke. Saving replaces ${whose} sleep.`
            : `Saving replaces ${whose} steps.`}
        </p>
      )}

      {failed && (
        <FailureNote>
          {invalid
            ? kind === "sleep"
              ? "Enter hours slept, from 0 to 24."
              : "Enter a number of 0 or more."
            : "That didn't reach Koach. What you typed is still here."}
        </FailureNote>
      )}
    </Sheet>
  );
}

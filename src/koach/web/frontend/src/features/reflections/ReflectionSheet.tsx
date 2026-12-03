import { type Entry, todayIn } from "@/features/log/measurements";
import { timeIn } from "@/features/today/today";
import { ApiError, apiFetch } from "@/lib/api";
import { FailureNote, Field, Sheet, dangerButton, inputClass } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { RATINGS, type Rating, type Ratings, type Reflection, reflectionEdit } from "./reflections";

type Props = {
  date: string;
  /** The reflection to edit; absent to record a new one. */
  entry?: Entry & { reflection: Reflection };
  onClose: () => void;
};

// Record or edit a reflection (LOG-6): five optional ratings, 1 to 5, and a
// note of any length. Only the date is needed (constitution 1.8), so an empty
// one saves. Tapping a chosen rating again clears it to unknown, never 3 (1.1).
// The ID is chosen when the sheet opens, so Save after a lost answer returns
// the same reflection (3.4).
export function ReflectionSheet({ date, entry, onClose }: Props) {
  const queryClient = useQueryClient();
  const saved = entry?.reflection;
  const [id] = useState(() => entry?.id ?? crypto.randomUUID());
  const savedTime = entry?.local_time?.slice(0, 5) ?? "";
  const [ratings, setRatings] = useState(
    () => Object.fromEntries(RATINGS.map(({ id }) => [id, saved?.[id] ?? null])) as Ratings,
  );
  const [note, setNote] = useState(saved?.note ?? "");
  // A new one on today starts at now on the profile's clock (constitution 6.1),
  // which the shell has already read; another day starts with no time.
  const [time, setTime] = useState(() => {
    if (entry) return savedTime;
    const zone = queryClient.getQueryData<{ time_zone: string }>(["profile"])?.time_zone;
    return zone && date === todayIn(zone) ? timeIn(zone) : "";
  });

  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: ["entries"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      const localTime = time ? `${time}:00` : null;
      if (!saved) {
        const body = {
          id,
          local_date: date,
          local_time: localTime,
          ...ratings,
          note: note.trim() || null,
        };
        try {
          return await apiFetch("/api/reflections", { method: "post", body });
        } catch (error) {
          // An earlier Save went through but its answer was lost, and the person
          // has changed something since: save the change onto that reflection.
          if (!(error instanceof ApiError && error.status === 409)) throw error;
          const { id: _, local_date: __, ...change } = body;
          return apiFetch("/api/reflections/{entry_id}", {
            method: "patch",
            params: { entry_id: id },
            body: change,
          });
        }
      }
      return apiFetch("/api/reflections/{entry_id}", {
        method: "patch",
        params: { entry_id: id },
        body: reflectionEdit(saved, savedTime, ratings, note, time),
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
  // An agent's estimate keeps its ≈ until the person picks another value.
  const estimated = (rating: Rating) =>
    !!saved?.estimated.includes(rating) && ratings[rating] === saved[rating];
  const pick = (rating: Rating, value: number) =>
    setRatings({ ...ratings, [rating]: ratings[rating] === value ? null : value });

  return (
    <Sheet
      title={entry ? "Reflection" : "How was the day?"}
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
      {entry && entry.source !== "person" && saved?.estimated.length ? (
        <p className="rounded-xl bg-plum-soft px-3 py-2 text-sm text-plum">
          ≈ marks ratings Koach estimated. Pick one and it becomes yours.
        </p>
      ) : null}
      <div className="space-y-3">
        {RATINGS.map((r) => (
          <fieldset key={r.id}>
            <legend className="mb-1 flex w-full items-baseline justify-between gap-2 text-sm">
              <span className="font-semibold">
                {estimated(r.id) && <span className="text-plum">≈ </span>}
                {r.label}
              </span>
              <span className="text-xs text-muted">
                1 {r.low} · 5 {r.high}
              </span>
            </legend>
            <div className="grid grid-cols-5 gap-1.5">
              {[1, 2, 3, 4, 5].map((n) => {
                const on = ratings[r.id] === n;
                return (
                  <button
                    key={n}
                    type="button"
                    aria-pressed={on}
                    aria-label={`${r.label} ${n}`}
                    onClick={() => pick(r.id, n)}
                    className={`min-h-11 rounded-xl border text-sm font-semibold tabular-nums transition-colors ${
                      on
                        ? "border-pine bg-pine text-on-pine"
                        : "border-transparent bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line"
                    }`}
                  >
                    {n}
                  </button>
                );
              })}
            </div>
          </fieldset>
        ))}
      </div>
      <Field id="reflection-note" label="Note">
        <textarea
          id="reflection-note"
          value={note}
          rows={4}
          onChange={(event) => setNote(event.target.value)}
          className={`${inputClass} max-h-[40dvh] min-h-28 py-2 leading-relaxed [field-sizing:content]`}
        />
      </Field>
      <div className="w-32">
        <Field id="reflection-time" label="Time">
          <input
            id="reflection-time"
            type="time"
            value={time}
            onChange={(event) => setTime(event.target.value)}
            className={inputClass}
          />
        </Field>
      </div>
      {failed && (
        <FailureNote>
          {failed instanceof ApiError && failed.status === 422
            ? "Each rating is from 1 to 5. Check the note isn't longer than 20,000 characters."
            : "That didn't reach Koach. What you chose is still here."}
        </FailureNote>
      )}
    </Sheet>
  );
}

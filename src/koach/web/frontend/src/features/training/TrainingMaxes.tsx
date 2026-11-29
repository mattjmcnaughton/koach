import { FailureNote, inputClass } from "@/features/food/FoodDialog";
import { todayIn } from "@/features/log/measurements";
import { shortDate } from "@/features/season/format";
import { apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { type Exercise, displayLoad } from "./training";

// The training max (TRN-7a): the person's own number from a date, which
// percentage loads read until a later one. Never an estimate (constitution 1.6).
export function TrainingMaxes({ exercise }: { exercise: Exercise }) {
  const queryClient = useQueryClient();
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const key = ["training-maxes", exercise.id];
  const maxes = useQuery({
    queryKey: key,
    queryFn: () =>
      apiFetch("/api/exercises/{exercise_id}/training-maxes", {
        params: { exercise_id: exercise.id },
      }),
  });
  const [from, setFrom] = useState<string | null>(null);
  const [load, setLoad] = useState("");
  const day = from ?? (profile.data ? todayIn(profile.data.time_zone) : "");
  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: key }),
      // Percentage loads in workouts and plans read the new number.
      queryClient.invalidateQueries({ queryKey: ["templates"] }),
      queryClient.invalidateQueries({ queryKey: ["entries"] }),
    ]);
  const params = (effective_from: string) => ({ exercise_id: exercise.id, effective_from });
  const set = useMutation({
    mutationFn: () =>
      apiFetch("/api/exercises/{exercise_id}/training-maxes/{effective_from}", {
        method: "put",
        params: params(day),
        body: { load: { value: load.trim(), unit: exercise.unit } },
      }),
    onSuccess: async () => {
      await refresh();
      setLoad("");
    },
  });
  const clear = useMutation({
    mutationFn: (effective_from: string) =>
      apiFetch("/api/exercises/{exercise_id}/training-maxes/{effective_from}", {
        method: "delete",
        params: params(effective_from),
      }),
    onSuccess: refresh,
  });
  const valid = Number(load) > 0 && day !== "";
  const rows = maxes.data ? [...maxes.data.training_maxes].reverse() : [];
  return (
    <section
      aria-label={`Training max for ${exercise.name}`}
      className="mb-2 space-y-2 rounded-2xl bg-cream p-3 text-xs"
    >
      <h3 className="text-sm font-semibold">Training max</h3>
      <p className="text-muted">
        Your own number. Percentage loads read the one in force on each workout's date.
      </p>
      {maxes.isError ? (
        <FailureNote>Koach couldn't load the training max for {exercise.name}.</FailureNote>
      ) : !maxes.data ? (
        <p className="text-muted">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="text-faint">None set: percentages read your estimated 1RM.</p>
      ) : (
        <ul className="divide-y divide-line">
          {rows.map((t) => (
            <li key={t.effective_from} className="flex items-center gap-2 py-1">
              <span className="flex-1 text-muted">From {shortDate(t.effective_from)}</span>
              <span className="tabular-nums font-semibold">
                {displayLoad(t.load_kg, exercise.unit)} {exercise.unit}
              </span>
              <button
                type="button"
                aria-label={`Remove the training max from ${shortDate(t.effective_from)}`}
                disabled={clear.isPending}
                onClick={() => clear.mutate(t.effective_from)}
                className="grid size-11 place-items-center rounded-full text-muted [@media(hover:hover)]:hover:bg-line"
              >
                <span aria-hidden="true">×</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-end gap-1.5">
        <label className="space-y-1">
          <span className="block text-muted">From</span>
          <input
            type="date"
            value={day}
            onChange={(event) => setFrom(event.target.value)}
            className={`${inputClass} px-2`}
          />
        </label>
        <label className="space-y-1">
          <span className="block text-muted">Load in {exercise.unit}</span>
          <input
            inputMode="decimal"
            autoComplete="off"
            placeholder={exercise.unit}
            value={load}
            onChange={(event) => setLoad(event.target.value)}
            className={`${inputClass} px-2 tabular-nums`}
          />
        </label>
        <button
          type="button"
          disabled={!valid || set.isPending}
          onClick={() => set.mutate()}
          className="inline-flex min-h-11 items-center rounded-2xl bg-pine px-4 text-sm font-semibold text-white disabled:opacity-50"
        >
          {set.isPending ? "Setting…" : "Set"}
        </button>
      </div>
      {(set.error || clear.error) && (
        <FailureNote>That didn't reach Koach. What you typed is still here.</FailureNote>
      )}
    </section>
  );
}

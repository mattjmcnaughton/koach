import { DrinkSheet } from "@/features/food/DrinkSheet";
import { MealSheet } from "@/features/food/MealSheet";
import { foodRow } from "@/features/food/food";
import { MeasurementSheet } from "@/features/log/MeasurementSheet";
import { type Entry, type Units, formatValue, kindLabels } from "@/features/log/measurements";
import { ReflectionSheet } from "@/features/reflections/ReflectionSheet";
import { reflectionRow } from "@/features/reflections/reflections";
import { ApiError, apiFetch } from "@/lib/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { AGENT_NAME, type EntryVerb } from "./conversation";
import "./conversation.css";

const link =
  "tap-44 inline-flex min-h-6 items-center font-semibold underline-offset-2 [@media(hover:hover)]:hover:underline";

/**
 * An entry a tool call recorded or changed, as a row with Edit and Delete
 * (AGT-2). It re-reads the entry, so one deleted since reads as deleted (TDD 5.7).
 */
export function EntryRow({
  entryId,
  verb,
  units,
}: {
  entryId: string;
  verb: EntryVerb;
  units: Units;
}) {
  const queryClient = useQueryClient();
  const entry = useQuery({
    queryKey: ["entries", "one", entryId],
    queryFn: () => apiFetch("/api/entries/{entry_id}", { params: { entry_id: entryId } }),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const remove = useMutation({
    mutationFn: () =>
      apiFetch("/api/entries/{entry_id}", { method: "delete", params: { entry_id: entryId } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["entries"] }),
  });

  if (entry.error instanceof ApiError && entry.error.status === 404) {
    return <p className="text-xs text-faint">{verb} an entry · Deleted since</p>;
  }
  if (entry.isError) {
    return <p className="text-xs text-faint">{verb} an entry · Couldn't load it</p>;
  }
  if (!entry.data) return <p className="text-xs text-faint">{verb} an entry…</p>;

  const e: Entry = entry.data;
  const food = foodRow(e, units) ?? reflectionRow(e);
  const title = food?.title ?? (e.measurement ? kindLabels[e.measurement.kind] : e.kind);
  const detail = food?.detail ?? formatValue(e, units);
  return (
    <div className="flex items-start gap-2.5 rounded-2xl bg-cream/70 px-3 py-2">
      <span
        className="mt-1.5 size-2 shrink-0 rounded-full bg-pine"
        aria-hidden="true"
        data-entry-kind={e.kind}
      />
      <div className="min-w-0 flex-1 text-sm">
        <p>
          <span className="text-muted">{verb}</span> <span className="font-semibold">{title}</span>
        </p>
        <p className="flex flex-wrap items-center gap-x-1.5 text-xs text-muted">
          <span className="tabular-nums">{detail}</span>
          <span className="text-faint" aria-hidden="true">
            ·
          </span>
          <button
            type="button"
            className={`${link} text-pine-strong`}
            onClick={() => setEditing(true)}
          >
            Edit<span className="sr-only"> {title}</span>
          </button>
          <span className="text-faint" aria-hidden="true">
            ·
          </span>
          <button
            type="button"
            className={`${link} text-danger`}
            disabled={remove.isPending}
            onClick={() => (confirming ? remove.mutate() : setConfirming(true))}
          >
            {confirming ? "Yes, delete" : "Delete"}
            <span className="sr-only"> {title}</span>
          </button>
        </p>
        {remove.isError && (
          <p role="alert" className="mt-1 text-xs text-danger">
            That didn't reach {AGENT_NAME}. Try Delete again.
          </p>
        )}
      </div>
      {editing &&
        (e.meal ? (
          <MealSheet
            date={e.local_date}
            entry={{ ...e, meal: e.meal }}
            onClose={() => setEditing(false)}
          />
        ) : e.reflection ? (
          <ReflectionSheet
            date={e.local_date}
            entry={{ ...e, reflection: e.reflection }}
            onClose={() => setEditing(false)}
          />
        ) : e.drink ? (
          <DrinkSheet
            date={e.local_date}
            units={units}
            entry={{ ...e, drink: e.drink }}
            onClose={() => setEditing(false)}
          />
        ) : (
          <MeasurementSheet
            date={e.local_date}
            units={units}
            entry={e}
            onClose={() => setEditing(false)}
          />
        ))}
    </div>
  );
}

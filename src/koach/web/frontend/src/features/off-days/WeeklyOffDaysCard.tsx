import { ConfirmSheet, type Preview } from "@/components/ConfirmSheet";
import { ApiError, apiFetch } from "@/lib/api";
import { sectionTitle } from "@/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useWeeklyOffDays, weekdayNames, weeklySummary } from "./offDays";

async function readPreview(weekdays: number[]): Promise<Preview> {
  const found = await apiFetch("/api/off-days/weekly/preview", {
    query: { weekdays: weekdays.map(String) },
  });
  return { lines: found.lines, count: found.count, basis: found.basis };
}

function setWeekly(weekdays: number[], basis: string[]) {
  return apiFetch("/api/off-days/weekly", {
    method: "put",
    body: { weekdays, remove_plan_item_ids: basis },
  });
}

const plural = (n: number) => `${n} plan ${n === 1 ? "item" : "items"}`;

/**
 * You › Off days (T42): the weekdays that are off days every week, from today
 * on. A tap saves at once; when coming plans sit on a weekday being added,
 * the confirmation sheet lists them first, as for one off day (PLAN-8).
 */
export function WeeklyOffDaysCard() {
  const saved = useWeeklyOffDays();
  const client = useQueryClient();
  const [listed, setListed] = useState<{ weekdays: number[]; preview: Preview } | null>(null);
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["entries"] }),
      client.invalidateQueries({ queryKey: ["season"] }),
    ]);
  const change = useMutation({
    mutationFn: async (weekdays: number[]) => {
      const preview = await readPreview(weekdays);
      if (preview.count > 0) return { weekdays, preview };
      try {
        await setWeekly(weekdays, []);
      } catch (error) {
        if (error instanceof ApiError && error.code === "changed_since_listed") {
          return { weekdays, preview: await readPreview(weekdays) };
        }
        throw error;
      }
      return null;
    },
    onSuccess: async (found) => {
      if (found) setListed(found);
      else await refresh();
    },
  });

  if (saved.isError) {
    return (
      <div role="alert" className="rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
        <p>Koach couldn't load your off days.</p>
        <button
          type="button"
          onClick={() => saved.refetch()}
          className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
        >
          Load again
        </button>
      </div>
    );
  }
  if (!saved.data) return <p className="text-sm text-muted">Loading…</p>;

  const current = change.isPending && change.variables ? change.variables : saved.data.weekdays;
  const toggle = (day: number) =>
    change.mutate(
      current.includes(day) ? current.filter((d) => d !== day) : [...current, day].sort(),
    );

  return (
    <section aria-labelledby="weekly-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <h2 id="weekly-title" className={sectionTitle}>
        Every week
      </h2>
      <p className="mt-1 text-sm text-muted">
        These days are set aside from the season: nothing is planned, day habits aren't judged,
        streaks skip them, and no reminder comes.
      </p>
      <fieldset className="mt-3">
        <legend className="sr-only">Weekly off days</legend>
        <div className="grid grid-cols-7 gap-1.5">
          {weekdayNames.map((name, i) => {
            const day = i + 1;
            const on = current.includes(day);
            return (
              <button
                key={name}
                type="button"
                aria-pressed={on}
                aria-label={name}
                disabled={change.isPending}
                onClick={() => toggle(day)}
                className={`inline-flex min-h-11 items-center justify-center rounded-2xl text-sm font-semibold transition-[background-color,color,transform] active:scale-[0.96] ${
                  on
                    ? "bg-pine text-on-pine"
                    : "bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-cream"
                }`}
              >
                {name.slice(0, 2)}
              </button>
            );
          })}
        </div>
      </fieldset>
      <p aria-live="polite" className="mt-3 text-sm font-semibold">
        {weeklySummary(current)}
      </p>
      <p className="mt-1 text-xs text-muted">
        From today on; past days stay as they were. To train on one anyway, open that day on Today
        or Week.
      </p>
      {change.isError && (
        <p role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          Koach couldn't change your off days. Nothing changed. Try again.
        </p>
      )}
      {listed && (
        <ConfirmSheet
          title={weeklySummary(listed.weekdays)}
          note="Nothing is planned on an off day, so these coming plans go. Recorded plans stay."
          counted={(n) => (n === 0 ? "Nothing planned to remove" : `${plural(n)} to remove`)}
          preview={listed.preview}
          reload={() => readPreview(listed.weekdays)}
          confirm={async (basis) => {
            await setWeekly(listed.weekdays, basis);
            await refresh();
          }}
          onClose={() => setListed(null)}
        />
      )}
    </section>
  );
}

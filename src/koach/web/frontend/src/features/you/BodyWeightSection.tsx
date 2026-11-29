import { MeasurementSheet } from "@/features/log/MeasurementSheet";
import {
  type Entry,
  type Units,
  formatValue,
  newestFirst,
  todayIn,
} from "@/features/log/measurements";
import { shortDate } from "@/features/season/format";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

const SHOWN = 5;

/** The day a year before `iso`, the longest span /api/entries returns. */
function yearBefore(iso: string): string {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - 365);
  return day.toISOString().slice(0, 10);
}

/** Body weight measurements, newest first, with Weigh in (ACC-4). */
export function BodyWeightSection() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  return (
    <section aria-labelledby="weight-title" className="rounded-3xl bg-card p-4 shadow-soft">
      {profile.data ? (
        <Weights today={todayIn(profile.data.time_zone)} units={profile.data.units} />
      ) : (
        <>
          <h2 id="weight-title" className="font-display text-lg font-semibold">
            Body weight
          </h2>
          <p className="mt-1 text-sm text-muted">
            {profile.isError ? "Koach couldn't load your profile." : "Loading…"}
          </p>
        </>
      )}
    </section>
  );
}

function Weights({ today, units }: { today: string; units: Units }) {
  const from = yearBefore(today);
  const entries = useQuery({
    queryKey: ["entries", from, today],
    queryFn: () => apiFetch("/api/entries", { query: { from, to: today } }),
    select: (data) =>
      newestFirstByDate(data.entries.filter((e) => e.measurement?.kind === "body_weight")),
  });
  const [sheet, setSheet] = useState<{ entry?: Entry } | null>(null);
  const [latest, ...earlier] = entries.data ?? [];

  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <h2 id="weight-title" className="font-display text-lg font-semibold">
          Body weight
        </h2>
        <button
          type="button"
          onClick={() => setSheet({})}
          className="-mr-2 inline-flex min-h-11 items-center gap-1 rounded-2xl px-3 text-sm font-semibold text-pine-strong transition-colors [@media(hover:hover)]:hover:bg-pine-soft"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true" className="size-4" fill="none">
            <path
              d="M12 5v14M5 12h14"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
          Weigh in
        </button>
      </div>
      {entries.isError ? (
        <div role="alert" className="mt-2 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger">
          <p>Koach couldn't load your weights.</p>
          <button
            type="button"
            onClick={() => entries.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : !entries.data ? (
        <p className="mt-1 text-sm text-muted">Loading…</p>
      ) : !latest ? (
        <p className="mt-1 text-sm text-muted">No weight recorded in the last year.</p>
      ) : (
        <ul className="-mx-2 mt-1">
          {[latest, ...earlier.slice(0, SHOWN - 1)].map((entry, index) => (
            <li key={entry.id}>
              <button
                type="button"
                onClick={() => setSheet({ entry })}
                className="flex min-h-11 w-full items-baseline justify-between gap-3 rounded-2xl p-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
              >
                <span className="text-sm text-muted">
                  {entry.local_date === today ? "Today" : shortDate(entry.local_date)}
                </span>
                <span
                  className={
                    index === 0
                      ? "font-display text-2xl font-semibold tabular-nums"
                      : "text-sm tabular-nums"
                  }
                >
                  {formatValue(entry, units)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {sheet && (
        <MeasurementSheet
          date={sheet.entry?.local_date ?? today}
          units={units}
          entry={sheet.entry}
          kind="body_weight"
          onClose={() => setSheet(null)}
        />
      )}
    </>
  );
}

function newestFirstByDate(entries: Entry[]): Entry[] {
  // The sort is stable, so entries of one day keep newestFirst's order.
  return newestFirst(entries).sort((a, b) => b.local_date.localeCompare(a.local_date));
}

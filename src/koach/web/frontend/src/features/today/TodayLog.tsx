import { EntryRows, EntrySheet, type Open } from "@/features/log/EntryRows";
import { type Units, newestFirst } from "@/features/log/measurements";
import { useState } from "react";
import { useDayLog } from "./dayLog";

const NEWEST = 5;

const ADD = [
  ["workout", "Workout"],
  ["meal", "Meal"],
  ["drink", "Drink"],
  ["reflection", "Reflection"],
  ["measurement", "Measurement"],
] as const;

// Today's log (UI-2 item 6): newest five with "Show all", in the entry rows
// Week and Earlier use. The "+" offers what can be added, as Week's does.
export function TodayLog({ date, units }: { date: string; units: Units }) {
  const log = useDayLog(date);
  const [open, setOpen] = useState<Open>(null);
  const [adding, setAdding] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const entries = log.data ? newestFirst(log.data.entries) : [];
  const shown = showAll ? entries : entries.slice(0, NEWEST);

  return (
    <section aria-labelledby="log-title" className="rounded-3xl bg-card p-4 shadow-soft">
      <div className="flex items-center justify-between">
        <h2 id="log-title" className="font-display text-lg font-semibold">
          Today's log
        </h2>
        <button
          type="button"
          aria-label="Add to today's log"
          aria-expanded={adding}
          onClick={() => setAdding(!adding)}
          className={`-mr-2 inline-flex size-11 items-center justify-center rounded-full transition-colors ${
            adding
              ? "bg-pine text-white"
              : "text-pine-strong [@media(hover:hover)]:hover:bg-pine-soft"
          }`}
        >
          <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className={`size-5 transition-transform ${adding ? "rotate-45" : ""}`}
            fill="none"
          >
            <path
              d="M12 5v14M5 12h14"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
      </div>
      {adding && (
        <div className="mt-1 mb-2 flex flex-wrap gap-2">
          {ADD.map(([kind, label]) => (
            <button
              key={kind}
              type="button"
              onClick={() => {
                setAdding(false);
                setOpen({ kind, date });
              }}
              className="inline-flex min-h-11 items-center rounded-2xl border border-line-strong bg-card px-3 text-sm font-semibold transition-colors [@media(hover:hover)]:hover:bg-cream"
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {log.isError ? (
        <div
          role="alert"
          className="mt-2 space-y-1 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
        >
          <p>Koach couldn't load today's log.</p>
          <button
            type="button"
            onClick={() => log.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </div>
      ) : !log.data ? (
        <p className="mt-1 text-sm text-muted">Loading today's log…</p>
      ) : entries.length === 0 ? (
        <p className="mt-1 text-sm text-muted">Nothing recorded yet today.</p>
      ) : (
        <>
          <div className="-mx-2 mt-1">
            <EntryRows
              entries={shown}
              sessions={log.data.sessions}
              units={units}
              onOpen={setOpen}
            />
          </div>
          {entries.length > NEWEST && (
            <button
              type="button"
              aria-expanded={showAll}
              onClick={() => setShowAll(!showAll)}
              className="-mb-2 -ml-1 inline-flex min-h-11 items-center rounded-2xl px-1 text-sm font-semibold text-pine-strong"
            >
              {showAll ? "Show the newest five" : `Show all ${entries.length}`}
            </button>
          )}
        </>
      )}
      <EntrySheet open={open} units={units} onClose={() => setOpen(null)} />
    </section>
  );
}

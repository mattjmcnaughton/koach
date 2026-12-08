import { EntryRows, EntrySheet, type Open } from "@/features/log/EntryRows";
import { type Entry, type Units, newestFirst } from "@/features/log/measurements";
import { Icon, Sheet, card, sectionTitle } from "@/ui";
import { useState } from "react";
import { useDayLog } from "./dayLog";

const NEWEST = 5;

const chip =
  "tap-44 inline-flex min-h-9 shrink-0 items-center gap-1 rounded-full px-3 text-xs font-semibold transition-[background-color,transform] active:scale-[0.98]";

// Today's log (UI-2 item 6, mock 1): newest five with "Show all", in the entry
// rows Week and Earlier use, then one way to add: + Add opens a sheet of what
// can be added, in Week's words, beside Log a meal, the most added by hand
// (Matt, 4 Dec). Steps open today's steps to change, once recorded, as on Week.
/** What can be added to a day, in Week's words; Steps opens the day's steps once recorded. */
export function logChoices(date: string, steps: Entry | undefined): [string, Open][] {
  return [
    ["Log a meal", { kind: "meal", date }],
    ["Log a drink", { kind: "drink", date }],
    ["Log a workout", { kind: "workout", date }],
    ["Steps", steps ? { entry: steps } : { kind: "measurement", date, kinds: ["steps"] }],
    ["Sleep or weight", { kind: "measurement", date, kinds: ["sleep", "body_weight"] }],
    ["How was the day?", { kind: "reflection", date }],
  ];
}

// An earlier day (Matt, 8 Dec) reads as "this day" and adds to that date.
export function TodayLog({
  date,
  isToday = true,
  units,
}: { date: string; isToday?: boolean; units: Units }) {
  const log = useDayLog(date);
  const [open, setOpen] = useState<Open>(null);
  const [showAll, setShowAll] = useState(false);
  const [adding, setAdding] = useState(false);
  const entries = log.data ? newestFirst(log.data.entries) : [];
  const shown = showAll ? entries : entries.slice(0, NEWEST);
  const steps = entries.find((e) => e.measurement?.kind === "steps");

  return (
    <section aria-labelledby="log-title" className={card}>
      <h2 id="log-title" className={sectionTitle}>
        {isToday ? "Today's log" : "This day's log"}
      </h2>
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
        <p className="mt-1 text-sm text-muted">
          {isToday ? "Nothing recorded yet today." : "Nothing recorded on this day."}
        </p>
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
      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => setAdding(true)}
          className={`${chip} bg-pine text-on-pine [@media(hover:hover)]:hover:brightness-110`}
        >
          <Icon name="plus" />
          Add
        </button>
        <button
          type="button"
          onClick={() => setOpen({ kind: "meal", date })}
          className={`${chip} bg-cream-deep text-ink [@media(hover:hover)]:hover:bg-line`}
        >
          Log a meal
        </button>
      </div>
      {adding && (
        <Sheet
          title={isToday ? "Add to today" : "Add to this day"}
          busy={false}
          onClose={() => setAdding(false)}
          onSubmit={() => setAdding(false)}
          submitLabel=""
          closeOnly
        >
          <ul className="divide-y divide-line">
            {logChoices(date, steps).map(([label, add]) => (
              <li key={label}>
                <button
                  type="button"
                  onClick={() => {
                    setAdding(false);
                    setOpen(add);
                  }}
                  className="flex min-h-12 w-full items-center text-left text-base font-semibold"
                >
                  {label}
                </button>
              </li>
            ))}
          </ul>
        </Sheet>
      )}
      <EntrySheet open={open} units={units} onClose={() => setOpen(null)} />
    </section>
  );
}

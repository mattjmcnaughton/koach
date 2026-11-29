import { DrinkSheet } from "@/features/food/DrinkSheet";
import { MealSheet } from "@/features/food/MealSheet";
import { foodRow } from "@/features/food/food";
import { TrainingSheet } from "@/features/training/TrainingSheet";
import { activityLabel, sessionDetail } from "@/features/training/training";
import { apiFetch } from "@/lib/api";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { MeasurementSheet } from "./MeasurementSheet";
import { type Entry, type Units, formatValue, kindLabels, newestFirst } from "./measurements";

const NEWEST = 5;

// Today's log (UI-2 item 6): newest five with "Show all". In T11 it lists and
// records measurements; meals, drinks and training sessions join with their tickets
// (T12, T13).
export function TodayLog({ date, units }: { date: string; units: Units }) {
  const log = useQuery({
    queryKey: ["entries", date],
    queryFn: () => apiFetch("/api/entries", { query: { from: date, to: date } }),
  });
  // A training session's sets come from its own route, joined by entry ID.
  const training = useQuery({
    queryKey: ["training-sessions", date],
    queryFn: () => apiFetch("/api/training-sessions", { query: { from: date, to: date } }),
  });
  const sessions = new Map(training.data?.training_sessions.map((s) => [s.id, s]) ?? []);
  const [sheet, setSheet] = useState<{ entry?: Entry } | null>(null);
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
          onClick={() => setSheet({})}
          className="-mr-2 inline-flex size-11 items-center justify-center rounded-full text-pine-strong transition-colors [@media(hover:hover)]:hover:bg-pine-soft"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5" fill="none">
            <path
              d="M12 5v14M5 12h14"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </button>
      </div>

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
          <ul className="-mx-2 mt-1">
            {shown.map((entry) => {
              const session = sessions.get(entry.id);
              const row =
                foodRow(entry, units) ??
                (session && {
                  title: `${activityLabel(session.activity_type)} workout`,
                  detail: sessionDetail(session, units),
                });
              return (
                <li key={entry.id}>
                  <button
                    type="button"
                    onClick={() => setSheet({ entry })}
                    className="flex min-h-11 w-full items-center gap-3 rounded-2xl p-2 text-left transition-colors [@media(hover:hover)]:hover:bg-cream"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-1.5">
                        <span className="text-sm font-semibold">
                          {row?.title ??
                            (entry.measurement ? kindLabels[entry.measurement.kind] : entry.kind)}
                        </span>
                        {entry.source !== "person" && (
                          <span
                            className={`rounded-full px-2 py-0.5 text-2xs font-semibold ${
                              entry.source === "device"
                                ? "bg-sky-soft text-sky"
                                : "bg-plum-soft text-plum"
                            }`}
                          >
                            {entry.agent_name ?? (entry.source === "device" ? "Device" : "Agent")}
                          </span>
                        )}
                      </span>
                      <span
                        className={`block text-xs tabular-nums ${
                          row || entry.measurement?.value != null ? "text-muted" : "text-faint"
                        }`}
                      >
                        {row?.detail ?? formatValue(entry, units)}
                      </span>
                    </span>
                    <span className="shrink-0 text-xs text-faint tabular-nums">
                      {entry.local_time?.slice(0, 5) ?? ""}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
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

      {sheet?.entry?.kind === "training_session" ? (
        sessions.get(sheet.entry.id) && (
          <TrainingSheet
            date={date}
            units={units}
            session={sessions.get(sheet.entry.id)}
            onClose={() => setSheet(null)}
          />
        )
      ) : sheet?.entry?.meal ? (
        <MealSheet
          date={date}
          entry={{ ...sheet.entry, meal: sheet.entry.meal }}
          onClose={() => setSheet(null)}
        />
      ) : sheet?.entry?.drink ? (
        <DrinkSheet
          date={date}
          units={units}
          entry={{ ...sheet.entry, drink: sheet.entry.drink }}
          onClose={() => setSheet(null)}
        />
      ) : (
        sheet && (
          <MeasurementSheet
            key={sheet.entry?.id ?? "new"}
            date={date}
            units={units}
            entry={sheet.entry}
            onClose={() => setSheet(null)}
          />
        )
      )}
    </section>
  );
}

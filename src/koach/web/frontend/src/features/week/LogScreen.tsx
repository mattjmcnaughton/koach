import { EntryRows, EntrySheet, type Open } from "@/features/log/EntryRows";
import { type Units, todayIn } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { card, screenTitle, secondaryButton } from "@/ui";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import { PlanList } from "./PlanRows";
import { Chevron } from "./WeekScreen";
import { addDays, longDate, weekLabel, weekStart } from "./dates";
import { FILTERS, type Filter, daySummary, readWeek, shownDays } from "./log";

// The Log (mock 3, audit A11): every day, newest first, which was Earlier at
// the foot of Week. It starts with this week, up to today.
export function LogScreen() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: () => apiFetch("/api/profile") });
  const today = profile.data ? todayIn(profile.data.time_zone) : null;
  const [open, setOpen] = useState<Open>(null);
  return (
    <div className="space-y-4 [container-type:inline-size]">
      <header className="pt-2">
        <Link
          to="/week"
          className="-ml-1 inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-pine-strong"
        >
          <Chevron left /> Week
        </Link>
        <h1 className={screenTitle}>Log</h1>
        <p className="text-sm text-muted">Every day, newest first</p>
      </header>
      {profile.isError ? (
        <section role="alert" className="rounded-3xl bg-danger-soft p-4 text-sm text-danger">
          <p>Koach couldn't load your log.</p>
          <button
            type="button"
            onClick={() => profile.refetch()}
            className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
          >
            Load again
          </button>
        </section>
      ) : profile.data && today ? (
        <>
          <LogDays
            before={addDays(weekStart(today), 7)}
            today={today}
            units={profile.data.units}
            onOpen={setOpen}
          />
          <EntrySheet open={open} units={profile.data.units} onClose={() => setOpen(null)} />
        </>
      ) : (
        <p className="text-sm text-muted">Loading your log…</p>
      )}
    </div>
  );
}

// The days before `before`, a week at a time (UI-6). Each week is
// three range reads, its entries, training sessions and plan items, loaded as the person
// scrolls to the foot of the list; the filters only choose what to show from
// what is loaded. Scrolling stops loading by itself after a week with nothing
// the filter shows, so a sparse log or filter never reads back in time without
// end; "Look further back" goes on. Loaded weeks are not re-read on refocus or
// a return to the Log, only when a save refreshes the log.
function LogDays({
  before,
  today,
  units,
  onOpen,
}: {
  before: string;
  today: string;
  units: Units;
  onOpen: (open: Open) => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const weeks = useInfiniteQuery({
    // Under "entries", so a save from any sheet refreshes what is loaded.
    queryKey: ["entries", "log", before],
    initialPageParam: addDays(before, -7),
    queryFn: ({ pageParam: start }) => readWeek(start),
    getNextPageParam: (last) => addDays(last.start, -7),
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
  });
  const pages = weeks.data?.pages ?? [];
  const last = pages[pages.length - 1] as (typeof pages)[number] | undefined;
  // This week may be empty early on a Monday, so only a week before it stops.
  const stopped =
    pages.length > 1 &&
    last !== undefined &&
    shownDays(last.entries, last.plans, filter).length === 0;
  const label = FILTERS.find((f) => f.id === filter)?.label.toLowerCase();
  const foot = useRef<HTMLDivElement>(null);

  // Rebuilt after each fetch, so a foot still in view loads the next week.
  useEffect(() => {
    const node = foot.current;
    if (!node || stopped || weeks.isError || weeks.isFetching) return;
    // One read per sighting: the observer stops at once, and a call while a
    // week is loading joins that read instead of cancelling and repeating it.
    const observer = new IntersectionObserver(([seen]) => {
      if (!seen?.isIntersecting) return;
      observer.disconnect();
      weeks.fetchNextPage({ cancelRefetch: false });
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [stopped, weeks.isError, weeks.isFetching, weeks.fetchNextPage]);

  return (
    <section id="log-days" aria-label="Log" className="space-y-3">
      <fieldset
        className="-mx-1 flex min-w-0 gap-1.5 overflow-x-auto px-1 pb-1"
        aria-label="Filter the log"
      >
        {FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            aria-pressed={filter === f.id}
            onClick={() => setFilter(f.id)}
            className={`min-h-11 shrink-0 rounded-full px-4 text-xs font-semibold transition-colors ${
              filter === f.id
                ? "bg-ink text-cream"
                : "bg-card text-ink shadow-soft [@media(hover:hover)]:hover:bg-cream-deep"
            }`}
          >
            {f.label}
          </button>
        ))}
      </fieldset>
      {pages.map((page) => (
        // Two balanced columns of days when the Log is wide, newest first down the
        // first then the second, so a short day leaves no hole (redesign 24).
        <div
          key={page.start}
          data-log-week={page.start}
          className="space-y-3 wider:columns-2 wider:gap-3 wider:space-y-0 wider:[&>article]:mb-3 wider:[&>article]:break-inside-avoid"
        >
          {/* Plans still to come belong to Week; an entry dated ahead still shows. */}
          {shownDays(page.entries, page.plans, filter)
            .map((day) => (day.date > today ? { ...day, plans: [] } : day))
            .filter(({ entries, plans }) => entries.length + plans.length > 0)
            .map(({ date, entries, plans }) => (
              <article key={date} aria-labelledby={`log-day-${date}`} className={`${card} p-2`}>
                <h2
                  id={`log-day-${date}`}
                  className="flex flex-col px-2 pt-1 pb-1.5 sm:flex-row sm:items-baseline sm:gap-2"
                >
                  <span className="shrink-0 text-sm font-semibold">{longDate(date)}</span>
                  <span className="min-w-0 truncate text-xs text-muted">
                    {daySummary(entries, plans)}
                  </span>
                </h2>
                <div className="space-y-0.5">
                  {plans.length > 0 && (
                    <PlanList
                      date={date}
                      items={plans}
                      today={today}
                      sessions={page.sessions}
                      onOpen={onOpen}
                    />
                  )}
                  {entries.length > 0 && (
                    <EntryRows
                      entries={entries}
                      sessions={page.sessions}
                      units={units}
                      onOpen={onOpen}
                    />
                  )}
                </div>
              </article>
            ))}
        </div>
      ))}
      <div ref={foot}>
        {weeks.isError ? (
          <div
            role="alert"
            className="space-y-1 rounded-xl bg-danger-soft px-3 py-2 text-sm text-danger"
          >
            <p>Koach couldn't load earlier weeks.</p>
            <button
              type="button"
              onClick={() => (weeks.isFetchNextPageError ? weeks.fetchNextPage() : weeks.refetch())}
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-2"
            >
              Load again
            </button>
          </div>
        ) : stopped && last ? (
          <div className="space-y-1">
            <p className="text-sm text-muted">
              {filter === "all" ? "Nothing recorded" : `No ${label}`} {weekLabel(last.start)}.
            </p>
            <button
              type="button"
              onClick={() => weeks.fetchNextPage()}
              disabled={weeks.isFetching}
              className={secondaryButton}
            >
              Look further back
            </button>
          </div>
        ) : (
          <p className="min-h-11 py-3 text-sm text-muted">Loading earlier days…</p>
        )}
      </div>
    </section>
  );
}

import type { Units } from "@/features/log/measurements";
import { apiFetch } from "@/lib/api";
import { useInfiniteQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { EntryRows, type Open } from "./EntryRows";
import { addDays, longDate, weekLabel } from "./dates";
import { FILTERS, type Filter, shownDates } from "./log";

// Earlier (UI-6): the log before the week shown, a week at a time. Each week is
// one range read, loaded as the person scrolls to the foot of the list; the
// filters only choose what to show from what is loaded. Scrolling stops
// loading by itself after a week with nothing the filter shows, so a sparse log
// or filter never reads back in time without end; "Look further back" goes on.
// Loaded weeks are not re-read on refocus or a return to Week, only when a save
// refreshes the log.
export function Earlier({
  before,
  units,
  onOpen,
}: {
  before: string;
  units: Units;
  onOpen: (open: Open) => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const weeks = useInfiniteQuery({
    // Under "entries", so a save from any sheet refreshes what is loaded.
    queryKey: ["entries", "earlier", before],
    initialPageParam: addDays(before, -7),
    queryFn: async ({ pageParam: start }) => {
      const found = await apiFetch("/api/entries", {
        query: { from: start, to: addDays(start, 6) },
      });
      return { start, entries: found.entries };
    },
    getNextPageParam: (last) => addDays(last.start, -7),
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
  });
  const pages = weeks.data?.pages ?? [];
  const last = pages[pages.length - 1] as (typeof pages)[number] | undefined;
  const stopped = last !== undefined && shownDates(last.entries, filter).length === 0;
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
    <section aria-labelledby="earlier-title" className="space-y-3 pt-4">
      <h2 id="earlier-title" className="font-display text-xl font-semibold">
        Earlier
      </h2>
      <fieldset
        className="-mx-1 flex min-w-0 gap-1.5 overflow-x-auto px-1 pb-1"
        aria-label="Filter Earlier"
      >
        {FILTERS.filter((f) => f.ready).map((f) => (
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
        <div key={page.start} data-earlier-week={page.start} className="space-y-3">
          {shownDates(page.entries, filter).map(([date, entries]) => (
            <div key={date}>
              <h3 className="mb-1 text-sm font-semibold text-muted">{longDate(date)}</h3>
              <div className="rounded-3xl bg-card p-2 shadow-soft">
                <EntryRows entries={entries} units={units} onOpen={onOpen} />
              </div>
            </div>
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
              className="inline-flex min-h-11 items-center rounded-2xl border border-line-strong bg-card px-4 text-sm font-semibold transition-colors disabled:opacity-50 [@media(hover:hover)]:hover:bg-cream"
            >
              Look further back
            </button>
          </div>
        ) : (
          <p className="min-h-11 py-3 text-sm text-muted">Loading earlier weeks…</p>
        )}
      </div>
    </section>
  );
}

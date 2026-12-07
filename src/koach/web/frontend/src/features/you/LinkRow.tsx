import { Link } from "@tanstack/react-router";

type To =
  | "/you/agents"
  | "/you/model-key"
  | "/you/instructions"
  | "/you/skills"
  | "/you/reminders"
  | "/you/off-days"
  | "/you/body-weight"
  | "/you/usual-meals"
  | "/you/progression-rules"
  | "/you/data"
  | "/you/reports"
  | "/you/profile";

/** A row in You that opens one of its screens, with a one-line summary of it. */
export function LinkRow({
  to,
  hash,
  title,
  summary,
}: { to: To; hash?: string; title: string; summary: string }) {
  return (
    <Link
      to={to}
      hash={hash}
      className="flex min-h-11 items-center justify-between gap-3 rounded-2xl px-2 py-2.5 transition-colors [@media(hover:hover)]:hover:bg-cream"
    >
      <RowContent title={title} summary={summary} />
    </Link>
  );
}

/** A You row's title, its one-line summary and the chevron. */
export function RowContent({ title, summary }: { title: string; summary: string }) {
  return (
    <>
      <span className="min-w-0">
        <span className="block text-sm font-semibold">{title}</span>
        <span className="block truncate text-sm text-muted">{summary}</span>
      </span>
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
        className="size-5 shrink-0 text-muted"
        aria-hidden="true"
      >
        <path d="m9 6 6 6-6 6" />
      </svg>
    </>
  );
}

/** "Loading…", the failure line, or the summary itself. */
export function summaryOf(query: { isPending: boolean; isError: boolean }, ready: () => string) {
  if (query.isPending) return "Loading…";
  if (query.isError) return "Couldn't load. Open to try again.";
  return ready();
}

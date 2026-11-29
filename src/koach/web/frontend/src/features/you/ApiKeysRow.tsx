import { Link } from "@tanstack/react-router";
import { useApiKeys } from "./apiKeys";

/** You's row for external agents; the screen itself is /you/agents. */
export function ApiKeysRow() {
  const keys = useApiKeys();
  const live = keys.data?.filter((key) => key.revoked_at === null).length ?? 0;
  const summary = keys.isPending
    ? "Loading…"
    : keys.isError
      ? "Couldn't load. Open to try again."
      : live === 0
        ? "None connected"
        : `${live} connected`;
  return (
    <Link
      to="/you/agents"
      className="flex min-h-11 items-center justify-between gap-3 rounded-3xl bg-card p-4 shadow-soft transition-colors hover:bg-cream"
    >
      <span>
        <span className="block font-display text-lg font-semibold">External agents</span>
        <span className="block text-sm text-muted">{summary}</span>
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
    </Link>
  );
}

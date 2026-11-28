import { Link } from "@tanstack/react-router";
import { useModelKey } from "./modelKey";

/** You's row for the model key; the key screen itself is /you/model-key. */
export function ModelKeyRow() {
  const key = useModelKey();
  const summary = key.isPending
    ? "Loading…"
    : key.isError
      ? "Couldn't load. Open to try again."
      : key.data.source === "provisioned"
        ? `Provided by Koach, ending in ${key.data.hint}`
        : key.data.source === "own"
          ? `Your own, ending in ${key.data.hint}`
          : "Not added yet";
  return (
    <Link
      to="/you/model-key"
      className="flex min-h-11 items-center justify-between gap-3 rounded-3xl bg-card p-4 shadow-soft transition-colors hover:bg-cream"
    >
      <span>
        <span className="block font-display text-lg font-semibold">Model key</span>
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

import { screenTitle } from "@/ui";
import { Link } from "@tanstack/react-router";

/** A screen under You: a way back to You, and the screen's title. */
export function SubScreenHeader({ title }: { title: string }) {
  return (
    <header className="space-y-1 pt-2">
      <Link
        to="/you"
        className="-ml-2 inline-flex min-h-11 items-center gap-1 rounded-2xl px-2 text-sm font-semibold text-pine-strong [@media(hover:hover)]:hover:bg-cream"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          strokeLinecap="round"
          strokeLinejoin="round"
          className="size-5"
          aria-hidden="true"
        >
          <path d="m15 6-6 6 6 6" />
        </svg>
        You
      </Link>
      <h1 className={screenTitle}>{title}</h1>
    </header>
  );
}

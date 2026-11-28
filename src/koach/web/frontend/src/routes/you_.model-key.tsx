import { ModelKeyCard } from "@/features/you/ModelKeyCard";
import { Link, createFileRoute } from "@tanstack/react-router";

// Its own screen under You, not nested in it, so You and this screen change apart.
export const Route = createFileRoute("/you_/model-key")({
  component: ModelKeyScreen,
});

function ModelKeyScreen() {
  return (
    <div className="space-y-4">
      <header className="space-y-1 pt-2">
        <Link
          to="/you"
          className="-ml-2 inline-flex min-h-11 items-center gap-1 rounded-2xl px-2 text-sm font-semibold text-pine-strong hover:bg-cream"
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
        <h1 className="font-display text-3xl font-semibold">Model key</h1>
      </header>
      <ModelKeyCard />
    </div>
  );
}

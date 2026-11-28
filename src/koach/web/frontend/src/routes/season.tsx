import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/season")({
  component: Season,
});

function Season() {
  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-semibold">Season</h1>
      </header>
      <section className="rounded-3xl bg-card p-4 shadow-soft">
        <p className="text-sm text-muted">
          Your current season, its goals and their habits will appear here.
        </p>
      </section>
    </div>
  );
}

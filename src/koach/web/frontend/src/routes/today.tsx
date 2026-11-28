import { createFileRoute } from "@tanstack/react-router";

export const Route = createFileRoute("/today")({
  component: Today,
});

function Today() {
  return (
    <div className="space-y-4">
      <header className="pt-2">
        <h1 className="font-display text-3xl font-semibold">Today</h1>
      </header>
      <section className="rounded-3xl bg-card p-4 shadow-soft">
        <p className="text-sm text-muted">
          Your plan, practices and log for the day will appear here.
        </p>
      </section>
    </div>
  );
}

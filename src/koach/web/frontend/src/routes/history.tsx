import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";
import { HistoryPage } from "../components/history-page";

export const Route = createFileRoute("/history")({ component: HistoryRoute });

function HistoryRoute() {
  return (
    <AppShell>
      <main className="journal-page">
        <div className="season-ledger">
          <section className="season-intro">
            <p className="season-status">Training log</p>
            <h1>What happened, in context.</h1>
            <p className="lede">
              Review actual sessions and reported skips without losing the plan that came first.
            </p>
          </section>
          <HistoryPage />
        </div>
      </main>
    </AppShell>
  );
}

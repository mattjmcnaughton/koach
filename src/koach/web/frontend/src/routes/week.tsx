import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";
import { WeekPage } from "../components/week-page";

export const Route = createFileRoute("/week")({ component: WeekRoute });

function WeekRoute() {
  return (
    <AppShell>
      <WeekPage />
    </AppShell>
  );
}

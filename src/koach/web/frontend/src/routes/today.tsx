import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";
import { TodayPage } from "../components/today-page";

export const Route = createFileRoute("/today")({ component: TodayRoute });

function TodayRoute() {
  return (
    <AppShell>
      <TodayPage />
    </AppShell>
  );
}

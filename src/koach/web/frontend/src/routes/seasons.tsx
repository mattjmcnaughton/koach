import { Outlet, createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";

export const Route = createFileRoute("/seasons")({
  component: SeasonsRoute,
});

function SeasonsRoute() {
  return (
    <AppShell>
      <Outlet />
    </AppShell>
  );
}

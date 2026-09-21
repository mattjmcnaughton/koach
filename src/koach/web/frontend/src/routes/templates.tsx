import { Outlet, createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";

export const Route = createFileRoute("/templates")({ component: TemplatesRoute });

function TemplatesRoute() {
  return (
    <AppShell>
      <Outlet />
    </AppShell>
  );
}

import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";
import { SeasonsPage } from "../components/season-pages";
import { sessionQueryOptions } from "../lib/auth";

export const Route = createFileRoute("/seasons")({
  component: SeasonsRoute,
});

function SeasonsRoute() {
  const { data: session } = useQuery(sessionQueryOptions);
  if (!session?.authenticated) return null;
  return (
    <AppShell>
      <SeasonsPage account={session.account} />
    </AppShell>
  );
}

import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { AppShell } from "../components/app-shell";
import { SeasonDetailPage } from "../components/season-pages";
import { sessionQueryOptions } from "../lib/auth";

export const Route = createFileRoute("/seasons/$seasonId")({
  component: SeasonDetailRoute,
});

function SeasonDetailRoute() {
  const { seasonId } = Route.useParams();
  const { data: session } = useQuery(sessionQueryOptions);
  if (!session?.authenticated) return null;
  return (
    <AppShell>
      <SeasonDetailPage account={session.account} seasonId={seasonId} />
    </AppShell>
  );
}

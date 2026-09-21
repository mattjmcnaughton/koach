import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { SeasonsPage } from "../components/season-list-page";
import { sessionQueryOptions } from "../lib/auth";

export const Route = createFileRoute("/seasons/")({
  component: SeasonsIndexRoute,
});

function SeasonsIndexRoute() {
  const { data: session } = useQuery(sessionQueryOptions);
  if (!session?.authenticated) return null;
  return <SeasonsPage account={session.account} />;
}
